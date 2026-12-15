import hashlib
import re
from pathlib import Path, PurePosixPath, PureWindowsPath


_CATEGORIES = re.compile(
    r"(?<![\w.])(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed|deselected|warnings?)(?=\b)",
    re.I,
)
_COLLECTED = re.compile(r"\bcollected\s+(\d+)\s+(?:items?|tests?)\b", re.I)
_NODE = re.compile(r"[\w./\\-]+::[\w./\\-]+")
_TIME = re.compile(r"\b\d{1,2}:\d{2}:\d{2}(?:\.\d+)?\b")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b")
_DURATION = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s)\b", re.I)
_ABS_PATH = re.compile(r"(?<![\w])(?:[A-Za-z]:[\\/]|/)[^\s:(),]+")
_VOLATILE_ADDR = re.compile(r"\b0x[0-9a-f]+\b", re.I)


def _test_names(framework: str, text: str) -> list[str]:
    names = set(_NODE.findall(text))
    if framework == "unittest":
        for line in text.splitlines():
            match = re.match(r"\s*(test\w*)\s+\(([^)]+)\)", line)
            if match:
                names.add(f"{match.group(1)} ({match.group(2)})")
            match = re.search(r"\b(?:FAIL|ERROR):\s*(test\w*\s+\([^)]+\))", line)
            if match:
                names.add(match.group(1))
    return sorted(names)


def _fingerprint(framework: str, collected: int | None, names: list[str]) -> str | None:
    if collected is None:
        return None
    payload = "\n".join([framework, str(collected), *names])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _error_hash(text: str) -> str | None:
    selected: list[str] = []
    in_traceback = False
    trigger = re.compile(r"traceback|failed|failure|error|exception|assertion|^\s*E(?:\s|$)", re.I)
    for line in text.splitlines():
        if "Traceback (most recent call last)" in line:
            in_traceback = True
            selected.append(line)
            continue
        if in_traceback:
            if line.strip():
                selected.append(line)
                continue
            in_traceback = False
        if trigger.search(line):
            selected.append(line)
    if not selected:
        return None
    normalized = []
    for line in selected:
        line = _ABS_PATH.sub("<PATH>", line)
        line = _DATE.sub("<DATE>", line)
        line = _TIME.sub("<TIME>", line)
        line = _DURATION.sub("<DURATION>", line)
        line = _VOLATILE_ADDR.sub("<ADDR>", line)
        normalized.append(line.strip())
    return hashlib.sha256("\n".join(normalized).encode("utf-8")).hexdigest()


def _pytest_counts(text: str) -> tuple[int | None, dict[str, int] | None]:
    summary = None
    for line in text.splitlines():
        matches = list(_CATEGORIES.finditer(line))
        if matches:
            summary = {}
            for match in matches:
                key = match.group(2).lower().rstrip("s")
                if key == "erie":
                    key = "error"
                summary[key] = summary.get(key, 0) + int(match.group(1))
    collected_matches = list(_COLLECTED.finditer(text))
    collected = int(collected_matches[-1].group(1)) if collected_matches else None
    if collected is None and summary is not None:
        collected = sum(summary.get(key, 0) for key in (
            "passed", "failed", "error", "skipped", "xfailed", "xpassed", "deselected"
        ))
    return collected, summary


def _unittest_counts(text: str) -> tuple[int | None, int | None, int | None, int | None, int | None]:
    ran = re.findall(r"\bRan\s+(\d+)\s+tests?\b", text, re.I)
    collected = int(ran[-1]) if ran else None
    status = None
    for line in text.splitlines():
        if re.match(r"\s*OK\b", line):
            status = ("OK", re.search(r"\(([^)]*)\)", line))
        elif re.match(r"\s*FAILED\b", line):
            status = ("FAILED", re.search(r"\(([^)]*)\)", line))
    if status is None:
        return collected, None, None, None, None
    kind, details = status
    if kind == "OK":
        counts = {"failures": 0, "errors": 0, "skipped": 0}
    elif details:
        counts = {"failures": 0, "errors": 0, "skipped": 0}
        counts.update({k.lower(): int(v) for k, v in re.findall(r"(failures|errors|skipped)\s*=\s*(\d+)", details.group(1), re.I)})
    else:
        return collected, None, None, None, None
    failures, errors, skipped = counts["failures"], counts["errors"], counts["skipped"]
    passed = max(0, collected - failures - errors - skipped) if collected is not None else None
    return collected, passed, failures, errors, skipped


def parse_test_output(framework: str, exit_code: int, stdout: str, stderr: str) -> dict:
    framework = framework.lower().strip()
    if framework not in ("pytest", "unittest", "generic"):
        raise ValueError(f"unsupported test framework: {framework}")
    text = f"{stdout}\n{stderr}"
    collected = passed = failed = errors = skipped = None
    if framework == "pytest":
        collected, counts = _pytest_counts(text)
        if counts is not None:
            passed = counts.get("passed", 0)
            failed = counts.get("failed", 0)
            errors = counts.get("error", 0)
            skipped = counts.get("skipped", 0)
    elif framework == "unittest":
        collected, passed, failed, errors, skipped = _unittest_counts(text)
    total = failed + errors if failed is not None and errors is not None else None
    fingerprint = _fingerprint(framework, collected, _test_names(framework, text))
    if framework == "generic":
        status = "PASS" if exit_code == 0 else "UNMEASURABLE"
        reason = "generic framework has no comparable test counts"
        comparable = False
    elif total is None or (exit_code != 0 and total == 0):
        status, reason, comparable = "UNMEASURABLE", "test results could not be measured safely", False
    elif total == 0 and exit_code == 0:
        status, reason = "PASS", "test suite passed"
        comparable = collected is not None and fingerprint is not None
    elif total > 0:
        status, reason = "FAIL", "test failures or errors were reported"
        comparable = collected is not None and fingerprint is not None
    else:
        status, reason, comparable = "UNMEASURABLE", "non-zero exit without measured failures", False
    return {
        "comparable": comparable,
        "status": status,
        "exit_code": int(exit_code),
        "collected": collected,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "total_failures": total,
        "suite_fingerprint": fingerprint,
        "error_hash": _error_hash(text),
        "reason": reason,
    }


def compare_progress(prev_report: dict, curr_report: dict) -> str:
    if not prev_report.get("comparable") or not curr_report.get("comparable"):
        return "UNMEASURABLE"
    if (prev_report.get("suite_fingerprint") != curr_report.get("suite_fingerprint")
            or prev_report.get("collected") != curr_report.get("collected")):
        return "UNMEASURABLE"
    previous = prev_report.get("total_failures")
    current = curr_report.get("total_failures")
    if not isinstance(previous, int) or not isinstance(current, int):
        return "UNMEASURABLE"
    if current < previous:
        return "IMPROVED"
    if current > previous:
        return "REGRESSED"
    return "STALLED"


class ContextBudgetError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


class SafeContextReader:
    def __init__(
        self,
        worktree: Path,
        allowed_prefixes: tuple[str, ...],
        max_single_bytes: int,
        max_role_reads: int = 3,
        max_task_bytes: int = 65536,
    ):
        self.worktree = Path(worktree).resolve()
        self.allowed_prefixes = tuple(
            prefix.replace("\\", "/").strip("/") for prefix in allowed_prefixes if prefix.strip("/\\")
        )
        self.max_single_bytes = max_single_bytes
        self.max_role_reads = max_role_reads
        self.max_task_bytes = max_task_bytes
        self._role_reads: dict[str, int] = {}
        self._task_bytes = 0

    def _checked_file(self, rel_path: str) -> tuple[Path, int]:
        normalized = rel_path.replace("\\", "/")
        posix, windows = PurePosixPath(normalized), PureWindowsPath(rel_path)
        parts = normalized.split("/")
        if (not normalized or posix.is_absolute() or windows.is_absolute() or windows.drive
                or any(part in ("..", ".git") for part in parts)):
            raise ContextBudgetError("INVALID_PATH", f"invalid relative path: {rel_path}")
        if not any(normalized == p or normalized.startswith(p + "/") for p in self.allowed_prefixes):
            raise ContextBudgetError("PATH_NOT_ALLOWED", f"path is outside allowed prefixes: {rel_path}")
        candidate = self.worktree.joinpath(*posix.parts)
        for component in (candidate.parent, candidate):
            if component.is_symlink():
                resolved_component = component.resolve()
                try:
                    resolved_component.relative_to(self.worktree)
                except ValueError as exc:
                    raise ContextBudgetError("PATH_OUTSIDE_WORKTREE", f"symlink escapes worktree: {rel_path}") from exc
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(self.worktree)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ContextBudgetError("PATH_OUTSIDE_WORKTREE", f"path cannot be safely resolved: {rel_path}") from exc
        if not resolved.is_file():
            raise ContextBudgetError("NOT_REGULAR_FILE", f"path is not a regular file: {rel_path}")
        size = resolved.stat().st_size
        if size > self.max_single_bytes:
            raise ContextBudgetError("SINGLE_FILE_LIMIT", f"file exceeds byte limit: {rel_path}")
        return resolved, size

    def read_files(self, role: str, rel_paths: list[str]) -> dict[str, str]:
        if self.max_single_bytes <= 0 or self.max_task_bytes <= 0 or self.max_role_reads <= 0:
            raise ContextBudgetError("AUTO_READ_DISABLED", "automatic context reads are disabled")
        if self._role_reads.get(role, 0) + len(rel_paths) > self.max_role_reads:
            raise ContextBudgetError("ROLE_READ_LIMIT", f"read limit exceeded for role: {role}")
        checked = [(path, *self._checked_file(path)) for path in rel_paths]
        if self._task_bytes + sum(size for _, _, size in checked) > self.max_task_bytes:
            raise ContextBudgetError("TASK_BYTE_BUDGET", "task context byte budget exceeded")
        data: dict[str, bytes] = {}
        for path, resolved, _ in checked:
            with resolved.open("rb") as stream:
                content = stream.read(self.max_single_bytes + 1)
            if len(content) > self.max_single_bytes:
                raise ContextBudgetError("SINGLE_FILE_LIMIT", f"file exceeds byte limit: {path}")
            data[path] = content
        actual = sum(len(content) for content in data.values())
        if self._task_bytes + actual > self.max_task_bytes:
            raise ContextBudgetError("TASK_BYTE_BUDGET", "task context byte budget exceeded")
        self._role_reads[role] = self._role_reads.get(role, 0) + len(rel_paths)
        self._task_bytes += actual
        return {path: content.decode("utf-8", errors="replace") for path, content in data.items()}
