import contextlib
import http.server
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import unittest


RUNNER_PATH = Path(__file__).resolve().parents[1] / "runner.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("veryfd_local_subagents_runner", RUNNER_PATH)
runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(runner)


def event_stream(events, done=True):
    chunks = []
    for event in events:
        if isinstance(event, str):
            payload = event
        else:
            payload = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        chunks.append(("data: " + payload + "\r\n\r\n").encode("utf-8"))
    if done:
        chunks.append(b"data: [DONE]\r\n\r\n")
    return b"".join(chunks)


class MockSSEServer:
    def __init__(self, status=200, body=b"", headers=None, declared_length=None):
        self.status = status
        self.body = body if isinstance(body, bytes) else body.encode("utf-8")
        self.headers = dict(headers or {})
        self.declared_length = declared_length
        self.requests = []
        self._request_lock = threading.Lock()
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                request_body = self.rfile.read(length)
                with owner._request_lock:
                    owner.requests.append(
                        {
                            "path": self.path,
                            "headers": dict(self.headers.items()),
                            "body": request_body,
                        }
                    )
                self.send_response(owner.status)
                for name, value in owner.headers.items():
                    self.send_header(name, value)
                declared = owner.declared_length
                if declared is None:
                    declared = len(owner.body)
                self.send_header("Content-Length", str(declared))
                self.end_headers()
                if owner.body:
                    self.wfile.write(owner.body)
                    self.wfile.flush()

            def log_message(self, format_string, *args):
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        self.url = "http://127.0.0.1:{}/v1/chat/completions".format(
            self.server.server_address[1]
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)


def valid_event(content, reasoning=None):
    delta = {}
    if content is not None:
        delta["content"] = content
    if reasoning is not None:
        delta["reasoning_content"] = reasoning
    return {"choices": [{"delta": delta, "finish_reason": None}]}


class ParseSSEStreamTests(unittest.TestCase):
    def test_crlf_heartbeat_multiline_data_and_done(self):
        lines = [
            b": heartbeat\r\n",
            b"\r\n",
            b'data: {"choices":[{"delta":{"content":"hello",\r\n',
            b'data: "reasoning_content":"hidden"}}]}\r\n',
            b"\r\n",
            b'data: {"choices":[{"delta":{"content":" world",\r\n',
            b'data: "reasoning_content":"also hidden"}}]}\r\n',
            b"\r\n",
            b"data: [DONE]\r\n",
            b"\r\n",
        ]

        result = runner.parse_sse_stream(iter(lines), 4096)

        self.assertEqual(result, "hello world")

    def test_only_delta_content_is_consumed(self):
        payload = event_stream(
            [
                valid_event(None, "private reasoning"),
                valid_event("answer", "more private reasoning"),
            ]
        )

        result = runner.parse_sse_stream(iter(payload.splitlines(keepends=True)), 4096)

        self.assertEqual(result, "answer")
        self.assertNotIn("private reasoning", result)

    def test_tool_calls_are_rejected(self):
        payload = event_stream(
            [
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {"index": 0, "function": {"name": "run"}}
                                ]
                            }
                        }
                    ]
                }
            ]
        )

        with self.assertRaises(runner.RunnerError) as caught:
            runner.parse_sse_stream(iter(payload.splitlines(keepends=True)), 4096)

        self.assertEqual(caught.exception.code, "PROTOCOL_ERROR")

    def test_protocol_errors(self):
        cases = (
            (
                "missing done",
                b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n',
                "PROTOCOL_ERROR",
            ),
            (
                "eof after partial event",
                b'data: {"choices":[{"delta":{"content":"partial"}}]}',
                "PROTOCOL_ERROR",
            ),
            (
                "length finish reason",
                event_stream(
                    [
                        {
                            "choices": [
                                {
                                    "delta": {"content": "partial"},
                                    "finish_reason": "length",
                                }
                            ]
                        }
                    ]
                ),
                "PROTOCOL_ERROR",
            ),
            ("malformed json", b"data: {not-json}\n\n", "PROTOCOL_ERROR"),
        )

        for label, payload, expected_code in cases:
            with self.subTest(label=label):
                with self.assertRaises(runner.RunnerError) as caught:
                    runner.parse_sse_stream(
                        iter(payload.splitlines(keepends=True)), 4096
                    )
                self.assertEqual(caught.exception.code, expected_code)

    def test_response_byte_limit_is_enforced(self):
        payload = event_stream([valid_event("x" * 200)])

        with self.assertRaises(runner.RunnerError) as caught:
            runner.parse_sse_stream(iter(payload.splitlines(keepends=True)), 40)

        self.assertEqual(caught.exception.code, "RESPONSE_TOO_LARGE")


class CallChatCompletionTests(unittest.TestCase):
    def make_config(self, max_response_bytes=65536):
        return {
            "timeouts": {
                "connect_sec": 2,
                "read_sec": 2,
                "total_sec": 5,
                "lock_wait_sec": 1,
            },
            "limits": {
                "max_response_bytes": max_response_bytes,
            },
        }

    def call(self, endpoint, config, lock_file):
        return runner.call_chat_completion(
            endpoint,
            "test-model",
            [{"role": "user", "content": "hello"}],
            config,
            lock_file=lock_file,
        )

    def test_stream_response_uses_content_and_ignores_reasoning(self):
        body = event_stream(
            [
                valid_event(None, "reasoning only"),
                valid_event("visible", "secret reasoning"),
                valid_event(" answer"),
            ]
        )

        with MockSSEServer(body=body) as server, tempfile.TemporaryDirectory() as temp_dir:
            result = self.call(
                server.url,
                self.make_config(),
                Path(temp_dir) / "runner.lock",
            )

        self.assertEqual(result, "visible answer")
        self.assertEqual(len(server.requests), 1)

    def test_failed_stream_is_not_retried_and_request_has_no_tool_fields(self):
        body = event_stream([valid_event("partial")], done=False)

        with MockSSEServer(body=body) as server, tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(runner.RunnerError) as caught:
                self.call(
                    server.url,
                    self.make_config(),
                    Path(temp_dir) / "runner.lock",
                )

        self.assertEqual(caught.exception.code, "PROTOCOL_ERROR")
        self.assertEqual(len(server.requests), 1)
        request = json.loads(server.requests[0]["body"].decode("utf-8"))
        self.assertNotIn("tools", request)
        self.assertNotIn("tool_choice", request)

    def test_oversized_http_stream_is_rejected(self):
        body = event_stream([valid_event("x" * 1000)])

        with MockSSEServer(body=body) as server, tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(runner.RunnerError) as caught:
                self.call(
                    server.url,
                    self.make_config(max_response_bytes=64),
                    Path(temp_dir) / "runner.lock",
                )

        self.assertEqual(caught.exception.code, "RESPONSE_TOO_LARGE")
        self.assertEqual(len(server.requests), 1)

    def test_redirect_is_rejected_without_following_location(self):
        with MockSSEServer(
            status=302,
            body=b"redirect",
            headers={"Location": "/followed"},
        ) as server, tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(runner.RunnerError) as caught:
                self.call(
                    server.url,
                    self.make_config(),
                    Path(temp_dir) / "runner.lock",
                )

        self.assertEqual(caught.exception.code, "HTTP_REDIRECT")
        self.assertEqual(len(server.requests), 1)
        self.assertEqual(server.requests[0]["path"], "/v1/chat/completions")
        self.assertFalse(any(item["path"] == "/followed" for item in server.requests))


if __name__ == "__main__":
    unittest.main()
