import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runner


class InspectCommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input_path = self.root / "request.txt"
        self.input_path.write_text("Review this change for risks.\n", encoding="utf-8")
        self.model = "gpt-6.2-astra"
        self.config = {
            "endpoint": "https://example.invalid/v1/chat/completions",
            "max_input_bytes": 4096,
            "coder_model": self.model,
            "review_models": [self.model, "reviewer-b", "reviewer-c"],
        }

    def invoke(self, command, options):
        stdout = io.StringIO()
        stderr = io.StringIO()
        argv = [command, *options, "--config", "unused.json"]
        with patch.object(runner, "load_config", return_value=self.config):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = runner.main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_inspect_succeeds_and_writes_read_only_artifacts(self):
        artifact_dir = self.root / "artifacts"
        with patch.object(runner, "_select_coder_model", return_value=self.model) as select:
            with patch.object(
                runner, "fetch_models", return_value=([self.model], "fingerprint")
            ):
                with patch.object(
                    runner, "call_chat_completion", return_value="Read-only findings."
                ) as call:
                    status, stdout, _ = self.invoke(
                        "inspect",
                        ["--input", str(self.input_path), "--artifact-dir", str(artifact_dir),
                         "--model", self.model],
                    )
        self.assertEqual(status, 0, stdout)
        select.assert_called_once_with(self.config, self.model)
        call.assert_called_once()
        self.assertEqual((artifact_dir / "inspect.txt").read_text(encoding="utf-8"),
                         "Read-only findings.")
        summary = json.loads((artifact_dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["status"], "SUCCESS")
        self.assertTrue(summary["read_only"])
        self.assertFalse(summary["main_worktree_modified"])
        self.assertFalse(summary["tests_executed"])
        self.assertEqual(summary["inspect_artifact"], "inspect.txt")
        self.assertTrue((artifact_dir / "meta.json").is_file())
        self.assertEqual((artifact_dir / "input.txt").read_text(encoding="utf-8"),
                         self.input_path.read_text(encoding="utf-8"))

    def test_inspect_rejects_unavailable_model(self):
        with patch.object(runner, "_select_coder_model", return_value=self.model):
            with patch.object(runner, "fetch_models", return_value=(["other-model"], None)):
                with patch.object(runner, "call_chat_completion") as call:
                    status, stdout, _ = self.invoke(
                        "inspect",
                        ["--input", str(self.input_path), "--artifact-dir",
                         str(self.root / "artifacts"), "--model", self.model],
                    )
        self.assertEqual(status, 2, stdout)
        call.assert_not_called()

    def test_review_still_rejects_a_single_model(self):
        available = [self.model, "reviewer-b", "reviewer-c"]
        with patch.object(runner, "fetch_models", return_value=(available, "fingerprint")):
            with patch.object(runner, "call_chat_completion") as call:
                status, stdout, _ = self.invoke(
                    "review",
                    ["--input", str(self.input_path), "--artifact-dir",
                     str(self.root / "review-artifacts"), "--models", self.model],
                )
        self.assertEqual(status, 2, stdout)
        call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
