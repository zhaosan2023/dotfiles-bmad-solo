import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


parsers = load_module("phase2_parsers_under_test", "phase2_parsers.py")
cascade = load_module("phase2_cascade_under_test", "phase2_cascade.py")


class ParserTests(unittest.TestCase):
    def test_pytest_failure_collection_error_and_crash(self):
        failed = parsers.parse_test_output(
            "pytest", 1, "collected 3 items\n1 failed, 2 passed", ""
        )
        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(failed["total_failures"], 1)
        self.assertTrue(failed["comparable"])

        collection = parsers.parse_test_output(
            "pytest", 1, "collected 1 item\n1 error", ""
        )
        self.assertEqual(collection["failed"], 0)
        self.assertEqual(collection["errors"], 1)
        self.assertEqual(collection["total_failures"], 1)
        self.assertEqual(collection["status"], "FAIL")

        crash = parsers.parse_test_output("pytest", 1, "", "process crashed")
        self.assertEqual(crash["status"], "UNMEASURABLE")
        self.assertFalse(crash["comparable"])

    def test_progress_requires_stable_suite(self):
        previous = parsers.parse_test_output(
            "pytest", 1,
            "collected 2 items\ntest_mod.py::test_a\n1 failed, 1 passed", "",
        )
        improved = parsers.parse_test_output(
            "pytest", 0,
            "collected 2 items\ntest_mod.py::test_a\n2 passed", "",
        )
        self.assertEqual(parsers.compare_progress(previous, improved), "IMPROVED")

        different_fingerprint = parsers.parse_test_output(
            "pytest", 1,
            "collected 2 items\ntest_mod.py::test_b\n1 failed, 1 passed", "",
        )
        self.assertNotEqual(
            previous["suite_fingerprint"], different_fingerprint["suite_fingerprint"]
        )
        self.assertEqual(
            parsers.compare_progress(previous, different_fingerprint), "UNMEASURABLE"
        )
        changed_collection = parsers.parse_test_output(
            "pytest", 1,
            "collected 3 items\ntest_mod.py::test_a\n1 failed, 2 passed", "",
        )
        self.assertEqual(parsers.compare_progress(previous, changed_collection), "UNMEASURABLE")

    def test_unittest_counts_and_pass(self):
        failed = parsers.parse_test_output(
            "unittest", 1, "Ran 4 tests in 0.1s\nFAILED (failures=1, errors=1)", ""
        )
        self.assertEqual(failed["total_failures"], 2)
        self.assertEqual(failed["failed"], 1)
        self.assertEqual(failed["errors"], 1)
        passed = parsers.parse_test_output("unittest", 0, "Ran 3 tests\nOK", "")
        self.assertEqual(passed["status"], "PASS")
        self.assertEqual(passed["total_failures"], 0)


class SafeContextReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "small.py").write_text("value\n", encoding="utf-8")
        (self.root / "src" / "large.py").write_text("12345", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def reader(self, **kwargs):
        limits = {"max_single_bytes": 100, "max_role_reads": 3, "max_task_bytes": 100}
        limits.update(kwargs)
        return parsers.SafeContextReader(self.root, ("src",), **limits)

    def test_valid_read_and_budgets(self):
        reader = self.reader(max_role_reads=1)
        self.assertEqual(reader.read_files("M1", ["src/small.py"]), {"src/small.py": "value\n"})
        with self.assertRaises(parsers.ContextBudgetError) as caught:
            reader.read_files("M1", ["src/small.py"])
        self.assertEqual(caught.exception.code, "ROLE_READ_LIMIT")

        reader = self.reader(max_task_bytes=2)
        with self.assertRaises(parsers.ContextBudgetError) as caught:
            reader.read_files("M1", ["src/small.py"])
        self.assertEqual(caught.exception.code, "TASK_BYTE_BUDGET")

    def test_traversal_and_symlink_escape(self):
        with self.assertRaises(parsers.ContextBudgetError) as caught:
            self.reader().read_files("M1", ["src/../outside"])
        self.assertEqual(caught.exception.code, "INVALID_PATH")

        outside = Path(self.temp.name).parent / (Path(self.temp.name).name + "-outside")
        outside.write_text("secret", encoding="utf-8")
        link = self.root / "src" / "escape"
        try:
            link.symlink_to(outside)
        except (NotImplementedError, OSError):
            outside.unlink(missing_ok=True)
            self.skipTest("symlinks are unavailable")
        try:
            with self.assertRaises(parsers.ContextBudgetError) as caught:
                self.reader().read_files("M1", ["src/escape"])
            self.assertEqual(caught.exception.code, "PATH_OUTSIDE_WORKTREE")
        finally:
            link.unlink(missing_ok=True)
            outside.unlink(missing_ok=True)

    def test_nonpositive_limits_disable_reads(self):
        for limits in ({"max_single_bytes": 0}, {"max_role_reads": 0}, {"max_task_bytes": 0}):
            with self.subTest(limits=limits):
                with self.assertRaises(parsers.ContextBudgetError) as caught:
                    self.reader(**limits).read_files("M1", ["src/small.py"])
                self.assertEqual(caught.exception.code, "AUTO_READ_DISABLED")


def roles(rounds=(2, 2, 2)):
    return [(name, f"model-{name}", count) for name, count in zip(("M1", "M2", "M3"), rounds)]


def report(status="FAIL", failures=1, exit_code=1):
    return {"status": status, "total_failures": failures, "exit_code": exit_code,
            "comparable": True, "collected": 2, "suite_fingerprint": "stable"}


def outcome(passed):
    return {"applied": True, "patch_sha256": "abc",
            "test_report": report("PASS", 0, 0) if passed else report(),
            "executed_checks": [{"exit_code": 0 if passed else 1}]}


class CascadeTests(unittest.TestCase):
    def setUp(self):
        self.available = [f"model-M{i}" for i in range(1, 4)]

    def test_unavailable_model_fails_closed_without_call(self):
        calls = []
        with self.assertRaises(cascade.CascadeError) as caught:
            cascade.run_cascade("code", "sha", [("M1", "missing", 1)], [],
                                lambda **kw: calls.append(kw), lambda *a: outcome(True))
        self.assertEqual(caught.exception.code, "MODEL_UNAVAILABLE")
        self.assertEqual(calls, [])

    def test_stall_switches_role_and_stops_on_success(self):
        seen = []
        def model(role_name, **kwargs):
            seen.append(role_name)
            return {"patch": role_name}
        def apply(role_name, round_num, candidate):
            return outcome(role_name == "M2")
        result = cascade.run_cascade("code", "sha", roles(), self.available, model, apply)
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(seen, ["M1", "M1", "M2"])
        self.assertEqual([entry["role"] for entry in result["history"]], ["M1", "M1", "M2"])

    def test_m3_can_win_after_m1_and_m2_fail(self):
        seen = []
        def model(role_name, **kwargs):
            seen.append(role_name)
            return {"patch": role_name}
        result = cascade.run_cascade(
            "code", "sha", roles((1, 1, 1)), self.available, model,
            lambda role_name, round_num, candidate: outcome(role_name == "M3"),
        )
        self.assertEqual(seen, ["M1", "M2", "M3"])
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["exit_code"], 0)

    def test_missing_context_read_does_not_consume_repair_round(self):
        calls = []
        class Reader:
            def read_files(self, role, paths):
                self.assertion = (role, paths)
                return {paths[0]: "source"}
        reader = Reader()
        def model(role_name, context=None, **kwargs):
            calls.append(context)
            return {"status": "MISSING_CONTEXT", "paths": ["src/a.py"]} if len(calls) == 1 else {"patch": "ok"}
        result = cascade.run_cascade(
            "code", "sha", [("M1", "model-M1", 1)], self.available, model,
            lambda *args: outcome(True), context_reader=reader,
        )
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(len(result["history"]), 1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(reader.assertion, ("M1", ["src/a.py"]))
        self.assertEqual(calls[1], {"src/a.py": "source"})

    def test_missing_context_without_reader_fails(self):
        result = cascade.run_cascade(
            "code", "sha", [("M1", "model-M1", 2)], self.available,
            lambda **kwargs: {"status": "MISSING_CONTEXT", "paths": ["src/a.py"]},
            lambda *args: outcome(True),
        )
        self.assertEqual(result["status"], "MISSING_CONTEXT")
        self.assertEqual(result["exit_code"], 1)

    def test_deadline_stops_immediately(self):
        ticks = iter((0.0, 1.0))
        calls = []
        result = cascade.run_cascade(
            "code", "sha", roles((1, 1, 1)), self.available,
            lambda **kwargs: calls.append("model"), lambda *args: calls.append("apply"),
            deadline_sec=0.5, clock=lambda: next(ticks),
        )
        self.assertEqual(result["status"], "TIMEOUT")
        self.assertEqual(result["exit_code"], 1)
        self.assertEqual(calls, [])

    def test_exhausted_unmeasurable_roles_fail(self):
        seen = []
        result = cascade.run_cascade(
            "code", "sha", roles((1, 1, 1)), self.available,
            lambda role_name, **kwargs: seen.append(role_name),
            lambda *args: {"applied": False, "test_report": report("UNMEASURABLE", 0, 1),
                           "executed_checks": [{"exit_code": 1}]},
        )
        self.assertEqual(seen, ["M1", "M2", "M3"])
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["exit_code"], 1)

    def test_invalid_debug_red_gates_do_not_call_models(self):
        invalid = [
            {"status": "UNMEASURABLE", "total_failures": 0, "exit_code": 1},
            {"status": "FAIL", "total_failures": 1, "exit_code": 1,
             "collection_error": True},
            {"status": "FAIL", "total_failures": 1, "exit_code": 0},
        ]
        for red in invalid:
            with self.subTest(red=red):
                calls = []
                result = cascade.run_cascade(
                    "debug", "sha", roles((1, 1, 1)), self.available,
                    lambda **kwargs: calls.append("model"), lambda *args: calls.append("apply"),
                    red_gate_check=lambda sha: red,
                )
                self.assertEqual(result["status"], "RED_GATE_FAILED")
                self.assertEqual(result["exit_code"], 1)
                self.assertEqual(calls, [])

    def test_valid_debug_gate_then_fix_passes_green_gate(self):
        seen = []
        red = {"status": "FAIL", "total_failures": 1, "exit_code": 1}
        result = cascade.run_cascade(
            "debug", "sha", roles((1, 1, 1)), self.available,
            lambda role_name, **kwargs: seen.append(role_name),
            lambda *args: outcome(True), red_gate_check=lambda sha: red,
        )
        self.assertEqual(seen, ["M1"])
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["red_gate"], red)


if __name__ == "__main__":
    unittest.main()
