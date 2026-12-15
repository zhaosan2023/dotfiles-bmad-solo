import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ADDON = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CORE = next(ADDON.rglob("phase1_core.py")).parent
phase1 = load_module("phase4_phase1_core", CORE / "phase1_core.py")
parsers = load_module("phase4_phase2_parsers", CORE / "phase2_parsers.py")
cascade = load_module("phase4_phase2_cascade", CORE / "phase2_cascade.py")


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout.strip()


def make_repo(root):
    repo = Path(root)
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "phase4@example.invalid")
    git(repo, "config", "user.name", "Phase Four")
    (repo / "buggy.py").write_text("def value():\n    return 1\n")
    (repo / "test_bug.py").write_text(
        "import unittest\nfrom buggy import value\n\n"
        "class ValueTests(unittest.TestCase):\n"
        "    def test_value(self):\n        self.assertEqual(value(), 2)\n"
    )
    (repo / "test_green.py").write_text(
        "import unittest\nfrom buggy import value\n\n"
        "class GreenTests(unittest.TestCase):\n"
        "    def test_value(self):\n        self.assertEqual(value(), 1)\n"
    )
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "baseline")
    return repo


def isolated_check(repo, base_sha, test_module, operations=None):
    with tempfile.TemporaryDirectory(prefix="phase4-worktree-") as temp:
        worktree = Path(temp) / "tree"
        git(repo, "worktree", "add", "--detach", str(worktree), base_sha)
        try:
            if operations is not None:
                phase1.validate_and_apply_operations(worktree, operations)
            result = subprocess.run(
                [sys.executable, "-m", "unittest", "-v", test_module],
                cwd=worktree, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, check=False,
            )
            report = parsers.parse_test_output(
                "unittest", result.returncode, result.stdout, result.stderr
            )
            diff, digest = phase1.generate_canonical_diff(worktree, base_sha)
            return report, result.returncode, diff, digest
        finally:
            subprocess.run(
                ["git", "worktree", "remove", "--force", str(worktree)],
                cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                check=False,
            )


def patch(replacement):
    return {"operations": [{
        "op": "replace", "path": "buggy.py",
        "search": "return 1", "replace": f"return {replacement}",
    }]}


class CascadeE2ETests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="phase4-repo-")
        self.repo = make_repo(Path(self.temp.name) / "repo")
        self.base = phase1.prepare_baseline(self.repo)["base_sha"]

    def tearDown(self):
        self.temp.cleanup()

    def test_code_cascade_real_worktree_hash_and_clean_repository(self):
        calls, diffs = [], {}

        def model(role_name, **kwargs):
            calls.append(role_name)
            return patch(3 if role_name == "M1" else 2)

        def apply(role, round_num, candidate):
            report, code, diff, digest = isolated_check(
                self.repo, self.base, "test_bug", candidate["operations"]
            )
            diffs[role] = diff
            return {
                "applied": True, "test_report": report, "patch_sha256": digest,
                "executed_checks": [{"executed": True, "exit_code": code}],
            }

        result = cascade.run_cascade(
            "code", self.base,
            [("M1", "model-a", 2), ("M2", "model-b", 1), ("M3", "model-c", 1)],
            ["model-a", "model-b", "model-c"], model, apply,
        )
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["winner_role"], "M2")
        self.assertEqual(calls, ["M1", "M1", "M2"])
        self.assertEqual(
            result["patch_sha256"], hashlib.sha256(diffs["M2"].encode()).hexdigest()
        )
        self.assertTrue(diffs["M2"])
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_debug_invalid_red_gate_blocks_and_frozen_red_gate_is_fixed(self):
        roles = [("M1", "model-a", 1)]
        available = ["model-a"]
        calls = []

        def model(role_name, **kwargs):
            calls.append(role_name)
            return patch(2)

        def apply(role, round_num, candidate):
            report, code, _, digest = isolated_check(
                self.repo, self.base, "test_bug", candidate["operations"]
            )
            return {"applied": True, "test_report": report, "patch_sha256": digest,
                    "executed_checks": [{"executed": True, "exit_code": code}]}

        invalid = cascade.run_cascade(
            "debug", self.base, roles, available, model, apply,
            red_gate_check=lambda sha: isolated_check(
                self.repo, sha, "test_green"
            )[0],
        )
        self.assertEqual((invalid["status"], invalid["exit_code"]), ("RED_GATE_FAILED", 1))
        self.assertEqual(invalid["red_gate"]["status"], "PASS")
        self.assertEqual(calls, [])

        red_reports = []

        def red_gate(sha):
            report = isolated_check(self.repo, sha, "test_bug")[0]
            red_reports.append(report)
            return report

        fixed = cascade.run_cascade(
            "debug", self.base, roles, available, model, apply,
            red_gate_check=red_gate,
        )
        self.assertEqual(red_reports[0]["status"], "FAIL")
        self.assertGreaterEqual(red_reports[0]["total_failures"], 1)
        self.assertEqual((fixed["status"], fixed["exit_code"]), ("SUCCESS", 0))
        self.assertEqual(fixed["winner_role"], "M1")

    def test_unexecuted_gate_unavailable_model_deadline_and_failed_candidate(self):
        status, code, _ = phase1.evaluate_gate("SUCCESS", [])
        self.assertEqual((status, code), ("FAILURE", 1))

        roles = [("M1", "missing", 1)]
        with self.assertRaises(cascade.CascadeError) as caught:
            cascade.run_cascade("code", self.base, roles, [], lambda **kw: None,
                                lambda *args: {})
        self.assertEqual(caught.exception.code, "MODEL_UNAVAILABLE")

        timed = cascade.run_cascade(
            "code", self.base, [("M1", "model-a", 1)], ["model-a"],
            lambda **kw: patch(2), lambda *args: {}, deadline_sec=0,
        )
        self.assertEqual((timed["status"], timed["exit_code"]), ("TIMEOUT", 1))

        def failing_apply(role, round_num, candidate):
            report, result_code, _, digest = isolated_check(
                self.repo, self.base, "test_bug", candidate["operations"]
            )
            return {"applied": True, "test_report": report, "patch_sha256": digest,
                    "executed_checks": [{"executed": True, "exit_code": result_code}]}

        failed = cascade.run_cascade(
            "code", self.base, [("M1", "model-a", 1)], ["model-a"],
            lambda **kw: patch(3), failing_apply,
        )
        self.assertEqual((failed["status"], failed["exit_code"]), ("FAILED", 1))
        self.assertEqual(failed["history"][0]["test_report"]["status"], "FAIL")


class DispatchE2ETests(unittest.TestCase):
    def test_dual_host_deploy_doctor_and_uninstall(self):
        dispatch = REPO / "scripts" / "dispatch_addons.sh"
        with tempfile.TemporaryDirectory(prefix="phase4-home-") as temp:
            home = Path(temp) / "home"
            home.mkdir()
            env = os.environ.copy()
            env["HOME"] = str(home)

            def run(*args):
                result = subprocess.run(
                    [sys.executable, str(dispatch), *args, "--host", "all",
                     "--home-dir", str(home)],
                    cwd=REPO, env=env, text=True, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result

            run("--deploy")
            for host_root in (home / ".cline" / "skills",
                              home / ".gemini" / "config" / "skills"):
                for addon in ("veryfd-local-subagents",
                              "veryfd-ralphloop-multicodedebug"):
                    self.assertTrue((host_root / addon / "SKILL.md").is_file())

            core_names = ("runner.py", "phase1_core.py", "phase2_parsers.py",
                          "phase2_cascade.py")
            core_paths = {}
            for name in core_names:
                core_paths[name] = list(home.rglob(name))
                self.assertTrue(core_paths[name], f"deployed core is missing {name}")

            run("--doctor")
            run("--uninstall")
            for host_root in (home / ".cline" / "skills",
                              home / ".gemini" / "config" / "skills"):
                for addon in ("veryfd-local-subagents",
                              "veryfd-ralphloop-multicodedebug"):
                    self.assertFalse((host_root / addon / "SKILL.md").exists())
            for paths in core_paths.values():
                for path in paths:
                    self.assertFalse(path.exists(), f"managed file remains: {path}")


if __name__ == "__main__":
    unittest.main()
