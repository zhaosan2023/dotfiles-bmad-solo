import contextlib
import hashlib
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock
import importlib.util


RUNNER_PATH = Path(__file__).resolve().parents[1] / "runner.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("veryfd_local_subagents_models_runner", RUNNER_PATH)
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


class ModelTestServer:
    def __init__(
        self,
        models=None,
        status=200,
        response_body=None,
        fingerprint="test-registry-fingerprint",
        delay=0,
        chat_responses=None,
    ):
        self.models = list(
            models
            if models is not None
            else [
                "review-a",
                "review-b",
                "arbitrator",
                "coder",
                "m1",
                "m2",
                "m3",
                "cli-model",
            ]
        )
        self.status = status
        self.response_body = response_body
        self.fingerprint = fingerprint
        self.delay = delay
        self.chat_responses = list(chat_responses or [])
        self.model_requests = []
        self.chat_requests = []
        self._lock = threading.Lock()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                with owner._lock:
                    owner.model_requests.append(
                        {
                            "path": self.path,
                            "headers": dict(self.headers.items()),
                        }
                    )
                if owner.delay:
                    time.sleep(owner.delay)

                if self.path == "/redirect":
                    status = 200
                    body = b'{"data":[{"id":"must-not-be-read"}]}'
                    location = "/v1/models"
                else:
                    status = owner.status
                    if owner.response_body is None:
                        body = json.dumps(
                            {"data": [{"id": model_id} for model_id in owner.models]},
                            separators=(",", ":"),
                        ).encode("utf-8")
                    else:
                        body = owner.response_body
                    location = "/redirect"

                self.send_response(status)
                if status == 302:
                    self.send_header("Location", location)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Aurora-Registry-Fingerprint", owner.fingerprint)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                with owner._lock:
                    index = len(owner.chat_requests)
                    owner.chat_requests.append(
                        {
                            "path": self.path,
                            "body": body,
                            "headers": dict(self.headers.items()),
                        }
                    )
                if index < len(owner.chat_responses):
                    response_body = sse_body(owner.chat_responses[index])
                    status = 200
                else:
                    response_body = b"unexpected chat request"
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


def config_for(endpoint, read_seconds=1):
    return {
        "endpoint": endpoint,
        "models": {
            "review_a": "review-a",
            "review_b": "review-b",
            "arbitrator": "arbitrator",
            "coder": "coder",
        },
        "timeouts": {
            "connect_sec": 1,
            "read_sec": read_seconds,
            "total_sec": 3,
            "lock_wait_sec": 1,
        },
        "limits": {
            "max_input_bytes": 4096,
            "max_response_bytes": 1024 * 1024,
            "max_arbitration_bytes": 32768,
        },
    }


def make_review_args(root, input_path, artifact_dir, models):
    return SimpleNamespace(
        input=str(input_path),
        artifact_dir=str(artifact_dir),
        profile="generic",
        scenario=None,
        models=models,
        control_plane_url=None,
        lock_file=str(root / "runner.lock"),
    )


def initialize_repo(root):
    repo = root / "repo"
    repo.mkdir()
    subprocess.run(
        ["git", "init", "-q"],
        cwd=str(repo),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
    )
    subprocess.run(
        ["git", "config", "user.name", "Model Test"],
        cwd=str(repo),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
    )
    subprocess.run(
        ["git", "config", "user.email", "model-test@example.invalid"],
        cwd=str(repo),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
    )
    (repo / "value.txt").write_text("old\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "value.txt"],
        cwd=str(repo),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
    )
    subprocess.run(
        ["git", "commit", "-q", "-m", "initial"],
        cwd=str(repo),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
    )
    return repo


def patch_args(root, repo, artifact_dir, input_path, model=None):
    return SimpleNamespace(
        artifact_dir=str(artifact_dir),
        input=str(input_path),
        test_argv=json.dumps(
            [
                sys.executable,
                "-c",
                "from pathlib import Path; assert Path('value.txt').read_text() == 'new\\n'",
            ]
        ),
        repo=str(repo),
        base_ref="HEAD",
        auto_repair=False,
        control_plane_url=None,
        lock_file=str(root / "runner.lock"),
        model=model,
    )


class FetchModelsTests(unittest.TestCase):
    def test_fetch_models_returns_ids_and_registry_fingerprint(self):
        with ModelTestServer() as server:
            models, fingerprint = runner.fetch_models(
                server.endpoint,
                config_for(server.endpoint),
            )

        self.assertEqual(models[0:4], ["review-a", "review-b", "arbitrator", "coder"])
        self.assertEqual(fingerprint, "test-registry-fingerprint")

    def test_models_command_prints_one_model_id_per_line(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with ModelTestServer(models=["alpha", "beta"]) as server:
                config_path = root / "config.json"
                config_path.write_text(
                    json.dumps(config_for(server.endpoint)),
                    encoding="utf-8",
                )
                os.chmod(config_path, 0o600)
                stdout = io_string = __import__("io").StringIO()
                with contextlib.redirect_stdout(stdout):
                    result = runner.main(["models", "--config", str(config_path)])

        self.assertEqual(result, 0)
        self.assertEqual(io_string.getvalue(), "alpha\nbeta\n")

    def test_models_command_json_includes_endpoint_fingerprint_and_ids(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with ModelTestServer(models=["alpha", "beta"]) as server:
                config_path = root / "config.json"
                config_path.write_text(
                    json.dumps(config_for(server.endpoint)),
                    encoding="utf-8",
                )
                os.chmod(config_path, 0o600)
                output = __import__("io").StringIO()
                with contextlib.redirect_stdout(output):
                    result = runner.main(
                        ["models", "--json", "--config", str(config_path)]
                    )

        self.assertEqual(result, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["status"], "OK")
        self.assertEqual(
            payload["endpoint"],
            runner.models_endpoint_from_chat_endpoint(server.endpoint),
        )
        self.assertEqual(payload["fingerprint"], "test-registry-fingerprint")
        self.assertEqual(payload["models"], ["alpha", "beta"])

    def test_non_2xx_models_status_fails_closed(self):
        with ModelTestServer(status=503) as server:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.fetch_models(server.endpoint, config_for(server.endpoint))

        self.assertEqual(caught.exception.code, "HTTP_ERROR")

    def test_302_is_rejected_without_following_redirect(self):
        with ModelTestServer(status=302) as server:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.fetch_models(server.endpoint, config_for(server.endpoint))

        self.assertEqual(caught.exception.code, "HTTP_REDIRECT")
        self.assertEqual(len(server.model_requests), 1)

    def test_models_request_timeout_fails_closed(self):
        with ModelTestServer(delay=0.2) as server:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.fetch_models(
                    server.endpoint,
                    config_for(server.endpoint, read_seconds=0.05),
                )

        self.assertEqual(caught.exception.code, "MODEL_FETCH_TIMEOUT")

    def test_invalid_json_fails_closed(self):
        with ModelTestServer(response_body=b"{not-json") as server:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.fetch_models(server.endpoint, config_for(server.endpoint))

        self.assertEqual(caught.exception.code, "MODEL_LIST_ERROR")

    def test_missing_data_field_fails_closed(self):
        with ModelTestServer(response_body=b'{"models":[]}') as server:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.fetch_models(server.endpoint, config_for(server.endpoint))

        self.assertEqual(caught.exception.code, "MODEL_LIST_ERROR")

    def test_models_endpoint_preserves_scheme_host_port_and_prefix(self):
        endpoint = "https://example.invalid:9443/proxy/v1/chat/completions"
        self.assertEqual(
            runner.models_endpoint_from_chat_endpoint(endpoint),
            "https://example.invalid:9443/proxy/v1/models",
        )

    def test_models_fetch_rejects_same_control_plane_endpoint_before_request(self):
        with ModelTestServer() as server:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.fetch_models(
                    server.endpoint,
                    config_for(server.endpoint),
                    control_plane_url=server.endpoint,
                )

        self.assertEqual(caught.exception.code, "SELF_LOCK_RISK")
        self.assertEqual(server.model_requests, [])


class ReviewModelSelectionTests(unittest.TestCase):
    def test_three_exact_review_ids_are_used_for_chat_and_recorded(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "input.txt"
            input_path.write_text("review material", encoding="utf-8")
            artifact_dir = root / "artifacts"
            args = make_review_args(root, input_path, artifact_dir, "m1,m2,m3")

            with ModelTestServer(
                chat_responses=["first review", "second review", "final review"]
            ) as server:
                summary = runner.run_review(args, config_for(server.endpoint))
                requests = [
                    json.loads(item["body"].decode("utf-8"))
                    for item in server.chat_requests
                ]
                metadata = json.loads(
                    (artifact_dir / "meta.json").read_text(encoding="utf-8")
                )

        self.assertEqual(summary["status"], "SUCCESS")
        self.assertEqual([item["model"] for item in requests], ["m1", "m2", "m3"])
        self.assertEqual(
            metadata["models"],
            {"review_a": "m1", "review_b": "m2", "arbitrator": "m3"},
        )
        self.assertEqual(metadata["registry_fingerprint"], "test-registry-fingerprint")

    def test_invalid_or_unavailable_review_ids_fail_before_any_chat_post(self):
        rejected_models = [
            "alpha,beta,gamma",
            "m1,m2,typo",
            "m1,m2,expired-id",
            "m1,,m3",
            "m1,m1,m3",
            "m1,m2",
            "m1,m2,m3,m4",
            " m1,m2,m3",
        ]

        for model_argument in rejected_models:
            with self.subTest(models=model_argument):
                with tempfile.TemporaryDirectory() as temp_dir:
                    root = Path(temp_dir)
                    input_path = root / "input.txt"
                    input_path.write_text("review material", encoding="utf-8")
                    args = make_review_args(
                        root,
                        input_path,
                        root / "artifacts",
                        model_argument,
                    )

                    with ModelTestServer() as server:
                        with self.assertRaises(runner.RunnerError):
                            runner.run_review(args, config_for(server.endpoint))

                    self.assertEqual(server.chat_requests, [])


@unittest.skipUnless(shutil.which("git"), "git is required")
class PatchModelSelectionTests(unittest.TestCase):
    def test_cli_model_overrides_configured_coder_pin(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo = initialize_repo(root)
            input_path = root / "request.txt"
            input_path.write_text("Change old to new", encoding="utf-8")
            artifact_dir = root / "artifacts"
            args = patch_args(root, repo, artifact_dir, input_path, model="cli-model")
            generated_patch = (
                "--- a/value.txt\n"
                "+++ b/value.txt\n"
                "@@ -1 +1 @@\n"
                "-old\n"
                "+new\n"
            )

            with ModelTestServer(
                models=["cli-model"],
                chat_responses=[generated_patch],
            ) as server:
                config = config_for(server.endpoint)
                config["models"]["coder"] = "expired-config-pin"
                summary = runner.run_patch(args, config)
                request = json.loads(
                    server.chat_requests[0]["body"].decode("utf-8")
                )
                state = json.loads(
                    (artifact_dir / "state.json").read_text(encoding="utf-8")
                )
                saved_patch = (artifact_dir / "patch_gen1.diff").read_text(encoding="utf-8")

        self.assertEqual(summary["status"], "SUCCESS")
        self.assertEqual(request["model"], "cli-model")
        self.assertEqual(state["model"], "cli-model")
        self.assertEqual(state["registry_fingerprint"], "test-registry-fingerprint")
        self.assertEqual(
            hashlib.sha256(saved_patch.encode("utf-8")).hexdigest(),
            summary["sha256"],
        )

    def test_expired_configured_coder_pin_fails_before_any_chat_post(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config = config_for("http://127.0.0.1:1/v1/chat/completions")
            config["models"]["coder"] = "expired-config-pin"

            with ModelTestServer(models=["review-a", "review-b"]) as server:
                config["endpoint"] = server.endpoint
                args = SimpleNamespace(
                    artifact_dir=str(root / "artifacts"),
                    input=str(root / "request.txt"),
                    test_argv="[]",
                    repo=str(root),
                    base_ref="HEAD",
                    auto_repair=False,
                    control_plane_url=None,
                    lock_file=str(root / "runner.lock"),
                    model=None,
                )
                with self.assertRaises(runner.RunnerError) as caught:
                    runner.run_patch(args, config)

        self.assertEqual(caught.exception.code, "MODEL_NOT_FOUND")
        self.assertEqual(server.chat_requests, [])


if __name__ == "__main__":
    unittest.main()
