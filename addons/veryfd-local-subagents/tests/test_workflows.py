import contextlib
import hashlib
import http.server
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock


RUNNER_PATH = Path(__file__).resolve().parents[1] / "runner.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("veryfd_local_subagents_runner", RUNNER_PATH)
runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(runner)


def sse_body(content):
    event = {
        "choices": [
            {
                "delta": {"content": content},
                "finish_reason": None,
            }
        ]
    }
    return (
        "data: "
        + json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        + "\r\n\r\n"
        + "data: [DONE]\r\n\r\n"
    ).encode("utf-8")


class MockCompletionServer:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.models = ["review-a", "review-b", "arbitrator", "coder"]
        self.registry_fingerprint = "workflow-test-fingerprint"
        self._lock = threading.Lock()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                if self.path != "/v1/models":
                    response_body = b'{"error":"not found"}'
                    self.send_response(404)
                else:
                    response_body = json.dumps(
                        {
                            "data": [{"id": model_id} for model_id in owner.models],
                        },
                        separators=(",", ":"),
                    ).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Aurora-Registry-Fingerprint", owner.registry_fingerprint)
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)
                self.wfile.flush()

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                with owner._lock:
                    index = len(owner.requests)
                    owner.requests.append(
                        {
                            "path": self.path,
                            "body": body,
                            "headers": dict(self.headers.items()),
                        }
                    )
                if index < len(owner.responses):
                    response_body = sse_body(owner.responses[index])
                    status = 200
                else:
                    response_body = b"unexpected request"
                    status = 500
                self.send_response(status)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(response_body)))
                self.end_headers()
                self.wfile.write(response_body)
                self.wfile.flush()

            def log_message(self, format_string, *args):
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        self.endpoint = "http://127.0.0.1:{}/v1/chat/completions".format(
            self.server.server_address[1]
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)


def workflow_config(endpoint, max_input_bytes=4096, max_arbitration_bytes=32768):
    return {
        "endpoint": endpoint,
        "models": {
            "review_a": "review-a",
            "review_b": "review-b",
            "arbitrator": "arbitrator",
            "coder": "coder",
        },
        "timeouts": {
            "connect_sec": 2,
            "read_sec": 2,
            "total_sec": 5,
            "lock_wait_sec": 1,
        },
        "limits": {
            "max_input_bytes": max_input_bytes,
            "max_response_bytes": 1024 * 1024,
            "max_arbitration_bytes": max_arbitration_bytes,
        },
    }


def git(*args, cwd):
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        shell=False,
    )


def initialize_repo(root):
    repo = root / "repo"
    repo.mkdir()
    git("init", "-q", cwd=repo)
    git("config", "user.name", "Workflow Test", cwd=repo)
    git("config", "user.email", "workflow-test@example.invalid", cwd=repo)
    (repo / "value.txt").write_text("old\n", encoding="utf-8")
    git("add", "value.txt", cwd=repo)
    git("commit", "-q", "-m", "initial", cwd=repo)
    return repo


def patch_text(replacement):
    return (
        "--- a/value.txt\n"
        "+++ b/value.txt\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+" + replacement + "\n"
    )


def patch_args(root, repo, artifact_dir, input_path, auto_repair=False):
    return type(
        "Args",
        (),
        {
            "artifact_dir": str(artifact_dir),
            "input": str(input_path),
            "test_argv": json.dumps(
                [
                    sys.executable,
                    "-c",
                    "from pathlib import Path; assert Path('value.txt').read_text() == 'new\\n'",
                ]
            ),
            "repo": str(repo),
            "base_ref": "HEAD",
            "auto_repair": auto_repair,
            "control_plane_url": None,
            "lock_file": str(root / "runner.lock"),
        },
    )()


def review_args(root, input_path, artifact_dir):
    return type(
        "Args",
        (),
        {
            "artifact_dir": str(artifact_dir),
            "input": str(input_path),
            "profile": "generic",
            "scenario": None,
            "control_plane_url": None,
            "lock_file": str(root / "runner.lock"),
        },
    )()


class ReviewWorkflowTests(unittest.TestCase):
    def test_candidate_c_uses_three_independent_review_calls(self):
        original = "original source material"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "input.txt"
            input_path.write_text(original, encoding="utf-8")
            artifact_dir = root / "artifacts"
            args = review_args(root, input_path, artifact_dir)

            with MockCompletionServer(
                ["Review A finding", "Review B finding", "Arbitrated conclusion"]
            ) as server:
                summary = runner.run_review(
                    args,
                    workflow_config(server.endpoint),
                )

            self.assertEqual(summary["status"], "SUCCESS")
            self.assertEqual(summary["completed_reviews"], 3)
            self.assertEqual(len(server.requests), 3)
            requests = [json.loads(item["body"].decode("utf-8")) for item in server.requests]
            first_user = requests[0]["messages"][1]["content"]
            second_user = requests[1]["messages"][1]["content"]
            arbitration_user = requests[2]["messages"][1]["content"]

            self.assertEqual(first_user, original)
            self.assertEqual(second_user, original)
            self.assertNotIn("Review A finding", first_user)
            self.assertNotIn("Review B finding", first_user)
            self.assertNotIn("Review A finding", second_user)
            self.assertNotIn("Review B finding", second_user)
            self.assertIn(original, arbitration_user)
            self.assertIn("Review A finding", arbitration_user)
            self.assertIn("Review B finding", arbitration_user)
            self.assertIn("Reviewer X report", arbitration_user)
            self.assertIn("Reviewer Y report", arbitration_user)
            self.assertNotIn("review_a", arbitration_user)
            self.assertNotIn("review_b", arbitration_user)

    def test_max_input_budget_returns_without_sending_a_request(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "input.txt"
            input_path.write_text("input exceeds limit", encoding="utf-8")
            args = review_args(root, input_path, root / "artifacts")

            with MockCompletionServer(["unused"]) as server:
                with self.assertRaises(runner.RunnerError) as caught:
                    runner.run_review(
                        args,
                        workflow_config(
                            server.endpoint,
                            max_input_bytes=4,
                            max_arbitration_bytes=32768,
                        ),
                    )

            self.assertEqual(caught.exception.code, "BUDGET_EXCEEDED")
            self.assertEqual(server.requests, [])

    def test_max_arbitration_budget_returns_after_two_reviews_without_third_request(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "input.txt"
            input_path.write_text("small input", encoding="utf-8")
            args = review_args(root, input_path, root / "artifacts")

            with MockCompletionServer(["first", "second", "unused"]) as server:
                with self.assertRaises(runner.RunnerError) as caught:
                    runner.run_review(
                        args,
                        workflow_config(
                            server.endpoint,
                            max_input_bytes=4096,
                            max_arbitration_bytes=20,
                        ),
                    )

            self.assertEqual(caught.exception.code, "BUDGET_EXCEEDED")
            self.assertEqual(len(server.requests), 2)


class PatchWorkflowTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_patch_is_saved_hashed_applied_and_tested_in_isolated_worktree(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo = initialize_repo(root)
            input_path = root / "request.txt"
            input_path.write_text("Change old to new", encoding="utf-8")
            artifact_dir = root / "artifacts"
            generated_patch = patch_text("new")
            original_subprocess_run = subprocess.run
            observed_calls = []

            def recording_run(*args, **kwargs):
                command = args[0] if args else kwargs.get("args")
                observed_calls.append((command, kwargs.get("shell")))
                return original_subprocess_run(*args, **kwargs)

            with MockCompletionServer([generated_patch]) as server:
                config = workflow_config(server.endpoint)
                args = patch_args(root, repo, artifact_dir, input_path)
                status_before = git("status", "--porcelain", cwd=repo).stdout
                original_file = (repo / "value.txt").read_text(encoding="utf-8")

                with mock.patch.object(runner.subprocess, "run", side_effect=recording_run):
                    summary = runner.run_patch(args, config)

                patch_path = artifact_dir / "patch_gen1.diff"
                saved_patch = patch_path.read_text(encoding="utf-8")
                digest = hashlib.sha256(saved_patch.encode("utf-8")).hexdigest()
                status_after = git("status", "--porcelain", cwd=repo).stdout

            self.assertEqual(summary["status"], "SUCCESS")
            self.assertFalse(summary["main_worktree_modified"])
            self.assertEqual(saved_patch, generated_patch)
            self.assertEqual(summary["sha256"], digest)
            self.assertEqual(summary["sha256"], hashlib.sha256(generated_patch.encode("utf-8")).hexdigest())
            self.assertEqual(len(server.requests), 1)
            self.assertEqual(status_before, status_after)
            self.assertEqual((repo / "value.txt").read_text(encoding="utf-8"), original_file)
            test_invocations = [
                (command, shell)
                for command, shell in observed_calls
                if isinstance(command, list)
                and command
                and command[0] == sys.executable
                and "-c" in command
            ]
            self.assertEqual(len(test_invocations), 1)
            self.assertIs(test_invocations[0][1], False)

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_markdown_fenced_diff_is_rejected(self):
        fenced = "```diff\n" + patch_text("new") + "```\n"

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo = initialize_repo(root)
            input_path = root / "request.txt"
            input_path.write_text("Change old to new", encoding="utf-8")
            artifact_dir = root / "artifacts"
            args = patch_args(root, repo, artifact_dir, input_path)

            with MockCompletionServer([fenced]) as server:
                summary = runner.run_patch(args, workflow_config(server.endpoint))

            self.assertEqual(summary["status"], "NEEDS_REPAIR")
            self.assertEqual(len(server.requests), 1)
            self.assertFalse((artifact_dir / "patch_gen1.diff").exists())
            self.assertEqual(
                (artifact_dir / "patch_gen1.response.txt").read_text(encoding="utf-8"),
                fenced,
            )
            state = json.loads((artifact_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["generations"], 1)

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_missing_context_uses_one_generation_then_repair_succeeds_and_budget_trips(self):
        missing_context = "MISSING_CONTEXT: src/module.py\nSymbol: Widget"
        generated_patch = patch_text("new")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo = initialize_repo(root)
            input_path = root / "request.txt"
            input_path.write_text("Change old to new", encoding="utf-8")
            artifact_dir = root / "artifacts"
            args = patch_args(root, repo, artifact_dir, input_path)

            with MockCompletionServer([missing_context, generated_patch]) as server:
                config = workflow_config(server.endpoint)
                first_summary = runner.run_patch(args, config)
                state_after_first = json.loads(
                    (artifact_dir / "state.json").read_text(encoding="utf-8")
                )
                self.assertEqual(first_summary["status"], "MISSING_CONTEXT")
                self.assertEqual(state_after_first["generations"], 1)

                repair_summary = runner.run_repair(args, config)
                requests = [
                    json.loads(item["body"].decode("utf-8"))
                    for item in server.requests
                ]
                repaired_user_message = requests[1]["messages"][1]["content"]

                with self.assertRaises(runner.RunnerError) as caught:
                    runner.run_repair(args, config)

            self.assertEqual(repair_summary["status"], "SUCCESS")
            self.assertEqual(len(server.requests), 2)
            self.assertIn("Previous context request", repaired_user_message)
            self.assertIn(missing_context, repaired_user_message)
            self.assertEqual(caught.exception.code, "CIRCUIT_BREAKER")
            self.assertEqual(len(server.requests), 2)
            final_state = json.loads((artifact_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(final_state["generations"], runner.MAX_GENERATIONS)

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_failed_initial_test_and_failed_repair_trip_two_generation_breaker(self):
        first_patch = patch_text("wrong-one")
        repair_patch = patch_text("wrong-two")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo = initialize_repo(root)
            input_path = root / "request.txt"
            input_path.write_text("Change old to new", encoding="utf-8")
            artifact_dir = root / "artifacts"
            args = patch_args(root, repo, artifact_dir, input_path, auto_repair=True)

            with MockCompletionServer([first_patch, repair_patch]) as server:
                config = workflow_config(server.endpoint)
                summary = runner.run_patch(args, config)
                requests = [
                    json.loads(item["body"].decode("utf-8"))
                    for item in server.requests
                ]
                repair_prompt = requests[1]["messages"][1]["content"]

                with self.assertRaises(runner.RunnerError) as caught:
                    runner.run_repair(args, config)

            self.assertEqual(summary["status"], "FAILED")
            self.assertEqual(len(server.requests), 2)
            self.assertIn("Previous generated diff", repair_prompt)
            self.assertIn("Failure receipt from isolated worktree", repair_prompt)
            self.assertEqual(caught.exception.code, "CIRCUIT_BREAKER")
            state = json.loads((artifact_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["generations"], 2)
            self.assertEqual(state["status"], "FAILED")
            self.assertEqual(len(server.requests), 2)


if __name__ == "__main__":
    unittest.main()
