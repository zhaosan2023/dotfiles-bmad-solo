#!/usr/bin/env python3
"""Deploy, inspect, or uninstall the veryfd-local-subagents addon."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any

VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[1]

CORE_DIR_REL = ".local/share/veryfd-local-subagents"
MANIFEST_REL = f"{CORE_DIR_REL}/manifest.json"

CORE_SOURCES = {
    "runner.py": f"{CORE_DIR_REL}/runner.py",
    "hosts/cline/bridge.py": f"{CORE_DIR_REL}/hosts/cline/bridge.py",
    "README.md": f"{CORE_DIR_REL}/README.md",
}
OPTIONAL_CORE_SOURCES = {
    "phase1_core.py": f"{CORE_DIR_REL}/phase1_core.py",
    "phase2_parsers.py": f"{CORE_DIR_REL}/phase2_parsers.py",
    "phase2_cascade.py": f"{CORE_DIR_REL}/phase2_cascade.py",
    "phase5_scanner.py": f"{CORE_DIR_REL}/phase5_scanner.py",
    "cascade_cli.py": f"{CORE_DIR_REL}/cascade_cli.py",
}
RALPHLOOP_DIR = "veryfd-ralphloop-multicodedebug"
ONLINE_REVIEW_GEMINI_REL = ".gemini/config/skills/multi-model-adversarial-review/SKILL.md"
INCLUDE_ONLINE_REVIEW = False

HOST_SKILLS = {
    "cline": (
        "hosts/cline/SKILL.md",
        ".cline/skills/veryfd-local-subagents/SKILL.md",
    ),
    "gemini": (
        "hosts/gemini/SKILL.md",
        ".gemini/config/skills/veryfd-local-subagents/SKILL.md",
    ),
}
RALPHLOOP_SKILLS = {
    "cline": (
        "hosts/cline/SKILL.md",
        ".cline/skills/veryfd-ralphloop-multicodedebug/SKILL.md",
    ),
    "gemini": (
        "hosts/gemini/SKILL.md",
        ".gemini/config/skills/veryfd-ralphloop-multicodedebug/SKILL.md",
    ),
}

CORE_PATHS = tuple(CORE_SOURCES.values())
OPTIONAL_CORE_PATHS = tuple(OPTIONAL_CORE_SOURCES.values())
ALL_MANAGED_PATHS = (
    CORE_PATHS
    + OPTIONAL_CORE_PATHS
    + tuple(target for _, target in HOST_SKILLS.values())
    + tuple(target for _, target in RALPHLOOP_SKILLS.values())
    + (ONLINE_REVIEW_GEMINI_REL,)
)
KNOWN_HOSTS = frozenset(HOST_SKILLS)
HASH_RE = re.compile(r"[0-9a-f]{64}")


class AddonError(Exception):
    """An expected operational or safety error."""


def parse_hosts(value: str) -> set[str]:
    value = value.strip()
    if value == "all":
        return set(KNOWN_HOSTS)

    names = [part.strip() for part in value.split(",")]
    if not names or any(not name for name in names):
        raise ValueError("host must be cline, gemini, all, or a comma-separated list")
    if "all" in names:
        raise ValueError("'all' cannot be combined with another host")
    unknown = sorted(set(names) - KNOWN_HOSTS)
    if unknown:
        raise ValueError(f"unsupported host: {', '.join(unknown)}")
    return set(names)


def parse_relative_path(relative: str) -> tuple[str, ...]:
    path = PurePosixPath(relative)
    if path.is_absolute() or not path.parts or any(
        part in ("", ".", "..") for part in path.parts
    ):
        raise AddonError(f"unsafe relative path: {relative!r}")
    return path.parts


def safe_lstat(home: Path, relative: str) -> os.stat_result | None:
    """Inspect a path without following symlinks in HOME or its parent chain."""
    parts = parse_relative_path(relative)

    try:
        home_info = home.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(home_info.st_mode) or not stat.S_ISDIR(home_info.st_mode):
        raise AddonError(f"HOME is not a real directory: {home}")

    current = home
    for component in parts[:-1]:
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise AddonError(f"unsafe parent directory: {current}")

    target = current / parts[-1]
    try:
        return target.lstat()
    except FileNotFoundError:
        return None


def ensure_parent(home: Path, relative: str) -> Path:
    """Create parent directories one component at a time, rejecting symlinks."""
    parts = parse_relative_path(relative)
    home.mkdir(parents=True, exist_ok=True)

    home_info = home.lstat()
    if stat.S_ISLNK(home_info.st_mode) or not stat.S_ISDIR(home_info.st_mode):
        raise AddonError(f"HOME is not a real directory: {home}")

    current = home
    for component in parts[:-1]:
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir()
            info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise AddonError(f"unsafe parent directory: {current}")
    return current


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def target_state(home: Path, relative: str) -> tuple[str, str | None, str | None]:
    """Return missing, present, or unsafe, with a digest for regular files."""
    try:
        info = safe_lstat(home, relative)
        if info is None:
            return "missing", None, None
        if not stat.S_ISREG(info.st_mode):
            return "unsafe", None, "target is not a regular file"
        path = home.joinpath(*parse_relative_path(relative))
        with path.open("rb") as stream:
            digest = hashlib.sha256(stream.read()).hexdigest()
        return "present", digest, None
    except (AddonError, OSError) as exc:
        return "unsafe", None, str(exc)


def read_source_file(source_dir: Path, relative: str) -> bytes:
    parts = parse_relative_path(relative)
    current = source_dir
    for component in parts[:-1]:
        current = current / component
        try:
            info = current.lstat()
        except FileNotFoundError as exc:
            raise AddonError(f"source file is missing: {relative}") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise AddonError(f"unsafe source directory: {current}")

    source = current / parts[-1]
    try:
        info = source.lstat()
    except FileNotFoundError as exc:
        raise AddonError(f"source file is missing: {relative}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise AddonError(f"source is not a regular file: {source}")
    try:
        return source.read_bytes()
    except OSError as exc:
        raise AddonError(f"cannot read source file {source}: {exc}") from exc


def atomic_write(home: Path, relative: str, data: bytes, mode: int) -> None:
    parent = ensure_parent(home, relative)
    target = parent / parse_relative_path(relative)[-1]

    try:
        existing = target.lstat()
    except FileNotFoundError:
        existing = None
    if existing is not None and not stat.S_ISREG(existing.st_mode):
        raise AddonError(f"refusing to replace non-regular target: {target}")

    descriptor = -1
    temporary_name: str | None = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=str(parent),
        )
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, target)
        temporary_name = None
    except OSError as exc:
        raise AddonError(f"cannot atomically write {target}: {exc}") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary_name is not None:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass


def manifest_bytes(installed_hosts: set[str], files: dict[str, str]) -> bytes:
    document = {
        "version": VERSION,
        "installed_hosts": sorted(installed_hosts),
        "files": {path: files[path] for path in sorted(files)},
    }
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def expected_files_for_hosts(
    installed_hosts: set[str],
) -> tuple[set[str], set[str]]:
    required = set(CORE_PATHS)
    required.update(HOST_SKILLS[host][1] for host in installed_hosts)
    allowed = required | set(OPTIONAL_CORE_PATHS)
    allowed.update(RALPHLOOP_SKILLS[host][1] for host in installed_hosts)
    if "gemini" in installed_hosts:
        allowed.add(ONLINE_REVIEW_GEMINI_REL)
    return required, allowed


def validate_manifest(document: Any) -> tuple[set[str], dict[str, str]]:
    if not isinstance(document, dict):
        raise AddonError("manifest must contain a JSON object")
    if document.get("version") != VERSION:
        raise AddonError(
            f"unsupported manifest version: {document.get('version')!r}"
        )

    installed_value = document.get("installed_hosts")
    if not isinstance(installed_value, list) or not installed_value:
        raise AddonError("manifest installed_hosts must be a non-empty list")
    if any(not isinstance(host, str) or host not in KNOWN_HOSTS for host in installed_value):
        raise AddonError("manifest contains an unsupported host")
    installed_hosts = set(installed_value)
    if len(installed_hosts) != len(installed_value):
        raise AddonError("manifest contains duplicate hosts")

    files_value = document.get("files")
    if not isinstance(files_value, dict):
        raise AddonError("manifest files must be a JSON object")

    required_paths, allowed_paths = expected_files_for_hosts(installed_hosts)
    file_paths = set(files_value)
    if not required_paths <= file_paths or not file_paths <= allowed_paths:
        raise AddonError("manifest file list does not match its installed_hosts")

    files: dict[str, str] = {}
    for relative, digest in files_value.items():
        if not isinstance(relative, str) or relative not in ALL_MANAGED_PATHS:
            raise AddonError(f"manifest contains an unmanaged path: {relative!r}")
        if not isinstance(digest, str) or HASH_RE.fullmatch(digest) is None:
            raise AddonError(f"manifest contains an invalid SHA-256 for {relative}")
        files[relative] = digest
    return installed_hosts, files


def load_manifest(home: Path) -> tuple[set[str], dict[str, str]] | None:
    state, _, detail = target_state(home, MANIFEST_REL)
    if state == "missing":
        return None
    if state == "unsafe":
        raise AddonError(f"cannot safely read manifest: {detail}")

    manifest_path = home.joinpath(*parse_relative_path(MANIFEST_REL))
    try:
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AddonError(f"cannot parse manifest {manifest_path}: {exc}") from exc
    return validate_manifest(document)


def deploy(home: Path, source_dir: Path, selected_hosts: set[str], force: bool) -> int:
    previous = load_manifest(home)
    if previous is None:
        old_hosts: set[str] = set()
        old_files: dict[str, str] = {}
    else:
        old_hosts, old_files = previous

    new_hosts = old_hosts | selected_hosts
    source_to_target = dict(CORE_SOURCES)
    for host in selected_hosts:
        source_relative, target_relative = HOST_SKILLS[host]
        source_to_target[source_relative] = target_relative

    def optional_source_exists(root: Path, relative: str) -> bool:
        current = root
        parts = parse_relative_path(relative)
        for index, component in enumerate(parts):
            current = current / component
            try:
                info = current.lstat()
            except FileNotFoundError:
                return False
            except OSError as exc:
                raise AddonError(f"cannot inspect optional source {current}: {exc}") from exc
            if index < len(parts) - 1 and (
                stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            ):
                raise AddonError(f"unsafe source directory: {current}")
        return True

    for source_relative, target_relative in OPTIONAL_CORE_SOURCES.items():
        if optional_source_exists(source_dir, source_relative):
            source_to_target[source_relative] = target_relative

    payloads: dict[str, bytes] = {}
    for source_relative, target_relative in source_to_target.items():
        payloads[target_relative] = read_source_file(source_dir, source_relative)

    for host in new_hosts:
        source_relative, target_relative = RALPHLOOP_SKILLS[host]
        sibling_source = f"{RALPHLOOP_DIR}/{source_relative}"
        sibling_root = source_dir.parent
        if optional_source_exists(sibling_root, sibling_source):
            payloads[target_relative] = read_source_file(sibling_root, sibling_source)

    if INCLUDE_ONLINE_REVIEW and "gemini" in selected_hosts:
        sibling_root = source_dir.parent
        sibling_source = "multi-model-adversarial-review/hosts/gemini/SKILL.md"
        if optional_source_exists(sibling_root, sibling_source):
            payloads[ONLINE_REVIEW_GEMINI_REL] = read_source_file(
                sibling_root, sibling_source
            )

    for relative in payloads:
        state, digest, detail = target_state(home, relative)
        if state == "missing":
            continue
        if state == "unsafe":
            raise AddonError(f"refusing to replace {relative}: {detail}")
        if relative in old_files:
            if digest != old_files[relative] and not force:
                raise AddonError(
                    f"{relative} was modified after installation; use --force to replace it"
                )
        elif not force:
            raise AddonError(
                f"refusing to overwrite untracked file {relative}; use --force to replace it"
            )

    new_files = dict(old_files)
    for relative, data in payloads.items():
        mode = 0o755 if relative in (
            f"{CORE_DIR_REL}/runner.py",
            f"{CORE_DIR_REL}/hosts/cline/bridge.py",
        ) else 0o644
        atomic_write(home, relative, data, mode)
        new_files[relative] = sha256_bytes(data)

    atomic_write(home, MANIFEST_REL, manifest_bytes(new_hosts, new_files), 0o600)
    print(
        "DEPLOYED: hosts="
        + ",".join(sorted(new_hosts))
        + f"; core={home / CORE_DIR_REL}"
    )
    return 0


def doctor(home: Path) -> int:
    manifest_state_value, _, manifest_detail = target_state(home, MANIFEST_REL)

    if manifest_state_value == "missing":
        existing: list[str] = []
        unsafe: list[str] = []
        for relative in ALL_MANAGED_PATHS:
            state, _, detail = target_state(home, relative)
            if state == "present":
                existing.append(relative)
            elif state == "unsafe":
                unsafe.append(f"{relative}: {detail}")
        if not existing and not unsafe:
            print("UNINSTALLED (exit_code=0)")
            return 0
        for relative in existing:
            print(f"UNTRACKED: {relative}")
        for item in unsafe:
            print(f"UNSAFE: {item}")
        print("BROKEN (exit_code=1)")
        return 1

    if manifest_state_value == "unsafe":
        print(f"BROKEN: manifest: {manifest_detail}")
        print("BROKEN (exit_code=1)")
        return 1

    try:
        loaded = load_manifest(home)
        if loaded is None:
            raise AddonError("manifest disappeared while being inspected")
        _, files = loaded
    except AddonError as exc:
        print(f"BROKEN: manifest: {exc}")
        print("BROKEN (exit_code=1)")
        return 1

    issues: list[str] = []
    for relative, expected_digest in sorted(files.items()):
        state, actual_digest, detail = target_state(home, relative)
        if state == "missing":
            issues.append(f"MISSING: {relative}")
        elif state == "unsafe":
            issues.append(f"UNSAFE: {relative}: {detail}")
        elif actual_digest != expected_digest:
            issues.append(
                f"MODIFIED: {relative} expected={expected_digest} actual={actual_digest}"
            )

    for relative in sorted(set(ALL_MANAGED_PATHS) - set(files)):
        state, _, detail = target_state(home, relative)
        if state == "present":
            issues.append(f"UNTRACKED: {relative}")
        elif state == "unsafe":
            issues.append(f"UNSAFE: {relative}: {detail}")

    if issues:
        for issue in issues:
            print(issue)
        print("BROKEN (exit_code=1)")
        return 1

    print("HEALTHY (exit_code=0)")
    return 0


def unlink_managed_file(home: Path, relative: str) -> None:
    info = safe_lstat(home, relative)
    if info is None:
        return
    if stat.S_ISDIR(info.st_mode):
        raise AddonError(f"refusing to remove a directory as a file: {relative}")
    target = home.joinpath(*parse_relative_path(relative))
    try:
        target.unlink()
    except OSError as exc:
        raise AddonError(f"cannot remove {relative}: {exc}") from exc


def remove_if_empty_directory(home: Path, relative: str) -> None:
    try:
        info = safe_lstat(home, relative)
    except AddonError:
        return
    if info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        return
    directory = home.joinpath(*parse_relative_path(relative))
    try:
        directory.rmdir()
    except OSError:
        pass


def uninstall(home: Path, selected_hosts: set[str], force: bool) -> int:
    loaded = load_manifest(home)
    if loaded is None:
        present: list[str] = []
        unsafe: list[str] = []
        for relative in ALL_MANAGED_PATHS:
            state, _, detail = target_state(home, relative)
            if state == "present":
                present.append(relative)
            elif state == "unsafe":
                unsafe.append(f"{relative}: {detail}")
        if present or unsafe:
            for relative in present:
                print(f"UNTRACKED: {relative}", file=sys.stderr)
            for item in unsafe:
                print(f"UNSAFE: {item}", file=sys.stderr)
            print("refusing to uninstall without a valid manifest", file=sys.stderr)
            return 1
        print("UNINSTALLED: nothing was installed")
        return 0

    installed_hosts, files = loaded
    hosts_to_remove = installed_hosts & selected_hosts
    if not hosts_to_remove:
        print("UNINSTALL: no installed files matched the selected hosts")
        return 0

    problems: list[str] = []
    unsafe_paths: list[str] = []
    for relative, expected_digest in sorted(files.items()):
        state, actual_digest, detail = target_state(home, relative)
        if state == "unsafe":
            unsafe_paths.append(f"{relative}: {detail}")
        elif state == "missing":
            problems.append(f"MISSING: {relative}")
        elif actual_digest != expected_digest:
            problems.append(
                f"MODIFIED: {relative} expected={expected_digest} actual={actual_digest}"
            )

    if unsafe_paths:
        for item in unsafe_paths:
            print(f"UNSAFE: {item}", file=sys.stderr)
        print("refusing to uninstall unsafe targets", file=sys.stderr)
        return 1

    if problems and not force:
        for problem in problems:
            print(problem, file=sys.stderr)
        print("refusing to remove files that are missing or externally modified; use --force", file=sys.stderr)
        return 1

    remaining_hosts = installed_hosts - hosts_to_remove
    host_roots = {
        HOST_SKILLS[host][1].split("/", 1)[0]
        for host in hosts_to_remove
    }
    paths_to_remove = [
        relative
        for relative in files
        if relative.split("/", 1)[0] in host_roots
    ]
    if not remaining_hosts:
        # Remove every manifest-tracked file, including optional skills and core modules.
        paths_to_remove = list(files)

    for relative in paths_to_remove:
        unlink_managed_file(home, relative)

    if remaining_hosts:
        remaining_files = {
            relative: digest
            for relative, digest in files.items()
            if relative not in {HOST_SKILLS[host][1] for host in hosts_to_remove}
            and not (
                "gemini" in hosts_to_remove
                and relative == ONLINE_REVIEW_GEMINI_REL
            )
        }
        atomic_write(
            home,
            MANIFEST_REL,
            manifest_bytes(remaining_hosts, remaining_files),
            0o600,
        )
    else:
        unlink_managed_file(home, MANIFEST_REL)

    for host in hosts_to_remove:
        skill_target = HOST_SKILLS[host][1]
        skill_directory = str(PurePosixPath(skill_target).parent)
        remove_if_empty_directory(home, skill_directory)
        if host == "gemini":
            remove_if_empty_directory(
                home, str(PurePosixPath(ONLINE_REVIEW_GEMINI_REL).parent)
            )
    if not remaining_hosts:
        remove_if_empty_directory(home, CORE_DIR_REL)

    print("UNINSTALLED: hosts=" + ",".join(sorted(hosts_to_remove)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deploy, inspect, or uninstall veryfd-local-subagents."
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--deploy", action="store_true", help="deploy the addon (default)")
    actions.add_argument("--doctor", action="store_true", help="check installed files")
    actions.add_argument("--uninstall", action="store_true", help="remove installed files")
    parser.add_argument(
        "--host",
        default="cline",
        help="cline, gemini, all, or a comma-separated host list (default: cline)",
    )
    parser.add_argument(
        "--home-dir",
        default=os.environ.get("HOME") or str(Path.home()),
        help="HOME directory to manage (default: $HOME)",
    )
    parser.add_argument(
        "--source-dir",
        default=str(REPO_ROOT / "addons" / "veryfd-local-subagents"),
        help="addon source directory",
    )
    parser.add_argument(
        "--include-online-review",
        action="store_true",
        help="deploy the optional Gemini multi-model adversarial review skill",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="allow replacing or removing modified files",
    )
    return parser


def main() -> int:
    global INCLUDE_ONLINE_REVIEW
    parser = build_parser()
    args = parser.parse_args()
    INCLUDE_ONLINE_REVIEW = args.include_online_review
    try:
        selected_hosts = parse_hosts(args.host)
        home = Path(args.home_dir).expanduser().resolve()
        source_dir = Path(args.source_dir).expanduser().resolve()

        if args.doctor:
            return doctor(home)
        if args.uninstall:
            return uninstall(home, selected_hosts, args.force)
        return deploy(home, source_dir, selected_hosts, args.force)
    except (AddonError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
