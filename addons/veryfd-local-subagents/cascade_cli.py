"""CLI support for the multi-role cascade workflow."""
import hashlib
import importlib.util
import json
import shlex
import subprocess
import tempfile
from pathlib import Path


def _load_sibling(name):
    path = Path(__file__).resolve().parent / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError("could not load sibling module: " + name)
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


phase1_core = _load_sibling("phase1_core")
phase2_parsers = _load_sibling("phase2_parsers")
phase2_cascade = _load_sibling("phase2_cascade")
phase5_scanner = _load_sibling("phase5_scanner")


def parse_strict_edit_payload(raw_text: str) -> dict:
    """Parse a closed-schema JSON edit payload; reject prose and extra keys."""
    if not isinstance(raw_text, str):
        raise ValueError("model response must be text")
    payload = json.loads(raw_text.strip())
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    if set(payload) - {"summary", "operations"}:
        raise ValueError("payload contains unknown keys")
    if not isinstance(payload.get("summary"), str):
        raise ValueError("summary must be a string")
    operations = payload.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("operations must be a non-empty list")
    for index, operation in enumerate(operations):
        where = "operation " + str(index)
        if not isinstance(operation, dict):
            raise ValueError(where + " must be an object")
        op = operation.get("op")
        path = operation.get("path")
        if op not in ("create", "overwrite", "replace", "delete"):
            raise ValueError(where + " has an invalid op")
        if not isinstance(path, str) or not path:
            raise ValueError(where + " path must be a non-empty string")
        allowed = {"op", "path"}
        if op in ("create", "overwrite"):
            allowed.add("content")
            if not isinstance(operation.get("content"), str):
                raise ValueError(where + " content must be a string")
        elif op == "replace":
            allowed.update(("search", "replace"))
            if not isinstance(operation.get("search"), str) or not operation["search"]:
                raise ValueError(where + " search must be a non-empty string")
            if not isinstance(operation.get("replace"), str):
                raise ValueError(where + " replace must be a string")
        if set(operation) - allowed:
            raise ValueError(where + " contains unknown keys")
    return payload


def _parse_argv(value):
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        parsed = shlex.split(value)
    if not isinstance(parsed, list) or not parsed or any(not isinstance(x, str) for x in parsed):
        raise ValueError("--test-argv must be a non-empty JSON list of strings or shell command")
    return parsed


def _completion_text(completion):
    if isinstance(completion, str):
        return completion
    if isinstance(completion, dict):
        text = completion.get("content")
        if text is None:
            choices = completion.get("choices") or []
            if choices:
                text = (choices[0].get("message") or {}).get("content")
        if isinstance(text, str):
            return text
    raise ValueError("model returned no text")


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _worktree(repo, commit):
    parent = Path(tempfile.mkdtemp(prefix="cascade-wt-"))
    path = parent / "worktree"
    try:
        _git(repo, "worktree", "add", "--detach", str(path), str(commit))
    except Exception:
        parent.rmdir()
        raise
    return path, parent


def _remove_worktree(repo, path, parent):
    try:
        _git(repo, "worktree", "remove", "--force", str(path))
    finally:
        if parent.exists():
            import shutil
            shutil.rmtree(parent, ignore_errors=True)


def _context_bundle(worktree, target_files, test_files):
    builder = phase5_scanner.build_context_bundle
    try:
        return builder(worktree, target_files, test_files)
    except TypeError:
        return builder(repo=worktree, target_files=target_files, test_files=test_files)


def _run_process(runner_mod, argv, worktree, timeout):
    result = runner_mod._run_process(argv, str(worktree), timeout)
    if isinstance(result, tuple):
        if len(result) == 3:
            return result[0], result[1], result[2]
        if len(result) == 2:
            return result[0], result[1], ""
    if isinstance(result, dict):
        return (result.get("exit_code", result.get("returncode", 1)),
                result.get("stdout", ""), result.get("stderr", ""))
    return result.returncode, result.stdout or "", result.stderr or ""


def _canonical_diff(worktree, base_sha):
    value = phase1_core.generate_canonical_diff(str(worktree), base_sha)
    if isinstance(value, dict):
        diff = value.get("diff", value.get("patch", ""))
        digest = value.get("patch_sha256", value.get("sha256"))
    elif isinstance(value, tuple):
        diff = value[0] if value else ""
        digest = value[1] if len(value) > 1 else None
    else:
        diff, digest = value, None
    if not isinstance(diff, str):
        diff = str(diff)
    if not digest:
        digest = hashlib.sha256(diff.encode("utf-8")).hexdigest()
    return diff, digest


def run_cascade_cli(args, config, runner_mod) -> dict:
    artifact_dir = Path(args.artifact_dir).resolve()
    artifact_dir.mkdir(parents=True, exist_ok=True)
    defaults = ["gpt-6.2-astra", "claude-sonnet-5.5", "claude-opus-5.5"]
    models = [part.strip() for part in (args.models or ",".join(defaults)).split(",")]
    if len(models) != 3 or any(not model for model in models):
        raise ValueError("--models must contain exactly three model IDs")
    max_rounds = args.max_rounds_per_role
    roles = [("M1", models[0], max_rounds), ("M2", models[1], max_rounds),
             ("M3", models[2], max_rounds)]
    available_result = runner_mod.fetch_models(
        config["endpoint"], config,
        control_plane_url=getattr(args, "control_plane_url", None))
    available = available_result[0] if isinstance(available_result, tuple) else available_result
    phase2_cascade.validate_models(roles, available)

    input_text = Path(args.input).read_text(encoding="utf-8")
    test_argv = _parse_argv(args.test_argv)
    repo = Path(args.repo).resolve()
    baseline = phase1_core.prepare_baseline(
        repo, args.base_ref, snapshot_dirty=getattr(args, "snapshot_dirty", False))
    base_sha = baseline["effective_sha"]
    target_files = [p.strip() for p in (getattr(args, "target_files", None) or "").split(",") if p.strip()]
    test_files = [p.strip() for p in (getattr(args, "test_files", None) or "").split(",") if p.strip()]
    context_text = ""
    if target_files:
        context_wt, context_parent = _worktree(repo, base_sha)
        try:
            bundle = _context_bundle(context_wt, target_files, test_files)
            (artifact_dir / "context_audit.json").write_text(
                json.dumps(bundle, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
            context_text = bundle if isinstance(bundle, str) else str(
                bundle.get("context_text", "") if isinstance(bundle, dict) else bundle)
        finally:
            _remove_worktree(repo, context_wt, context_parent)

    def model_caller(role_name, model_id, round_num, context, base_sha, history):
        system = ("Return only one JSON object with keys summary and operations. "
                  "Operations must be valid create, overwrite, replace, or delete edits. "
                  "Do not use markdown fences or text outside the JSON object.")
        context_value = context_text
        if context is not None:
            context_value += "\n" + (context if isinstance(context, str) else
                                       json.dumps(context, ensure_ascii=False, default=str))
        user = ("Mode: " + str(args.mode) + "\nInput:\n" + input_text +
                "\nBase SHA: " + str(base_sha) +
                "\nContext:\n" + context_value + "\nFeedback:\n" +
                json.dumps(history, ensure_ascii=False, default=str))
        raw = runner_mod.call_chat_completion(
            config["endpoint"], model_id,
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            config, control_plane_url=getattr(args, "control_plane_url", None))
        try:
            return parse_strict_edit_payload(_completion_text(raw))
        except Exception as exc:
            return {"parse_error": str(exc)}

    def apply_and_check(role_name, round_num, candidate_payload):
        if "parse_error" in candidate_payload:
            reason = candidate_payload["parse_error"]
            return {"applied": False, "error": reason, "patch_sha256": None,
                    "test_report": {"status": "FAIL", "comparable": False,
                                    "exit_code": 1, "reason": reason}, "executed_checks": []}
        wt, parent = _worktree(repo, base_sha)
        try:
            phase1_core.validate_and_apply_operations(wt, candidate_payload["operations"])
            rc, out, err = _run_process(runner_mod, test_argv, wt, config["timeouts"]["total_sec"])
            (artifact_dir / (role_name + "_r" + str(round_num) + "_test.stdout.txt")).write_text(
                out if isinstance(out, str) else str(out), encoding="utf-8")
            (artifact_dir / (role_name + "_r" + str(round_num) + "_test.stderr.txt")).write_text(
                err if isinstance(err, str) else str(err), encoding="utf-8")
            report = phase2_parsers.parse_test_output(args.test_framework, rc, out, err)
            if rc == 0 and report.get("status") == "PASS":
                diff, digest = _canonical_diff(wt, base_sha)
                (artifact_dir / "cascade_verified.diff").write_text(diff, encoding="utf-8")
                return {"applied": True, "error": None, "patch_sha256": digest,
                        "test_report": report,
                        "executed_checks": [{"command": test_argv, "exit_code": rc, "executed": True}]}
            return {"applied": False, "error": report.get("reason", "tests failed"),
                    "patch_sha256": None, "test_report": report,
                    "executed_checks": [{"command": test_argv, "exit_code": rc, "executed": True}]}
        except Exception as exc:
            return {"applied": False, "error": str(exc), "patch_sha256": None,
                    "test_report": {"status": "FAIL", "comparable": False,
                                    "exit_code": 1, "reason": str(exc)}, "executed_checks": []}
        finally:
            _remove_worktree(repo, wt, parent)

    result = phase2_cascade.run_cascade(
        mode=args.mode,
        base_sha=base_sha,
        roles=roles,
        available_models=available,
        model_caller=model_caller,
        apply_and_check=apply_and_check,
        deadline_sec=args.deadline_sec,
    )
    if not isinstance(result, dict):
        raise ValueError("cascade runner returned an invalid summary")
    status = result.get("status", "FAIL")
    winner_role = result.get("winner_role")
    winner_model = result.get("winner_model")
    if winner_model is None:
        winner_model = next((model for role, model, _ in roles if role == winner_role), None)
    patch_file = "cascade_verified.diff" if (artifact_dir / "cascade_verified.diff").exists() else None
    summary = {"command": "cascade", "base_sha": base_sha,
               "snapshot_sha": baseline.get("snapshot_sha"), "main_worktree_modified": False,
               "status": status, "exit_code": result.get("exit_code", 0 if status == "SUCCESS" else 1),
               "stop_reason": result.get("stop_reason"), "winner_role": winner_role,
               "winner_model": winner_model, "patch_sha256": result.get("patch_sha256"),
               "patch_file": patch_file}
    (artifact_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary
