import ast
import contextlib
import importlib.util
import io
import json
import multiprocessing
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import unittest
from unittest import mock


ADDON_DIR = Path(__file__).resolve().parents[1]
RUNNER_PATH = ADDON_DIR / "runner.py"
BRIDGE_PATH = ADDON_DIR / "hosts" / "cline" / "bridge.py"


def load_module(module_name, path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load_module("veryfd_local_subagents_runner", RUNNER_PATH)
bridge = load_module("veryfd_local_subagents_cline_bridge", BRIDGE_PATH)


def valid_config(endpoint="http://127.0.0.1:8000/v1"):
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
            "read_sec": 1,
            "total_sec": 2,
            "lock_wait_sec": 0.2,
        },
        "limits": {
            "max_input_bytes": 4096,
            "max_response_bytes": 8192,
            "max_arbitration_bytes": 8192,
        },
    }


def write_config(path, value, mode=0o600):
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(mode)


def _cross_process_lock_holder(lock_path, ready, release, result_queue):
    try:
        with runner.exclusive_lock(lock_path, 3):
            ready.set()
            release.wait(5)
            result_queue.put("acquired")
    except BaseException as exc:
        ready.set()
        result_queue.put(type(exc).__name__ + ":" + str(exc))


class ConfigValidationTests(unittest.TestCase):
    def test_load_config_rejects_permissions_other_than_0600(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            write_config(config_path, valid_config(), 0o640)

            with self.assertRaises(runner.RunnerError) as caught:
                runner.load_config(config_path)

        self.assertEqual(caught.exception.code, "CONFIG_ERROR")

    def test_load_config_rejects_api_key_field(self):
        config = valid_config()
        config["credentials"] = {"api_key": "must-not-be-stored"}

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            write_config(config_path, config)

            with self.assertRaises(runner.RunnerError) as caught:
                runner.load_config(config_path)

        self.assertEqual(caught.exception.code, "CONFIG_ERROR")

    def test_load_config_rejects_userinfo_and_query_urls(self):
        invalid_endpoints = (
            "http://user:password@example.test/v1",
            "http://example.test/v1?token=secret",
        )

        for endpoint in invalid_endpoints:
            with self.subTest(endpoint=endpoint):
                with tempfile.TemporaryDirectory() as temp_dir:
                    config_path = Path(temp_dir) / "config.json"
                    write_config(config_path, valid_config(endpoint))

                    with self.assertRaises(runner.RunnerError) as caught:
                        runner.load_config(config_path)

                self.assertEqual(caught.exception.code, "CONFIG_ERROR")


class EndpointNormalizationTests(unittest.TestCase):
    def test_normalize_endpoint_canonicalizes_scheme_host_port_and_api_suffix(self):
        self.assertEqual(
            runner.normalize_endpoint("HTTPS://Example.COM:443/v1/chat/completions/"),
            ("https", "example.com", 443, "/v1"),
        )
        self.assertEqual(
            runner.normalize_endpoint("http://Example.COM"),
            ("http", "example.com", 80, "/"),
        )

    def test_same_endpoint_accepts_equivalent_urls(self):
        self.assertTrue(
            runner._same_endpoint(
                "https://EXAMPLE.com:443/v1/",
                "https://example.com/v1/chat/completions",
            )
        )
        self.assertFalse(
            runner._same_endpoint(
                "http://example.com/v1",
                "http://example.com/v2",
            )
        )

    def test_normalize_endpoint_rejects_userinfo_and_query(self):
        for endpoint in (
            "https://user@example.com/v1",
            "https://example.com/v1?key=value",
        ):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    runner.normalize_endpoint(endpoint)


class BridgeProviderTests(unittest.TestCase):
    def write_providers(self, path, urls):
        providers = {
            "providers": {
                "provider{}".format(index): {"settings": {"baseUrl": url}}
                for index, url in enumerate(urls)
            }
        }
        path.write_text(json.dumps(providers), encoding="utf-8")

    def test_same_data_and_control_endpoint_fail_closed_before_request(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = Path(temp_dir) / "runner.lock"
            with self.assertRaises(runner.RunnerError) as caught:
                runner.call_chat_completion(
                    "http://localhost:8123/v1/chat/completions",
                    "model",
                    [{"role": "user", "content": "hello"}],
                    valid_config(),
                    control_plane_url="http://LOCALHOST:8123/v1/",
                    lock_file=lock_path,
                )

        self.assertEqual(caught.exception.code, "SELF_LOCK_RISK")
        self.assertFalse(lock_path.exists())

    def test_missing_invalid_and_ambiguous_provider_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            missing_path = root / "missing.json"
            invalid_path = root / "invalid.json"
            ambiguous_path = root / "ambiguous.json"

            invalid_path.write_text("{invalid", encoding="utf-8")
            self.write_providers(
                ambiguous_path,
                ["http://127.0.0.1:9001/v1", "http://127.0.0.1:9002/v1"],
            )

            for path in (missing_path, invalid_path, ambiguous_path):
                with self.subTest(path=path.name):
                    with self.assertRaises(ValueError):
                        bridge.read_control_plane(path)

    def test_bridge_rereads_provider_file_after_update(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            providers_path = Path(temp_dir) / "providers.json"
            first_url = "http://127.0.0.1:9101/v1"
            second_url = "https://example.test:9443/compatible"

            self.write_providers(providers_path, [first_url])
            self.assertEqual(bridge.read_control_plane(providers_path), first_url)

            self.write_providers(providers_path, [second_url])
            self.assertEqual(bridge.read_control_plane(providers_path), second_url)

    def test_bridge_main_forwards_updated_provider_url_and_fails_closed_on_errors(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            providers_path = Path(temp_dir) / "providers.json"
            first_url = "http://127.0.0.1:9201/v1"
            second_url = "http://127.0.0.1:9202/v1"
            self.write_providers(providers_path, [first_url])
            commands = []

            def fake_run(command, **kwargs):
                commands.append((command, kwargs))
                return type("Completed", (), {"returncode": 0})()

            with mock.patch.object(bridge.subprocess, "run", side_effect=fake_run):
                first_result = bridge.main(
                    [
                        "--providers-file",
                        str(providers_path),
                        "doctor",
                        "--config",
                        "unused-config.json",
                    ]
                )
                self.write_providers(providers_path, [second_url])
                second_result = bridge.main(
                    [
                        "--providers-file",
                        str(providers_path),
                        "doctor",
                        "--config",
                        "unused-config.json",
                    ]
                )

            self.assertEqual(first_result, 0)
            self.assertEqual(second_result, 0)
            self.assertEqual(len(commands), 2)
            self.assertIn(first_url, commands[0][0])
            self.assertIn(second_url, commands[1][0])
            self.assertTrue(all(kwargs.get("shell") is False for _, kwargs in commands))

            ambiguous_path = Path(temp_dir) / "ambiguous.json"
            self.write_providers(
                ambiguous_path,
                ["http://127.0.0.1:9301/v1", "http://127.0.0.1:9302/v1"],
            )
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                result = bridge.main(
                    [
                        "--providers-file",
                        str(ambiguous_path),
                        "doctor",
                        "--config",
                        "unused-config.json",
                    ]
                )

        self.assertEqual(result, 2)
        self.assertIn("multiple different baseUrl", stderr.getvalue())
        self.assertEqual(len(commands), 2)


class ExclusiveLockTests(unittest.TestCase):
    @unittest.skipUnless("fork" in multiprocessing.get_all_start_methods(), "requires fork")
    def test_lock_held_by_another_process_times_out_fail_closed(self):
        context = multiprocessing.get_context("fork")
        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = str(Path(temp_dir) / "runner.lock")
            ready = context.Event()
            release = context.Event()
            result_queue = context.Queue()
            process = context.Process(
                target=_cross_process_lock_holder,
                args=(lock_path, ready, release, result_queue),
            )
            process.start()
            try:
                self.assertTrue(ready.wait(3))
                with self.assertRaises(runner.RunnerError) as caught:
                    with runner.exclusive_lock(lock_path, 0.08):
                        self.fail("lock unexpectedly acquired while another process holds it")
                self.assertEqual(caught.exception.code, "LOCK_TIMEOUT")
            finally:
                release.set()
                process.join(timeout=5)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=2)

            self.assertEqual(process.exitcode, 0)
            self.assertEqual(result_queue.get(timeout=2), "acquired")


class SecretAndBoundaryTests(unittest.TestCase):
    def test_sentinel_secret_is_redacted_from_streams_and_all_artifacts(self):
        sentinel = "sentinel-secret-value-7f91"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_path = root / "input.txt"
            artifact_dir = root / "artifacts"
            input_path.write_text("request contains " + sentinel, encoding="utf-8")
            args = type(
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
            responses = iter(
                [
                    "review response " + sentinel,
                    "second review " + sentinel,
                    "final response " + sentinel,
                ]
            )
            stdout = io.StringIO()
            stderr = io.StringIO()

            with mock.patch.dict(os.environ, {"SUBAGENT_API_KEY": sentinel}):
                with mock.patch.object(
                    runner,
                    "fetch_models",
                    return_value=(list(valid_config()["models"].values()), "test-fp"),
                ), mock.patch.object(
                    runner, "call_chat_completion", side_effect=lambda *args, **kwargs: next(responses)
                ):
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        runner.run_review(args, valid_config())

            collected = stdout.getvalue() + stderr.getvalue()
            artifact_data = b"".join(
                path.read_bytes()
                for path in artifact_dir.rglob("*")
                if path.is_file()
            )

        self.assertNotIn(sentinel, collected)
        self.assertNotIn(sentinel.encode("utf-8"), artifact_data)
        self.assertIn(b"[REDACTED]", artifact_data)

    def test_runner_and_bridge_do_not_import_v4_or_v5_modules(self):
        for path in (RUNNER_PATH, BRIDGE_PATH):
            with self.subTest(path=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
                imported_modules = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imported_modules.extend(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imported_modules.append(node.module)

                forbidden = [
                    name
                    for name in imported_modules
                    if re.search(r"(^|[._])v[45]([._]|$)", name.lower())
                ]
                self.assertEqual(forbidden, [])


class PortFailoverTests(unittest.TestCase):
    @staticmethod
    def make_error(code, message, status_code=None, retryable=None):
        error = runner.RunnerError(code, message)
        if status_code is not None:
            error.status_code = status_code
        if retryable is not None:
            error.retryable = retryable
        return error

    def test_primary_endpoint_success_does_not_call_fallback(self):
        primary = "https://primary.example/v1"
        fallback = "https://fallback.example/v1"
        config = valid_config()
        config["fallback_endpoints"] = [fallback]
        messages = [{"role": "user", "content": "hello"}]

        with mock.patch.object(
            runner, "_call_chat_completion_once", return_value="response"
        ) as call_once:
            result = runner.call_chat_completion(primary, "model", messages, config)

        self.assertEqual(result, "response")
        call_once.assert_called_once_with(primary, "model", messages, config, None)

    def test_failover_on_timeout_or_connection_error_preserves_model_suffix(self):
        primary = "https://primary.example/v1"
        fallback = "https://fallback.example/v1"
        model = "gpt-6.2-astra:academic"
        messages = [{"role": "user", "content": "keep this payload unchanged"}]

        failures = (
            self.make_error("UNKNOWN_OUTCOME", "timeout"),
            self.make_error(
                "HTTP_ERROR", "temporary connection failure", status_code=503, retryable=True
            ),
        )
        for failure in failures:
            with self.subTest(code=failure.code):
                config = valid_config()
                config["fallback_endpoints"] = [fallback]
                with mock.patch.object(
                    runner,
                    "_call_chat_completion_once",
                    side_effect=[failure, "fallback response"],
                ) as call_once:
                    result = runner.call_chat_completion(primary, model, messages, config)

                self.assertEqual(result, "fallback response")
                self.assertEqual(
                    call_once.call_args_list,
                    [
                        mock.call(primary, model, messages, config, None),
                        mock.call(fallback, model, messages, config, None),
                    ],
                )

    def test_non_retryable_auth_error_stops_immediately(self):
        primary = "https://primary.example/v1"
        fallback = "https://fallback.example/v1"
        config = valid_config()
        config["fallback_endpoints"] = [fallback]
        error = self.make_error("HTTP_ERROR", "unauthorized", status_code=401)

        with mock.patch.object(
            runner, "_call_chat_completion_once", side_effect=error
        ) as call_once:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.call_chat_completion(primary, "model", [], config)

        self.assertIs(caught.exception, error)
        call_once.assert_called_once_with(primary, "model", [], config, None)

    def test_all_endpoints_exhausted_raises_redacted_summary_and_single_endpoint_preserves_error(self):
        primary = "https://primary.example/v1"
        fallback = "https://fallback.example/v1"
        config = valid_config()
        config["fallback_endpoints"] = [fallback]
        first_error = self.make_error(
            "UNKNOWN_OUTCOME", "timeout; secret=first-secret"
        )
        second_error = self.make_error(
            "HTTP_ERROR", "connection failed; secret=second-secret", status_code=503
        )

        with mock.patch.object(
            runner,
            "_call_chat_completion_once",
            side_effect=[first_error, second_error],
        ):
            with self.assertRaises(runner.RunnerError) as caught:
                runner.call_chat_completion(primary, "model", [], config)

        self.assertEqual(caught.exception.code, "ENDPOINTS_EXHAUSTED")
        summary = str(caught.exception)
        self.assertIn("endpoint 1: UNKNOWN_OUTCOME", summary)
        self.assertIn("endpoint 2:", summary)
        self.assertIn("HTTP_ERROR", summary)
        self.assertIn("status=503", summary)
        for sensitive_value in (
            primary,
            fallback,
            "first-secret",
            "second-secret",
        ):
            self.assertNotIn(sensitive_value, summary)

        single_config = valid_config()
        single_error = self.make_error("UNKNOWN_OUTCOME", "single endpoint failed")
        with mock.patch.object(
            runner, "_call_chat_completion_once", side_effect=single_error
        ):
            with self.assertRaises(runner.RunnerError) as single_caught:
                runner.call_chat_completion(primary, "model", [], single_config)

        self.assertIs(single_caught.exception, single_error)

    def test_load_config_parses_fallback_endpoints_without_monkey_patching(self):
        original_call = runner.call_chat_completion
        first = "https://Backup.example/v1"
        equivalent = "https://backup.example:443/v1/"
        second = "http://backup-two.example/v1"

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            config = valid_config()
            config["fallback_endpoints"] = [first, equivalent, second]
            write_config(config_path, config)
            parsed = runner.load_config(config_path)

            self.assertEqual(
                [runner.normalize_endpoint(value) for value in parsed["fallback_endpoints"]],
                [runner.normalize_endpoint(first), runner.normalize_endpoint(second)],
            )

            legacy_path = Path(temp_dir) / "legacy-config.json"
            legacy_config = valid_config()
            legacy_config["endpoints"] = [first, equivalent]
            write_config(legacy_path, legacy_config)
            legacy_parsed = runner.load_config(legacy_path)

        self.assertEqual(
            [runner.normalize_endpoint(value) for value in legacy_parsed["fallback_endpoints"]],
            [runner.normalize_endpoint(first)],
        )
        self.assertIs(runner.call_chat_completion, original_call)


class ModelSuffixValidationTests(unittest.TestCase):
    def test_review_models_accepts_exact_academic_and_factcheck_suffixes(self):
        config = valid_config()
        model_spec = (
            "gpt-6.2-astra:academic,"
            "claude-sonnet-5.5:factcheck,"
            "claude-opus-5.5"
        )

        self.assertEqual(
            runner._select_review_models(config, model_spec),
            [
                "gpt-6.2-astra:academic",
                "claude-sonnet-5.5:factcheck",
                "claude-opus-5.5",
            ],
        )

    def test_plain_model_names_containing_keywords_are_accepted(self):
        config = valid_config()
        model_spec = "my-academic-model,factcheck-v1,gpt-6.2-astra"

        self.assertEqual(
            runner._select_review_models(config, model_spec),
            ["my-academic-model", "factcheck-v1", "gpt-6.2-astra"],
        )

    def test_invalid_or_duplicate_suffixes_are_rejected(self):
        config = valid_config()
        invalid_models = (
            ":academic",
            "gpt-6.2-astra:academic:academic",
            "gpt-6.2-astra:unknown",
            "gpt-6.2-astra:academic-v2",
        )

        for model_spec in invalid_models:
            with self.subTest(selector="review", model_spec=model_spec):
                with self.assertRaises(runner.RunnerError) as caught:
                    runner._select_review_models(config, model_spec)
                self.assertEqual(caught.exception.code, "ARGUMENT_ERROR")

            with self.subTest(selector="coder", model_spec=model_spec):
                with self.assertRaises(runner.RunnerError) as caught:
                    runner._select_coder_model(config, cli_model=model_spec)
                self.assertEqual(caught.exception.code, "ARGUMENT_ERROR")


class ProtocolErrorFailoverTests(unittest.TestCase):
    def test_failover_on_truncated_sse_protocol_error(self):
        primary = "https://primary.example/v1"
        fallback = "https://fallback.example/v1"
        model = "gpt-6.2-astra:academic"
        messages = [{"role": "user", "content": "preserve this payload"}]
        config = valid_config()
        config["fallback_endpoints"] = [fallback]
        protocol_error = runner.RunnerError(
            "PROTOCOL_ERROR", "SSE stream ended without [DONE]"
        )
        protocol_error.retryable = True

        with mock.patch.object(
            runner,
            "_call_chat_completion_once",
            side_effect=[protocol_error, "fallback response"],
        ) as call_once:
            result = runner.call_chat_completion(primary, model, messages, config)

        self.assertEqual(result, "fallback response")
        self.assertEqual(
            call_once.call_args_list,
            [
                mock.call(primary, model, messages, config, None),
                mock.call(fallback, model, messages, config, None),
            ],
        )

        single_config = valid_config()
        with mock.patch.object(
            runner, "_call_chat_completion_once", side_effect=protocol_error
        ) as single_call:
            with self.assertRaises(runner.RunnerError) as caught:
                runner.call_chat_completion(primary, model, messages, single_config)

        self.assertIs(caught.exception, protocol_error)
        self.assertEqual(caught.exception.code, "PROTOCOL_ERROR")
        single_call.assert_called_once_with(
            primary, model, messages, single_config, None
        )


class PatchRepairJsonContractTests(unittest.TestCase):
    def test_patch_messages_request_closed_json_not_unified_diff(self):
        messages = runner._patch_messages("update file")
        system_prompt = messages[0]["content"]

        self.assertIn("summary", system_prompt)
        self.assertIn("operations", system_prompt)
        self.assertIn("MISSING_CONTEXT:", system_prompt)
        self.assertNotIn("raw unified diff", system_prompt)

    def test_generate_patch_rejects_raw_unified_diff_and_records_failure_receipt(self):
        config = {
            "endpoint": "http://127.0.0.1:8080/v1/chat/completions",
            "limits": {"max_arbitration_bytes": 262144},
        }
        args = mock.Mock(control_plane_url=None, lock_file=None)
        state = {
            "generations": 0,
            "max_generations": runner.MAX_GENERATIONS,
            "model": "claude-opus-5.5",
            "status": "INIT",
        }
        raw_diff = "--- a/foo.txt\n+++ b/foo.txt\n@@ -1 +1 @@\n-old\n+new\n"

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                runner, "call_chat_completion", return_value=raw_diff
            ):
                result = runner._generate_patch(
                    Path(tmpdir), config, args, state, "update file"
                )

        self.assertEqual(result["kind"], "FAILURE")
        self.assertEqual(state["status"], "INVALID_PATCH")
        self.assertTrue(state.get("failure_receipt"))

    def test_generate_patch_preserves_missing_context_protocol(self):
        config = {
            "endpoint": "http://127.0.0.1:8080/v1/chat/completions",
            "limits": {"max_arbitration_bytes": 262144},
        }
        args = mock.Mock(control_plane_url=None, lock_file=None)
        state = {
            "generations": 0,
            "max_generations": runner.MAX_GENERATIONS,
            "model": "claude-opus-5.5",
            "status": "INIT",
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(
                runner, "call_chat_completion", return_value="MISSING_CONTEXT:\nfoo.py"
            ):
                result = runner._generate_patch(
                    Path(tmpdir), config, args, state, "update file"
                )

        self.assertEqual(result["kind"], "MISSING_CONTEXT")


class HybridDelimitedTransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cascade_cli = load_module(
            "veryfd_local_subagents_cascade_cli", ADDON_DIR / "cascade_cli.py"
        )

    @staticmethod
    def make_payload(operations):
        return {"summary": "hybrid transport regression", "operations": operations}

    @staticmethod
    def make_raw_payload(payload, nonce, blocks):
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        for block_id, content in blocks:
            raw += (
                "<<<BLOCK:{}:{}>>>>\n".format(block_id, nonce)
                + content
                + "\n<<<END_BLOCK:{}:{}>>>>\n".format(block_id, nonce)
            )
        return raw + "EOF\n"

    def assert_no_reference_keys(self, value):
        if isinstance(value, dict):
            for key, child in value.items():
                self.assertFalse(key.endswith("_ref"), "unresolved reference key: " + key)
                self.assert_no_reference_keys(child)
        elif isinstance(value, list):
            for child in value:
                self.assert_no_reference_keys(child)

    def test_format_json_error_receipt_includes_utf8_bytes_and_pos_slice(self):
        raw_text = "left 雪 bad right"
        pos = raw_text.index("bad")
        exc = json.JSONDecodeError("Expecting value", raw_text, pos)

        receipt = self.cascade_cli.format_json_error_receipt(raw_text, exc)

        self.assertIn(str(len(raw_text.encode("utf-8"))), receipt)
        self.assertIn(str(pos), receipt)
        self.assertIn("left", receipt)
        self.assertIn("right", receipt)

    def test_derive_deterministic_nonce_is_stable_and_avoids_collision(self):
        derive = self.cascade_cli.derive_deterministic_nonce
        canonical_text = '{"summary":"stable nonce"}'
        first = derive(canonical_text)

        self.assertEqual(derive(canonical_text), first)
        self.assertRegex(first, r"^[0-9a-f]{32}$")
        collided = derive("canonical text containing " + first)
        self.assertNotEqual(collided, first)
        self.assertRegex(collided, r"^[0-9a-f]{32}$")
        with self.assertRaises(ValueError):
            derive(canonical_text, max_salts=0)

    def test_parse_hybrid_edit_payload_preserves_mermaid_quotes_backticks_and_replace_newlines(self):
        nonce = "0123456789abcdef0123456789abcdef"
        overwrite_content = (
            'flowchart TD\n    A["quoted"] --> B[`tick`]\n\n'
            "first line\r\nsecond line\n"
        )
        leading_trailing_search = "\nsearch with blank edges\n"
        leading_trailing_replace = "\nreplacement with blank edges\n"
        plain_search = "plain search"
        plain_replace = "plain replacement"
        operations = [
            {"op": "overwrite", "path": "diagram.mmd", "content_ref": "b_content"},
            {
                "op": "replace",
                "path": "notes.md",
                "search_ref": "b_search_blank",
                "replace_ref": "b_replace_blank",
            },
            {
                "op": "replace",
                "path": "notes.md",
                "search_ref": "b_search_plain",
                "replace_ref": "b_replace_plain",
            },
            {"op": "overwrite", "path": "empty.txt", "content_ref": "b_empty"},
        ]
        payload = self.make_payload(operations)
        blocks = [
            ("b_content", overwrite_content),
            ("b_search_blank", leading_trailing_search),
            ("b_replace_blank", leading_trailing_replace),
            ("b_search_plain", plain_search),
            ("b_replace_plain", plain_replace),
            ("b_empty", ""),
        ]
        raw = self.make_raw_payload(payload, nonce, blocks)

        parsed = self.cascade_cli.parse_hybrid_edit_payload(raw, nonce)
        strict_payload = self.make_payload(
            [
                {"op": "overwrite", "path": "diagram.mmd", "content": overwrite_content},
                {
                    "op": "replace",
                    "path": "notes.md",
                    "search": leading_trailing_search,
                    "replace": leading_trailing_replace,
                },
                {
                    "op": "replace",
                    "path": "notes.md",
                    "search": plain_search,
                    "replace": plain_replace,
                },
                {"op": "overwrite", "path": "empty.txt", "content": ""},
            ]
        )
        strict_parsed = self.cascade_cli.parse_strict_edit_payload(
            json.dumps(strict_payload, ensure_ascii=False)
        )

        self.assertEqual(parsed, strict_parsed)
        self.assertEqual(parsed["operations"][0]["content"], overwrite_content)
        self.assertEqual(parsed["operations"][1]["search"], leading_trailing_search)
        self.assertEqual(parsed["operations"][1]["replace"], leading_trailing_replace)
        self.assertEqual(parsed["operations"][2]["search"], plain_search)
        self.assertEqual(parsed["operations"][2]["replace"], plain_replace)
        self.assertEqual(parsed["operations"][3]["content"], "")
        self.assert_no_reference_keys(parsed)

    def test_parse_hybrid_edit_payload_rejects_malformed_and_fails_closed(self):
        nonce = "fedcba9876543210fedcba9876543210"
        valid_operation = {
            "op": "overwrite",
            "path": "file.txt",
            "content_ref": "b_content",
        }

        duplicate_json = (
            '{"summary":"first","summary":"second","operations":[]}\nEOF\n'
        )
        with self.subTest(case="duplicate JSON key"), self.assertRaises(ValueError):
            self.cascade_cli.parse_hybrid_edit_payload(duplicate_json, nonce)

        valid_payload = self.make_payload([valid_operation])
        valid_raw = self.make_raw_payload(valid_payload, nonce, [("b_content", "content")])
        with self.subTest(case="trailing garbage") , self.assertRaises(ValueError):
            self.cascade_cli.parse_hybrid_edit_payload(valid_raw + "garbage", nonce)

        missing_block_raw = self.make_raw_payload(valid_payload, nonce, [])
        with self.subTest(case="missing block"), self.assertRaises(ValueError):
            self.cascade_cli.parse_hybrid_edit_payload(missing_block_raw, nonce)

        ordered_payload = self.make_payload(
            [
                {"op": "overwrite", "path": "a.txt", "content_ref": "b_first"},
                {"op": "overwrite", "path": "b.txt", "content_ref": "b_second"},
            ]
        )
        reversed_blocks = self.make_raw_payload(
            ordered_payload, nonce, [("b_second", "second"), ("b_first", "first")]
        )
        with self.subTest(case="out-of-order blocks"), self.assertRaises(ValueError):
            self.cascade_cli.parse_hybrid_edit_payload(reversed_blocks, nonce)

        orphan_block_raw = self.make_raw_payload(
            valid_payload,
            nonce,
            [("b_content", "content"), ("b_unknown", "unreferenced")],
        )
        with self.subTest(case="unknown reference"), self.assertRaises(ValueError):
            self.cascade_cli.parse_hybrid_edit_payload(orphan_block_raw, nonce)

        start_marker = "<<<BLOCK:b_content:{}>>>>\n".format(nonce)
        crlf_structure = valid_raw.replace(start_marker, start_marker[:-1] + "\r\n", 1)
        with self.subTest(case="CRLF structural line"), self.assertRaises(ValueError):
            self.cascade_cli.parse_hybrid_edit_payload(crlf_structure, nonce)


if __name__ == "__main__":
    unittest.main()
