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


def format_json_error_receipt(raw_text: str, exc: Exception) -> str:
    """Return a compact, safely escaped receipt for a parsing failure."""
    try:
        byte_count = len(raw_text.encode("utf-8"))
    except (UnicodeEncodeError, AttributeError):
        byte_count = "unencodable"
    parts = ["error=" + repr(str(exc)), "utf8_bytes=" + str(byte_count)]
    if hasattr(exc, "pos"):
        pos = exc.pos
        parts.append("err.pos=" + repr(pos))
        if isinstance(pos, int):
            parts.append("slice=" + repr(raw_text[max(0, pos - 80):pos + 80]))
    return "; ".join(parts)


def derive_deterministic_nonce(canonical_text: str, attempt_index: int = 0,
                               max_salts: int = 16) -> str:
    """Derive a stable nonce, trying salts until it is absent from the text."""
    prefix = (b"veryfd-edit-v2\x00" +
              canonical_text.encode("utf-8", errors="surrogatepass") + b"\x00" +
              str(attempt_index).encode("ascii") + b"\x00")
    for salt in range(max_salts):
        nonce = hashlib.sha256(prefix + str(salt).encode("ascii")).hexdigest()[:32]
        if nonce not in canonical_text:
            return nonce
    raise ValueError("unable to derive collision-free nonce")


def _strict_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + str(key))
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError("non-finite JSON constant is not allowed: " + value)


def _is_lower_hex_nonce(value):
    return (isinstance(value, str) and len(value) == 32 and
            all(char in "0123456789abcdef" for char in value))


def _is_block_id(value):
    allowed = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
    return (isinstance(value, str) and 1 <= len(value) <= 32 and
            all(char in allowed for char in value))


def _require_compact_json(line):
    in_string = False
    escaped = False
    for char in line:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in " \t\r":
            raise ValueError("manifest must be compact JSON")


def parse_strict_edit_payload(raw_text: str) -> dict:
    """Parse a closed-schema JSON edit payload; reject prose and extra keys."""
    if not isinstance(raw_text, str):
        raise ValueError("model response must be text")
    try:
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
    except (ValueError, TypeError) as exc:
        receipt = format_json_error_receipt(raw_text, exc)
        if isinstance(exc, json.JSONDecodeError):
            exc.msg += "; " + receipt
        else:
            exc.args = (str(exc) + "; " + receipt,)
        raise


def parse_hybrid_edit_payload(raw_text: str, expected_nonce: str) -> dict:
    """Parse a compact JSON manifest followed by nonce-delimited content blocks."""
    if not isinstance(raw_text, str):
        raise ValueError("model response must be text")
    if not _is_lower_hex_nonce(expected_nonce):
        raise ValueError("expected_nonce must be 32 lowercase hexadecimal characters")
    if "\n" not in raw_text:
        raise ValueError("hybrid payload is missing its manifest line terminator")
    manifest_line, remainder = raw_text.split("\n", 1)
    if "\r" in manifest_line:
        raise ValueError("manifest line must not contain carriage returns")
    _require_compact_json(manifest_line)
    manifest = json.loads(manifest_line, object_pairs_hook=_strict_json_pairs,
                          parse_constant=_reject_json_constant)
    if not isinstance(manifest, dict) or set(manifest) != {"summary", "operations"}:
        raise ValueError("manifest must contain only summary and operations")
    if not isinstance(manifest["summary"], str):
        raise ValueError("summary must be a string")
    operations = manifest["operations"]
    if not isinstance(operations, list) or not operations:
        raise ValueError("operations must be a non-empty list")

    references = []
    seen_references = set()

    def add_reference(block_id, where):
        if not _is_block_id(block_id):
            raise ValueError(where + " has an invalid block reference")
        if block_id in seen_references:
            raise ValueError("duplicate block reference: " + block_id)
        seen_references.add(block_id)
        references.append(block_id)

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
            allowed.update(("content", "content_ref"))
            has_content = "content" in operation
            has_ref = "content_ref" in operation
            if has_content == has_ref:
                raise ValueError(where + " must contain exactly one of content or content_ref")
            if has_content and not isinstance(operation["content"], str):
                raise ValueError(where + " content must be a string")
            if has_ref:
                add_reference(operation["content_ref"], where)
        elif op == "replace":
            allowed.update(("search", "search_ref", "replace", "replace_ref"))
            has_search = "search" in operation
            has_search_ref = "search_ref" in operation
            has_replace = "replace" in operation
            has_replace_ref = "replace_ref" in operation
            if has_search == has_search_ref:
                raise ValueError(where + " must contain exactly one of search or search_ref")
            if has_replace == has_replace_ref:
                raise ValueError(where + " must contain exactly one of replace or replace_ref")
            if has_search and (not isinstance(operation["search"], str) or
                               not operation["search"]):
                raise ValueError(where + " search must be a non-empty string")
            if has_replace and not isinstance(operation["replace"], str):
                raise ValueError(where + " replace must be a string")
            if has_search_ref:
                add_reference(operation["search_ref"], where)
            if has_replace_ref:
                add_reference(operation["replace_ref"], where)
        if set(operation) - allowed:
            raise ValueError(where + " contains unknown keys")

    contents = {}
    cursor = 0
    for block_id in references:
        start_marker = "<<<BLOCK:" + block_id + ":" + expected_nonce + ">>>>\n"
        if not remainder.startswith(start_marker, cursor):
            raise ValueError("missing or out-of-order block: " + block_id)
        cursor += len(start_marker)
        end_marker = "\n<<<END_BLOCK:" + block_id + ":" + expected_nonce + ">>>>\n"
        end_position = remainder.find(end_marker, cursor)
        if end_position < 0:
            raise ValueError("missing end marker for block: " + block_id)
        contents[block_id] = remainder[cursor:end_position]
        cursor = end_position + len(end_marker)
    if remainder[cursor:] not in ("EOF", "EOF\n"):
        raise ValueError("hybrid payload must end with EOF and contain no trailing text")

    resolved = []
    for operation in operations:
        op = operation["op"]
        result = {"op": op, "path": operation["path"]}
        if op in ("create", "overwrite"):
            result["content"] = (operation["content"] if "content" in operation else
                                 contents[operation["content_ref"]])
        elif op == "replace":
            result["search"] = (operation["search"] if "search" in operation else
                                contents[operation["search_ref"]])
            result["replace"] = (operation["replace"] if "replace" in operation else
                                 contents[operation["replace_ref"]])
        resolved.append(result)
    return {"summary": manifest["summary"], "operations": resolved}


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
