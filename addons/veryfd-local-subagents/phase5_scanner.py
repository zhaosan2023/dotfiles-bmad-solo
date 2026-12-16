import ast
import re
from pathlib import Path, PureWindowsPath

DEFAULT_BUDGET_BYTES = 65536
HARD_BUDGET_BYTES = 98304


class ScannerBudgetError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _normalized_rel(rel_path: str) -> str:
    return rel_path.replace(chr(92), '/')


def validate_safe_rel_path(worktree: Path, rel_path: str) -> Path:
    normalized = _normalized_rel(rel_path)
    win_path = PureWindowsPath(rel_path)
    if (not rel_path or chr(0) in rel_path or Path(normalized).is_absolute()
            or win_path.is_absolute() or bool(win_path.drive)):
        raise ScannerBudgetError('PATH_SECURITY_ERROR', 'Path must be a non-empty relative path')
    parts = normalized.split('/')
    if any(part in ('.', '..') for part in parts) or '.git' in parts:
        raise ScannerBudgetError('PATH_SECURITY_ERROR', 'Path contains a forbidden component')
    root = worktree.resolve()
    candidate = root.joinpath(*[part for part in parts if part])
    resolved = candidate.resolve()
    if not _inside(resolved, root):
        raise ScannerBudgetError('PATH_SECURITY_ERROR', 'Path resolves outside the worktree')
    return candidate


def _relative_inside(root: Path, candidate: Path) -> str | None:
    try:
        resolved = candidate.resolve()
        rel = resolved.relative_to(root).as_posix()
    except (OSError, ValueError):
        return None
    try:
        validate_safe_rel_path(root, rel)
    except ScannerBudgetError:
        return None
    return rel


def extract_traceback_locations(
    traceback_text: str, worktree: Path
) -> list[tuple[str, int]]:
    root = worktree.resolve()
    result = []
    seen = set()
    pattern = re.compile(r'^[ ]*File "(.+?)", line ([0-9]+)')
    for line in traceback_text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        filename, number = match.groups()
        try:
            parsed = Path(filename)
            if PureWindowsPath(filename).drive and not parsed.is_absolute():
                continue
            candidate = parsed if parsed.is_absolute() else root / parsed
            rel = _relative_inside(root, candidate)
            line_no = int(number)
        except (OSError, ValueError):
            continue
        if rel is None or line_no < 1:
            continue
        item = (rel, line_no)
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _module_paths(worktree: Path, parts: list[str]) -> set[str]:
    if any(not part or part in ('.', '..') for part in parts):
        return set()
    stem = '/'.join(parts)
    names = [stem + '.py', (stem + '/' if stem else '') + '__init__.py']
    found = set()
    for name in names:
        try:
            path = validate_safe_rel_path(worktree, name)
            if path.is_file():
                found.add(name)
        except ScannerBudgetError:
            continue
    return found


def extract_python_local_imports(
    worktree: Path, rel_path: str
) -> tuple[list[str], str | None]:
    source_path = validate_safe_rel_path(worktree, rel_path)
    normalized = _normalized_rel(rel_path).strip('/')
    try:
        source = source_path.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        return [], str(exc)
    try:
        tree = ast.parse(source, filename=normalized)
    except (SyntaxError, ValueError, TypeError) as exc:
        return [], str(exc)

    package = normalized.split('/')[:-1]
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.update(_module_paths(worktree, alias.name.split('.')))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if not package or node.level > len(package):
                    continue
                base = package[:len(package) - node.level + 1]
            else:
                base = []
            module_parts = base + (node.module.split('.') if node.module else [])
            if module_parts:
                found.update(_module_paths(worktree, module_parts))
            for alias in node.names:
                if alias.name != '*':
                    found.update(_module_paths(worktree, module_parts + alias.name.split('.')))
    return sorted(found), None


def _read_lines(worktree: Path, rel_path: str) -> list[str]:
    path = validate_safe_rel_path(worktree, rel_path)
    return path.read_text(encoding='utf-8').splitlines()


def _merge_ranges(ranges: list[tuple[int, int]], line_count: int) -> list[tuple[int, int]]:
    clipped = sorted((max(1, start), min(line_count, end)) for start, end in ranges)
    merged = []
    for start, end in clipped:
        if start > end:
            continue
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _make_entry(
    worktree: Path, rel_path: str, reason: str,
    ranges: list[tuple[int, int]] | None = None,
) -> dict:
    lines = _read_lines(worktree, rel_path)
    if ranges is None:
        ranges = [(1, len(lines))] if lines else []
    ranges = _merge_ranges(ranges, len(lines))
    label = ','.join(f'{start}-{end}' for start, end in ranges) or '0-0'
    nl = chr(10)
    block = f'### {rel_path} [{reason}; lines {label}]' + nl
    for start, end in ranges:
        for number in range(start, end + 1):
            block += f'{number}: {lines[number - 1]}' + nl
    return {
        'path': rel_path,
        'line_range': label,
        'reason': reason,
        'bytes': len(block.encode('utf-8')),
        '_text': block,
    }


def _record(entry: dict) -> dict:
    return {key: entry[key] for key in ('path', 'line_range', 'reason', 'bytes')}


def build_context_bundle(
    worktree: Path,
    target_files: list[str],
    test_files: list[str] | None = None,
    traceback_text: str = '',
    query_terms: list[str] | None = None,
    default_budget_bytes: int = DEFAULT_BUDGET_BYTES,
    hard_budget_bytes: int = HARD_BUDGET_BYTES,
) -> dict:
    root = worktree.resolve()

    def safe_name(value: str) -> str:
        validate_safe_rel_path(root, value)
        return _normalized_rel(value).strip('/')

    targets = sorted({safe_name(value) for value in target_files})
    tests = sorted({safe_name(value) for value in (test_files or [])})
    full_paths = set(targets) | set(tests)
    required = []
    for rel in targets:
        required.append(_make_entry(root, rel, 'target'))

    trace_ranges: dict[str, list[tuple[int, int]]] = {}
    for rel, line_no in extract_traceback_locations(traceback_text, root):
        if rel in full_paths:
            continue
        trace_ranges.setdefault(rel, []).append((line_no - 25, line_no + 25))
    for rel in sorted(trace_ranges):
        path = validate_safe_rel_path(root, rel)
        if path.is_file():
            required.append(_make_entry(root, rel, 'traceback', trace_ranges[rel]))
    for rel in tests:
        if rel not in targets:
            required.append(_make_entry(root, rel, 'test'))

    required_bytes = sum(entry['bytes'] for entry in required)
    if required_bytes > hard_budget_bytes:
        raise ScannerBudgetError(
            'CONTEXT_BUDGET_EXCEEDED',
            f'Required context is {required_bytes} bytes; hard limit is {hard_budget_bytes}',
        )
    budget_expanded = default_budget_bytes < required_bytes
    selected = list(required)
    excluded = []
    parse_errors = []
    full_required = {entry['path'] for entry in required}

    if not budget_expanded:
        imports = set()
        for rel in sorted(full_required):
            if not rel.endswith('.py'):
                continue
            paths, error = extract_python_local_imports(root, rel)
            imports.update(paths)
            if error is not None:
                parse_errors.append({'path': rel, 'error': error})
        optional_paths = imports - full_required
        optional = []
        for rel in sorted(optional_paths):
            optional.append(_make_entry(root, rel, 'local_import'))

        terms = sorted({term.casefold() for term in (query_terms or []) if term})
        if terms:
            hits = []
            for path in sorted(root.rglob('*.py')):
                rel = _relative_inside(root, path)
                if rel is None or rel in full_required or rel in optional_paths:
                    continue
                try:
                    text = path.read_text(encoding='utf-8').casefold()
                except (OSError, UnicodeError):
                    continue
                count = sum(text.count(term) for term in terms)
                if count:
                    hits.append((-count, rel))
            for _, rel in sorted(hits):
                optional.append(_make_entry(root, rel, 'query_match'))

        total = required_bytes
        for entry in optional:
            if total + entry['bytes'] <= default_budget_bytes:
                selected.append(entry)
                total += entry['bytes']
            else:
                excluded.append({
                    'path': entry['path'],
                    'reason': 'default_budget',
                    'bytes': entry['bytes'],
                })

    nl = chr(10)
    context_text = ''.join(entry['_text'] for entry in selected)
    context_bytes = len(context_text.encode('utf-8'))
    return {
        'context_text': context_text,
        'context_bytes': context_bytes,
        'default_budget_bytes': default_budget_bytes,
        'hard_budget_bytes': hard_budget_bytes,
        'budget_expanded': budget_expanded,
        'selected': [_record(entry) for entry in selected],
        'excluded': excluded,
        'parse_errors': parse_errors,
    }
