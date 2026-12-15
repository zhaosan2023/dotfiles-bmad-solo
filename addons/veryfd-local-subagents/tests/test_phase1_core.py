from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import mock

ADDON_ROOT = Path(__file__).resolve().parents[1]
if str(ADDON_ROOT) not in sys.path:
    sys.path.insert(0, str(ADDON_ROOT))

import phase1_core as core
import runner


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise AssertionError(f"git {args!r} failed: {result.stderr}")
    return result.stdout.strip()


def init_repo(repo: Path) -> None:
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "phase1-test@example.invalid")
    git(repo, "config", "user.name", "Phase 1 Tests")
    (repo / "tracked.txt").write_text("base\n", encoding="utf-8")
    (repo / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "initial")


class BaselineTests(unittest.TestCase):
    def test_base_sha_is_frozen_and_dirty_worktree_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            init_repo(repo)
            baseline = core.prepare_baseline(repo)
            original_sha = git(repo, "rev-parse", "HEAD")
            self.assertEqual(baseline["base_sha"], original_sha)
            (repo / "tracked.txt").write_text("dirty\n", encoding="utf-8")
            with self.assertRaises(core.Phase1Error) as caught:
                core.prepare_baseline(repo)
            self.assertEqual(caught.exception.code, "DIRTY_WORKTREE")
            git(repo, "add", "tracked.txt")
            git(repo, "commit", "-qm", "advance head")
            frozen = core.prepare_baseline(repo, base_ref=original_sha)
            self.assertEqual(frozen["base_sha"], original_sha)

    def test_dirty_snapshot_uses_temp_index_and_excludes_ignored_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            init_repo(repo)
            index = repo / ".git" / "index"
            original_index = index.read_bytes()
            (repo / "tracked.txt").write_text("working change\n", encoding="utf-8")
            (repo / "untracked.txt").write_text("new file\n", encoding="utf-8")
            (repo / "ignored.txt").write_text("must not enter snapshot\n", encoding="utf-8")
            allocated: list[str] = []
            real_mkstemp = core.tempfile.mkstemp

            def record_index(*args: object, **kwargs: object) -> tuple[int, str]:
                fd, name = real_mkstemp(*args, **kwargs)
                allocated.append(name)
                return fd, name

            with mock.patch.object(core.tempfile, "mkstemp", side_effect=record_index):
                baseline = core.prepare_baseline(repo, snapshot_dirty=True)
            self.assertTrue(baseline["dirty_snapshotted"])
            self.assertEqual(baseline["effective_sha"], baseline["snapshot_sha"])
            self.assertEqual(index.read_bytes(), original_index)
            self.assertTrue(allocated)
            self.assertTrue(all(not Path(name).exists() for name in allocated))

            detached = root / "detached"
            git(repo, "worktree", "add", "--detach", str(detached), baseline["effective_sha"])
            self.assertEqual((detached / "tracked.txt").read_text(encoding="utf-8"), "working change\n")
            self.assertEqual((detached / "untracked.txt").read_text(encoding="utf-8"), "new file\n")
            self.assertFalse((detached / "ignored.txt").exists())


class OperationTests(unittest.TestCase):
    def test_create_overwrite_replace_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "overwrite.txt").write_text("old\n", encoding="utf-8")
            (root / "edit.txt").write_text("before marker after\n", encoding="utf-8")
            (root / "remove.txt").write_text("remove me\n", encoding="utf-8")
            changed = core.validate_and_apply_operations(root, [
                {"op": "create", "path": "new/nested.txt", "content": "created\n"},
                {"op": "overwrite", "path": "overwrite.txt", "content": "new\n"},
                {"op": "replace", "path": "edit.txt", "search": "marker", "replace": "updated"},
                {"op": "delete", "path": "remove.txt"},
            ])
            self.assertEqual(changed, ["new/nested.txt", "overwrite.txt", "edit.txt", "remove.txt"])
            self.assertEqual((root / "new/nested.txt").read_text(encoding="utf-8"), "created\n")
            self.assertEqual((root / "overwrite.txt").read_text(encoding="utf-8"), "new\n")
            self.assertEqual((root / "edit.txt").read_text(encoding="utf-8"), "before updated after\n")
            self.assertFalse((root / "remove.txt").exists())

    def test_replace_requires_exactly_one_match(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "text.txt"
            for text, search, expected_count in (("nothing here", "missing", 0), ("x x", "x", 2)):
                target.write_text(text, encoding="utf-8")
                with self.assertRaises(core.Phase1Error) as caught:
                    core.validate_and_apply_operations(root, [{
                        "op": "replace", "path": "text.txt", "search": search, "replace": "y",
                    }])
                self.assertEqual(caught.exception.code, "OP_VALIDATION_ERROR")
                self.assertIn(f"found {expected_count}", caught.exception.message)
                self.assertEqual(target.read_text(encoding="utf-8"), text)

    def test_prevalidation_rejects_unsafe_duplicate_and_wrong_type_targets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "file.txt").write_text("safe\n", encoding="utf-8")
            (root / "directory").mkdir()
            outside = Path(temporary).parent / (Path(temporary).name + "-outside")
            outside.mkdir()
            try:
                (root / "escape").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                (outside / "sentinel").unlink(missing_ok=True)
                outside.rmdir()
                self.skipTest("symlinks are unavailable")
            invalid_batches = [
                [{"op": "create", "path": "fresh.txt", "content": "a"},
                 {"op": "create", "path": "fresh.txt", "content": "b"}],
                [{"op": "create", "path": "../outside.txt", "content": "x"}],
                [{"op": "create", "path": ".git/config", "content": "x"}],
                [{"op": "create", "path": "escape/escaped.txt", "content": "x"}],
                [{"op": "overwrite", "path": "directory", "content": "x"}],
            ]
            try:
                for operations in invalid_batches:
                    with self.subTest(operations=operations):
                        with self.assertRaises(core.Phase1Error) as caught:
                            core.validate_and_apply_operations(root, operations)
                        self.assertEqual(caught.exception.code, "OP_VALIDATION_ERROR")
                self.assertFalse((outside / "escaped.txt").exists())
                self.assertFalse((root / "fresh.txt").exists())
                self.assertEqual((root / "file.txt").read_text(encoding="utf-8"), "safe\n")
            finally:
                (root / "escape").unlink(missing_ok=True)
                outside.rmdir()

    def test_mid_batch_apply_failure_rolls_back_all_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            git(root, "init", "-q")
            git(root, "config", "user.email", "phase1-test@example.invalid")
            git(root, "config", "user.name", "Phase 1 Tests")
            existing = root / "existing.txt"
            existing.write_text("original\n", encoding="utf-8")
            git(root, "add", ".")
            git(root, "commit", "-qm", "clean")
            created = root / "created.txt"
            real_write = Path.write_bytes
            failed = False

            def fail_once(path: Path, data: bytes) -> int:
                nonlocal failed
                if path == existing and not failed:
                    failed = True
                    raise OSError("injected write failure")
                return real_write(path, data)

            with mock.patch.object(Path, "write_bytes", fail_once):
                with self.assertRaises(core.Phase1Error) as caught:
                    core.validate_and_apply_operations(root, [
                        {"op": "create", "path": "created.txt", "content": "temporary"},
                        {"op": "overwrite", "path": "existing.txt", "content": "changed"},
                    ])
            self.assertEqual(caught.exception.code, "OP_APPLY_ERROR")
            self.assertFalse(created.exists())
            self.assertEqual(existing.read_text(encoding="utf-8"), "original\n")
            self.assertEqual(git(root, "status", "--porcelain"), "")


class DiffAndGateTests(unittest.TestCase):
    def test_canonical_diff_and_sha256_match(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            init_repo(repo)
            base = git(repo, "rev-parse", "HEAD")
            (repo / "tracked.txt").write_text("changed\n", encoding="utf-8")
            diff, digest = core.generate_canonical_diff(repo, base)
            self.assertIn("diff --git a/tracked.txt b/tracked.txt", diff)
            self.assertIn("-base", diff)
            self.assertIn("+changed", diff)
            self.assertEqual(digest, hashlib.sha256(diff.encode("utf-8")).hexdigest())

    def test_evaluate_gate_requires_success_and_executed_passing_checks(self) -> None:
        passing = [{"name": "tests", "executed": True, "exit_code": 0}]
        self.assertEqual(core.evaluate_gate("SUCCESS", passing),
                         ("SUCCESS", 0, "ALL_REQUIRED_CHECKS_PASSED"))
        self.assertEqual(core.evaluate_gate("MISSING_CONTEXT", passing)[1], 1)
        self.assertEqual(core.evaluate_gate("SUCCESS", [])[1], 1)
        self.assertEqual(core.evaluate_gate("SUCCESS", [{"executed": False, "exit_code": 0}])[1], 1)
        self.assertEqual(core.evaluate_gate("SUCCESS", [{"executed": True, "exit_code": 1}])[1], 1)


class RunnerMainTests(unittest.TestCase):
    def test_main_help_exits_successfully(self) -> None:
        output = StringIO()
        errors = StringIO()
        with mock.patch.object(sys, "argv", [str(Path(runner.__file__)), "--help"]):
            try:
                with redirect_stdout(output), redirect_stderr(errors):
                    result = runner.main()
            except SystemExit as exc:
                result = exc.code
        self.assertEqual(result, 0)
        self.assertTrue(output.getvalue() or errors.getvalue())


if __name__ == "__main__":
    unittest.main()
