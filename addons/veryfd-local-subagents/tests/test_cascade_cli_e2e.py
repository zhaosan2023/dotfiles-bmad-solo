"""End-to-end tests for the real cascade CLI entry point."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ADDON_DIR = Path(__file__).resolve().parents[1]
if str(ADDON_DIR) not in sys.path:
    sys.path.insert(0, str(ADDON_DIR))

import runner  # noqa: E402


MODELS = ["gpt-6.2-astra", "claude-sonnet-5.5", "claude-opus-5.5"]


class CascadeCliE2ETests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cascade-cli-e2e-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self._git("init", "-q")
        self._git("config", "user.email", "cascade-test@example.invalid")
        self._git("config", "user.name", "Cascade Test")
        (self.repo / "calc.py").write_text(
            "def add(a, b):\n    return a - b\n", encoding="utf-8")
        (self.repo / "test_calc.py").write_text(
            "import unittest\n"
            "from calc import add\n\n"
            "class CalcTests(unittest.TestCase):\n"
            "    def test_add(self):\n"
            "        self.assertEqual(add(2, 3), 5)\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n", encoding="utf-8")
        self._git("add", "calc.py", "test_calc.py")
        self._git("commit", "-q", "-m", "initial")

        self.config = self.root / "config.json"
        config_data = {
            "endpoint": "https://api.example.test/v1",
            "models": {
                "patch": MODELS[0],
                "repair": MODELS[1],
                "review_a": MODELS[0],
                "review_b": MODELS[1],
                "review_arbitration": MODELS[2],
                "arbitrator": MODELS[2],
                "coder": MODELS[0],
            },
            "timeouts": {
                "connect_sec": 5,
                "read_sec": 30,
                "total_sec": 60,
                "lock_wait_sec": 5,
            },
            "limits": {
                "max_input_chars": 100000,
                "max_input_bytes": 100000,
                "max_output_tokens": 4096,
                "max_response_bytes": 1048576,
                "max_arbitration_bytes": 1048576,
            },
        }
        self.config.write_text(json.dumps(config_data), encoding="utf-8")
        os.chmod(self.config, 0o600)
        self.request = self.root / "request.txt"
        self.request.write_text("Correct add so the unit test passes.\n", encoding="utf-8")
        self.artifacts = self.root / "artifacts"

    def _git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.repo), *args], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def _cli_args(self):
        return [
            "cascade", "--config", str(self.config), "--input", str(self.request),
            "--artifact-dir", str(self.artifacts), "--repo", str(self.repo),
            "--target-files", "calc.py", "--test-argv",
            '["python3", "-m", "unittest", "test_calc.py"]',
            "--test-framework", "unittest",
        ]

    @staticmethod
    def _valid_edit(replacement):
        return json.dumps({
            "summary": "Correct calculator addition",
            "operations": [{
                "op": "replace", "path": "calc.py",
                "search": "return a - b", "replace": replacement,
            }],
        })

    def test_cascade_cli_m1_fails_m2_succeeds_with_scanner(self):
        responses = [self._valid_edit("return a - b"),
                     self._valid_edit("return a + b")]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(runner, "fetch_models",
                               return_value=(MODELS, "fp1")) as fetch, \
                mock.patch.object(runner, "call_chat_completion",
                                  side_effect=responses) as complete, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exit_code = runner.main(
                self._cli_args() + ["--max-rounds-per-role", "1"])

        diagnostic = f"stdout={out.getvalue()} stderr={err.getvalue()}"
        self.assertEqual(exit_code, 0, diagnostic)
        summary_path = self.artifacts / "summary.json"
        self.assertTrue(summary_path.is_file(), diagnostic)
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        self.assertEqual(summary.get("status"), "SUCCESS", diagnostic)
        self.assertEqual(summary.get("winner_role"), "M2", diagnostic)
        self.assertTrue((self.artifacts / "cascade_verified.diff").is_file(), diagnostic)
        self.assertTrue((self.artifacts / "context_audit.json").is_file(), diagnostic)
        self.assertEqual(complete.call_count, 2, diagnostic)
        fetch.assert_called_once()
        status = self._git("status", "--porcelain").stdout
        self.assertEqual(status, "", diagnostic)

    def test_cascade_cli_rejects_malformed_json_and_all_roles_fail(self):
        responses = [
            '{"summary":"bad","operations":[{"op":"replace",'
            '"path":"calc.py","search":"return a - b",'
            '"replace":"return a + b"}]} trailing text',
            json.dumps({"summary": "empty", "operations": []}),
        ]
        for response in responses:
            with self.subTest(response=response):
                self.artifacts = self.root / ("artifacts-" + str(responses.index(response)))
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(runner, "fetch_models",
                                       return_value=(MODELS, "fp1")), \
                        mock.patch.object(runner, "call_chat_completion",
                                          return_value=response), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    exit_code = runner.main(self._cli_args())

                diagnostic = f"stdout={out.getvalue()} stderr={err.getvalue()}"
                self.assertEqual(exit_code, 1, diagnostic)
                summary_path = self.artifacts / "summary.json"
                self.assertTrue(summary_path.is_file(), diagnostic)
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
                self.assertEqual(summary.get("status"), "FAILED", diagnostic)


if __name__ == "__main__":
    unittest.main()
