from __future__ import annotations

import hashlib
import ntpath
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
from typing import Any


class Phase1Error(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=repo, env=env, check=False,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
    except (OSError, ValueError) as exc:
        raise Phase1Error("REPO_ERROR", f"Could not run git: {exc}") from exc
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise Phase1Error("REPO_ERROR", detail or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def resolve_base_sha(repo: Path, base_ref: str = "HEAD") -> str:
    try:
        sha = _git(repo, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    except Phase1Error as exc:
        raise Phase1Error("REPO_ERROR", exc.message) from exc
    if len(sha) != 40 or any(ch not in "0123456789abcdefABCDEF" for ch in sha):
        raise Phase1Error("REPO_ERROR", "Git did not return a 40-character commit SHA")
    return sha.lower()


def is_worktree_dirty(repo: Path) -> bool:
    try:
        return bool(_git(repo, "status", "--porcelain"))
    except Phase1Error as exc:
        raise Phase1Error("REPO_ERROR", exc.message) from exc


def create_dirty_snapshot(repo: Path, base_sha: str) -> str:
    index_path: str | None = None
    try:
        fd, index_path = tempfile.mkstemp(prefix="veryfd-index-")
        os.close(fd)
        os.unlink(index_path)
        env = os.environ.copy()
        env["GIT_INDEX_FILE"] = index_path
        _git(repo, "read-tree", base_sha, env=env)
        _git(repo, "add", "-A", env=env)
        tree = _git(repo, "write-tree", env=env)
        commit = _git(
            repo, "commit-tree", tree, "-p", base_sha,
            "-m", "veryfd dirty snapshot", env=env,
        )
        if len(commit) != 40 or any(ch not in "0123456789abcdefABCDEF" for ch in commit):
            raise Phase1Error("SNAPSHOT_ERROR", "Git did not return a 40-character snapshot SHA")
        return commit.lower()
    except Phase1Error as exc:
        raise Phase1Error("SNAPSHOT_ERROR", exc.message) from exc
    except (OSError, ValueError) as exc:
        raise Phase1Error("SNAPSHOT_ERROR", str(exc)) from exc
    finally:
        if index_path is not None:
            try:
                os.unlink(index_path)
            except FileNotFoundError:
                pass
            except OSError:
                pass


def prepare_baseline(
    repo: Path, base_ref: str = "HEAD", snapshot_dirty: bool = False,
) -> dict[str, Any]:
    base_sha = resolve_base_sha(repo, base_ref)
    dirty = is_worktree_dirty(repo)
    if dirty and not snapshot_dirty:
        raise Phase1Error("DIRTY_WORKTREE", "Worktree is dirty; enable dirty snapshotting to continue")
    snapshot_sha = create_dirty_snapshot(repo, base_sha) if dirty else None
    return {
        "base_sha": base_sha,
        "snapshot_sha": snapshot_sha,
        "effective_sha": snapshot_sha or base_sha,
        "dirty_snapshotted": bool(snapshot_sha),
    }


def _operation_path(root: Path, value: Any) -> tuple[str, Path]:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise Phase1Error("OP_VALIDATION_ERROR", "Operation path must be a non-empty relative path")
    drive, _ = ntpath.splitdrive(value)
    parts = value.split("/")
    if drive or value.startswith("/") or any(part in ("", ".", "..") for part in parts):
        raise Phase1Error("OP_VALIDATION_ERROR", f"Unsafe operation path: {value!r}")
    if any(part.lower() == ".git" for part in parts):
        raise Phase1Error("OP_VALIDATION_ERROR", "Operation paths may not access .git")
    relative = PurePosixPath(*parts).as_posix()
    candidate = root.joinpath(*parts)
    try:
        resolved = candidate.resolve(strict=False)
        if not resolved.is_relative_to(root):
            raise Phase1Error("OP_VALIDATION_ERROR", f"Path escapes worktree: {value!r}")
    except (OSError, RuntimeError) as exc:
        raise Phase1Error("OP_VALIDATION_ERROR", f"Cannot resolve path {value!r}: {exc}") from exc
    parent = candidate.parent
    while parent != root and parent != parent.parent:
        if os.path.lexists(parent) and not parent.is_dir():
            raise Phase1Error("OP_VALIDATION_ERROR", f"Parent is not a directory: {value!r}")
        parent = parent.parent
    return relative, resolved


def validate_and_apply_operations(worktree: Path, operations: list[dict]) -> list[str]:
    try:
        root = worktree.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise Phase1Error("OP_VALIDATION_ERROR", f"Invalid worktree: {exc}") from exc
    if not root.is_dir():
        raise Phase1Error("OP_VALIDATION_ERROR", "Worktree must be a directory")

    plans: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    try:
        for operation in operations:
            if not isinstance(operation, dict):
                raise Phase1Error("OP_VALIDATION_ERROR", "Each operation must be an object")
            kind = operation.get("op")
            if kind not in {"create", "overwrite", "replace", "delete"}:
                raise Phase1Error("OP_VALIDATION_ERROR", f"Unsupported operation: {kind!r}")
            relative, target = _operation_path(root, operation.get("path"))
            key = str(target)
            if key in seen_paths:
                raise Phase1Error("OP_VALIDATION_ERROR", f"Duplicate operation path: {relative}")
            seen_paths.add(key)
            exists = os.path.lexists(target)
            if kind == "create":
                if exists:
                    raise Phase1Error("OP_VALIDATION_ERROR", f"Create target already exists: {relative}")
                original = None
            else:
                if not exists or target.is_symlink() or not target.is_file():
                    raise Phase1Error("OP_VALIDATION_ERROR", f"Target must be an existing regular file: {relative}")
                original = target.read_bytes()

            content: bytes | None = None
            if kind in {"create", "overwrite"}:
                value = operation.get("content")
                if not isinstance(value, str):
                    raise Phase1Error("OP_VALIDATION_ERROR", f"Content must be text: {relative}")
                content = value.encode("utf-8")
            elif kind == "replace":
                search = operation.get("search")
                replacement = operation.get("replace")
                if not isinstance(search, str) or not isinstance(replacement, str):
                    raise Phase1Error("OP_VALIDATION_ERROR", f"Search and replacement must be text: {relative}")
                try:
                    text = original.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise Phase1Error("OP_VALIDATION_ERROR", f"Target is not UTF-8 text: {relative}") from exc
                count = text.count(search)
                if count != 1:
                    raise Phase1Error("OP_VALIDATION_ERROR", f"Search must match exactly once in {relative} (found {count})")
                content = text.replace(search, replacement, 1).encode("utf-8")
            plans.append({"kind": kind, "path": target, "relative": relative,
                          "original": original, "content": content})
    except Phase1Error:
        raise
    except (OSError, TypeError, ValueError) as exc:
        raise Phase1Error("OP_VALIDATION_ERROR", str(exc)) from exc

    missing_dirs: set[Path] = set()
    for plan in plans:
        parent = plan["path"].parent
        while parent != root and parent != parent.parent:
            if not parent.exists():
                missing_dirs.add(parent)
            parent = parent.parent

    try:
        for plan in plans:
            target = plan["path"]
            if plan["kind"] == "delete":
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(plan["content"])
    except Exception as exc:
        rollback_errors: list[str] = []
        for plan in reversed(plans):
            target = plan["path"]
            try:
                if plan["original"] is None:
                    if os.path.lexists(target):
                        target.unlink()
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(plan["original"])
            except OSError as rollback_exc:
                rollback_errors.append(str(rollback_exc))
        for directory in sorted(missing_dirs, key=lambda item: len(item.parts), reverse=True):
            try:
                directory.rmdir()
            except OSError:
                pass
        detail = f"Could not apply operations: {exc}"
        if rollback_errors:
            detail += "; rollback errors: " + "; ".join(rollback_errors)
        raise Phase1Error("OP_APPLY_ERROR", detail) from exc
    return [plan["relative"] for plan in plans]


def generate_canonical_diff(worktree: Path, effective_sha: str) -> tuple[str, str]:
    try:
        _git(worktree, "add", "-N", ".")
        diff = _git(worktree, "diff", effective_sha)
    except Phase1Error as exc:
        raise Phase1Error("DIFF_ERROR", exc.message) from exc
    digest = hashlib.sha256(diff.encode("utf-8")).hexdigest()
    return diff, digest


def evaluate_gate(status: str, executed_checks: list[dict]) -> tuple[str, int, str]:
    passed = (
        status == "SUCCESS"
        and bool(executed_checks)
        and all(
            isinstance(check, dict)
            and check.get("exit_code") == 0
            and check.get("executed") is True
            for check in executed_checks
        )
    )
    if passed:
        return "SUCCESS", 0, "ALL_REQUIRED_CHECKS_PASSED"
    if status != "SUCCESS":
        reason = "STATUS_NOT_SUCCESS"
    elif not executed_checks:
        reason = "NO_CHECKS_EXECUTED"
    else:
        reason = "REQUIRED_CHECKS_FAILED"
    return "FAILURE", 1, reason
