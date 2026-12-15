import copy
import importlib.util
import inspect
import time
from pathlib import Path


_parser_path = Path(__file__).with_name("phase2_parsers.py")
_parser_spec = importlib.util.spec_from_file_location(
    "_veryfd_phase2_parsers", _parser_path
)
if _parser_spec is None or _parser_spec.loader is None:
    raise ImportError(f"cannot load sibling parser module: {_parser_path}")
_parsers = importlib.util.module_from_spec(_parser_spec)
_parser_spec.loader.exec_module(_parsers)
compare_progress = _parsers.compare_progress

DEFAULT_ROLES = [
    ("M1", "gpt-6.2-astra", 2),
    ("M2", "claude-sonnet-5.5", 2),
    ("M3", "claude-opus-5.5", 2),
]
DEFAULT_DEADLINE_SEC = 600.0
_MAX_TOTAL_ROUNDS = 6


class CascadeError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def validate_models(
    roles: list[tuple[str, str, int]], available_models: list[str]
) -> None:
    missing = []
    for role in roles:
        try:
            role_name, model_id, _ = role
        except (TypeError, ValueError):
            raise CascadeError("MODEL_UNAVAILABLE", f"invalid role configuration: {role!r}")
        if not isinstance(model_id, str) or not model_id.strip():
            missing.append(f"{role_name}: empty model ID")
        elif model_id not in available_models:
            missing.append(f"{role_name}: {model_id}")
    if missing:
        raise CascadeError(
            "MODEL_UNAVAILABLE", "configured model(s) unavailable: " + ", ".join(missing)
        )


def _call_model(model_caller, role_name, model_id, round_num, context, base_sha, history):
    values = {
        "role_name": role_name, "role": role_name,
        "model_id": model_id, "model": model_id,
        "round_num": round_num, "round_number": round_num,
        "context": context, "context_data": context,
        "base_sha": base_sha, "history": history,
    }
    try:
        signature = inspect.signature(model_caller)
    except (TypeError, ValueError):
        return model_caller(role_name, model_id, round_num)

    args = []
    kwargs = {}
    has_var_keyword = False
    for parameter in signature.parameters.values():
        if parameter.kind == inspect.Parameter.VAR_KEYWORD:
            has_var_keyword = True
        elif parameter.kind == inspect.Parameter.VAR_POSITIONAL:
            continue
        elif parameter.name in values:
            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                args.append(values[parameter.name])
            else:
                kwargs[parameter.name] = values[parameter.name]
        elif parameter.default is inspect.Parameter.empty:
            return model_caller(role_name, model_id, round_num)
    if has_var_keyword:
        for name in ("role_name", "model_id", "round_num", "context", "base_sha", "history"):
            kwargs.setdefault(name, values[name])
    try:
        signature.bind(*args, **kwargs)
    except TypeError:
        return model_caller(role_name, model_id, round_num)
    return model_caller(*args, **kwargs)


def _context_request(payload):
    if not isinstance(payload, dict):
        return False, []
    paths = None
    for key in ("paths", "context_paths", "missing_context", "needs_context"):
        value = payload.get(key)
        if isinstance(value, str):
            paths = [value]
            break
        if isinstance(value, (list, tuple)):
            paths = list(value)
            break
    requested = payload.get("status") == "MISSING_CONTEXT"
    requested = requested or payload.get("action") == "MISSING_CONTEXT"
    requested = requested or payload.get("needs_context") is True
    requested = requested or payload.get("missing_context") is True
    return requested or paths is not None, paths or []


def _result(status, exit_code, stop_reason, base_sha, history, **extra):
    result = {
        "status": status,
        "exit_code": exit_code,
        "stop_reason": stop_reason,
        "base_sha": base_sha,
        "history": history,
    }
    result.update(extra)
    return result


def _red_gate_valid(report):
    if not isinstance(report, dict):
        return False
    if report.get("status") != "FAIL" or report.get("exit_code") == 0:
        return False
    failures = report.get("total_failures")
    if not isinstance(failures, int) or isinstance(failures, bool) or failures < 1:
        return False
    for key in ("collection_error", "environment_error", "is_collection_error", "is_environment_error"):
        if report.get(key):
            return False
    kind = str(report.get("error_kind", "")).lower()
    return kind not in ("collection", "environment", "collection_error", "environment_error")


def run_cascade(
    mode: str,
    base_sha: str,
    roles: list[tuple[str, str, int]],
    available_models: list[str],
    model_caller,
    apply_and_check,
    context_reader=None,
    red_gate_check=None,
    deadline_sec: float = DEFAULT_DEADLINE_SEC,
    clock=time.monotonic,
) -> dict:
    validate_models(roles, available_models)
    if mode not in ("code", "debug"):
        raise ValueError("mode must be 'code' or 'debug'")

    deadline = clock() + deadline_sec
    history = []
    red_evidence = None

    def timed_out():
        return clock() >= deadline

    def timeout_result():
        extra = {"red_gate": red_evidence} if red_evidence is not None else {}
        return _result(
            "TIMEOUT", 1, "DEADLINE_EXCEEDED", base_sha, history, **extra
        )

    if mode == "debug":
        if timed_out():
            return timeout_result()
        if red_gate_check is None:
            report = None
        else:
            report = red_gate_check(base_sha)
        if not _red_gate_valid(report):
            return _result(
                "RED_GATE_FAILED", 1, "UNREPRODUCED_OR_INVALID_RED", base_sha,
                history, red_gate=copy.deepcopy(report),
            )
        red_evidence = copy.deepcopy(report)

    rounds_used = 0
    for role_name, model_id, max_rounds in roles:
        try:
            role_limit = max(0, int(max_rounds))
        except (TypeError, ValueError, OverflowError):
            role_limit = 0
        role_limit = min(role_limit, _MAX_TOTAL_ROUNDS - rounds_used)
        previous_report = None
        for round_num in range(1, role_limit + 1):
            if rounds_used >= _MAX_TOTAL_ROUNDS:
                break
            rounds_used += 1
            context = None
            while True:
                if timed_out():
                    return timeout_result()
                candidate = _call_model(
                    model_caller, role_name, model_id, round_num,
                    context, base_sha, history,
                )
                wants_context, paths = _context_request(candidate)
                if not wants_context:
                    break
                if context_reader is None or not paths:
                    extra = {"red_gate": red_evidence} if red_evidence is not None else {}
                    return _result(
                        "MISSING_CONTEXT", 1, "MISSING_CONTEXT", base_sha,
                        history, **extra,
                    )
                if timed_out():
                    return timeout_result()
                try:
                    context = context_reader.read_files(role_name, paths)
                except Exception as exc:
                    code = getattr(exc, "code", None) or "MISSING_CONTEXT"
                    extra = {"red_gate": red_evidence} if red_evidence is not None else {}
                    return _result(code, 1, code, base_sha, history, **extra)

            if timed_out():
                return timeout_result()
            outcome = apply_and_check(role_name, round_num, candidate)
            if not isinstance(outcome, dict):
                outcome = {}
            report = outcome.get("test_report")
            checks = outcome.get("executed_checks")
            checks_passed = (
                isinstance(checks, list) and bool(checks)
                and all(isinstance(check, dict) and check.get("exit_code") == 0 for check in checks)
            )
            entry = {
                "role": role_name,
                "model": model_id,
                "round": round_num,
                "applied": bool(outcome.get("applied")),
                "error": outcome.get("error"),
                "patch_sha256": outcome.get("patch_sha256"),
                "test_report": report,
                "executed_checks": checks,
            }
            history.append(entry)
            if (entry["applied"] and isinstance(report, dict)
                    and report.get("status") == "PASS" and checks_passed):
                extra = {
                    "winner_role": role_name,
                    "winner_model": model_id,
                    "patch_sha256": outcome.get("patch_sha256"),
                }
                if red_evidence is not None:
                    extra["red_gate"] = red_evidence
                return _result(
                    "SUCCESS", 0, "ALL_REQUIRED_CHECKS_PASSED", base_sha,
                    history, **extra,
                )

            progress = None
            if isinstance(previous_report, dict) and previous_report.get("comparable"):
                if timed_out():
                    return timeout_result()
                progress = compare_progress(previous_report, report if isinstance(report, dict) else {})
            previous_report = report if isinstance(report, dict) else None
            if progress in ("STALLED", "REGRESSED"):
                break

    extra = {"red_gate": red_evidence} if red_evidence is not None else {}
    return _result("FAILED", 1, "ROLES_EXHAUSTED", base_sha, history, **extra)
