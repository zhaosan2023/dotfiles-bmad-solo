import importlib.util
import tempfile
import unittest
from pathlib import Path


SCANNER_PATH = Path(__file__).resolve().parents[1] / "phase5_scanner.py"
_SPEC = importlib.util.spec_from_file_location("phase5_scanner", SCANNER_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(f"Cannot load scanner from {SCANNER_PATH}")
scanner = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(scanner)


def write_file(root: Path, relative: str, content: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


class Phase5ScannerTests(unittest.TestCase):
    def assert_security_error(self, root: Path, path: str) -> None:
        with self.assertRaises(scanner.ScannerBudgetError) as caught:
            scanner.build_context_bundle(root, [path])
        self.assertEqual(caught.exception.code, "PATH_SECURITY_ERROR")

    def test_repeatability_and_deterministic_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(root, "src/app.py", "import helper\nvalue = 1\n")
            write_file(root, "helper.py", "helper_value = 2\n")
            write_file(root, "tests/test_app.py", "def test_app():\n    pass\n")
            write_file(root, "notes.py", "signal appears here\n")

            first = scanner.build_context_bundle(
                root,
                ["src/app.py"],
                ["tests/test_app.py"],
                query_terms=["signal"],
            )
            second = scanner.build_context_bundle(
                root,
                ["src/app.py"],
                ["tests/test_app.py"],
                query_terms=["signal"],
            )

            self.assertEqual(first["context_text"], second["context_text"])
            self.assertEqual(first["selected"], second["selected"])
            self.assertEqual(
                [item["path"] for item in first["selected"]],
                ["src/app.py", "tests/test_app.py", "helper.py", "notes.py"],
            )

    def test_required_priority_and_utf8_audit_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(root, "src/target.py", 'import helper\nname = "café"\n')
            write_file(root, "helper.py", "helper_value = 1\n")
            trace_path = write_file(
                root, "src/trace.py", "\n".join(f"step_{n}" for n in range(1, 61)) + "\n"
            )
            write_file(root, "tests/test_target.py", "def test_target():\n    assert True\n")
            traceback = f'  File "{trace_path}", line 30, in run\n'

            result = scanner.build_context_bundle(
                root,
                ["src/target.py"],
                ["tests/test_target.py"],
                traceback_text=traceback,
            )

            selected = result["selected"]
            self.assertEqual(
                [(item["path"], item["reason"]) for item in selected],
                [
                    ("src/target.py", "target"),
                    ("src/trace.py", "traceback"),
                    ("tests/test_target.py", "test"),
                    ("helper.py", "local_import"),
                ],
            )
            self.assertEqual(
                [item["line_range"] for item in selected],
                ["1-2", "5-55", "1-2", "1-1"],
            )
            self.assertEqual(
                result["context_bytes"],
                len(result["context_text"].encode("utf-8")),
            )
            self.assertEqual(result["context_bytes"], sum(item["bytes"] for item in selected))
            self.assertIn('2: name = "café"\n', result["context_text"])

    def test_budget_expands_for_required_files_and_omits_optional(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_lines = ["import helper"] + ["x"] * 24
            test_lines = ["def test_item():", "    pass"]
            write_file(root, "target.py", "\n".join(target_lines) + "\n")
            write_file(root, "tests/test_budget.py", "\n".join(test_lines) + "\n")
            write_file(root, "helper.py", "helper_value = 1\n")

            result = scanner.build_context_bundle(
                root,
                ["target.py"],
                ["tests/test_budget.py"],
                default_budget_bytes=200,
                hard_budget_bytes=500,
            )

            self.assertTrue(result["budget_expanded"])
            self.assertGreater(result["context_bytes"], 200)
            self.assertLessEqual(result["context_bytes"], 500)
            self.assertEqual(
                [(item["path"], item["reason"]) for item in result["selected"]],
                [("target.py", "target"), ("tests/test_budget.py", "test")],
            )
            self.assertEqual(result["selected"][0]["line_range"], "1-25")
            self.assertEqual(result["selected"][1]["line_range"], "1-2")
            self.assertNotIn("helper.py", [item["path"] for item in result["selected"]])
            self.assertIn("25: x\n", result["context_text"])
            self.assertIn("2:     pass\n", result["context_text"])

    def test_required_context_over_hard_budget_raises(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(root, "large.py", "value = '" + "z" * 200 + "'\n")

            with self.assertRaises(scanner.ScannerBudgetError) as caught:
                scanner.build_context_bundle(
                    root,
                    ["large.py"],
                    default_budget_bytes=50,
                    hard_budget_bytes=100,
                )

            self.assertEqual(caught.exception.code, "CONTEXT_BUDGET_EXCEEDED")

    def test_rejects_absolute_traversal_and_git_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assert_security_error(root, str(root / "absolute.py"))
            self.assert_security_error(root, "../outside.py")
            self.assert_security_error(root, ".git/config")

    def test_rejects_symlink_escaping_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            external_file = write_file(Path(outside), "secret.py", "secret = True\n")
            link = root / "escape.py"
            try:
                link.symlink_to(external_file)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"Symlinks unavailable: {exc}")
            self.assert_security_error(root, "escape.py")

    def test_syntax_error_is_recorded_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_file(root, "broken.py", "def broken(:\n    pass\n")

            result = scanner.build_context_bundle(root, ["broken.py"])

            self.assertEqual([item["path"] for item in result["selected"]], ["broken.py"])
            self.assertEqual(len(result["parse_errors"]), 1)
            self.assertEqual(result["parse_errors"][0]["path"], "broken.py")
            self.assertTrue(result["parse_errors"][0]["error"])


if __name__ == "__main__":
    unittest.main()
