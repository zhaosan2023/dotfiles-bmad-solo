#!/usr/bin/env python3
import argparse
import contextlib
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse


PROMPT_VERSIONS = {
    "review_bmad_rigor": "1.0.0",
    "review_generic": "1.0.0",
    "arbitration": "1.0.0",
    "patch": "1.0.0",
    "patch_repair": "1.0.0",
}

MAX_GENERATIONS = 2
DEFAULT_CONFIG = Path.home() / ".config" / "veryfd-local-subagents" / "config.json"
DEFAULT_LOCK = Path.home() / ".config" / "veryfd-local-subagents" / "runner.lock"


class RunnerError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def redact(value):
    text = str(value)
    key = os.environ.get("SUBAGENT_API_KEY")
    if key:
        text = text.replace(key, "[REDACTED]")
    return text


def fail(code, message):
    raise RunnerError(code, redact(message))


def _contains_secret_field(value):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "").replace("_", "")
            if normalized in ("apikey", "token"):
                return True
            if _contains_secret_field(child):
                return True
    elif isinstance(value, list):
        return any(_contains_secret_field(child) for child in value)
    return False


def normalize_endpoint(url):
    if not isinstance(url, str) or not url:
        raise ValueError("endpoint URL must be a non-empty string")
    if any(ord(char) < 33 or ord(char) > 126 for char in url) or "\\" in url:
        raise ValueError("endpoint URL contains unsupported characters")
    if "?" in url or "#" in url:
        raise ValueError("endpoint URL must not contain a query or fragment")
    try:
        parsed = urllib.parse.urlsplit(url)
        scheme = parsed.scheme.lower()
        if scheme not in ("http", "https"):
            raise ValueError("endpoint URL scheme must be http or https")
        if not parsed.netloc or parsed.username is not None or parsed.password is not None:
            raise ValueError("endpoint URL must have a host and must not contain userinfo")
        if "@" in parsed.netloc:
            raise ValueError("endpoint URL must not contain userinfo")
        host = parsed.hostname
        if not host:
            raise ValueError("endpoint URL has no hostname")
        host = host.lower()
        if any(char.isspace() for char in host):
            raise ValueError("endpoint URL has an invalid hostname")
        port = parsed.port
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("endpoint URL cannot be parsed") from exc
    if port is None:
        port = 443 if scheme == "https" else 80
    path = parsed.path or "/"
    if not path.startswith("/"):
        raise ValueError("endpoint URL path must be absolute")
    while len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    if path.endswith("/chat/completions"):
        path = path[:-len("/chat/completions")]
        while len(path) > 1 and path.endswith("/"):
            path = path[:-1]
    if path == "":
        path = "/"
    return scheme, host, port, path


def models_endpoint_from_chat_endpoint(endpoint: str) -> str:
    try:
        normalize_endpoint(endpoint)
        parsed = urllib.parse.urlsplit(endpoint)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid chat-completion endpoint: " + str(exc)) from exc
    path = parsed.path.rstrip("/")
    suffix = "/v1/chat/completions"
    if not path.endswith(suffix):
        raise ValueError("endpoint path must end with /v1/chat/completions")
    models_path = path[:-len(suffix)] + "/v1/models"
    return urllib.parse.urlunsplit(
        (parsed.scheme.lower(), parsed.netloc, models_path, "", "")
    )


def fetch_models(endpoint, config, control_plane_url=None) -> tuple[list[str], str | None]:
    try:
        normalized_endpoint = normalize_endpoint(endpoint)
    except (TypeError, ValueError) as exc:
        fail("URL_ERROR", "invalid data-plane endpoint: " + str(exc))

    if control_plane_url is not None:
        try:
            normalized_control = normalize_endpoint(control_plane_url)
        except (TypeError, ValueError) as exc:
            fail("URL_ERROR", "invalid control-plane URL: " + str(exc))
        if normalized_endpoint == normalized_control:
            fail("SELF_LOCK_RISK", "control-plane and data-plane endpoints are the same")

    try:
        models_url = models_endpoint_from_chat_endpoint(endpoint)
    except (TypeError, ValueError) as exc:
        fail("URL_ERROR", "cannot derive models endpoint: " + str(exc))

    parsed = urllib.parse.urlsplit(models_url)
    target = parsed.path or "/"
    headers = {"Accept": "application/json"}
    api_key = os.environ.get("SUBAGENT_API_KEY")
    if api_key:
        headers["Authorization"] = "Bearer " + api_key

    connection = None
    try:
        scheme = parsed.scheme.lower()
        host = parsed.hostname
        port = parsed.port
        if not host:
            fail("URL_ERROR", "models endpoint has no hostname")
        timeout = min(config["timeouts"]["connect_sec"], config["timeouts"]["total_sec"])
        if scheme == "https":
            connection = http.client.HTTPSConnection(host, port, timeout=timeout)
        else:
            connection = http.client.HTTPConnection(host, port, timeout=timeout)

        deadline = time.monotonic() + config["timeouts"]["total_sec"]
        connection.request("GET", target, headers=headers)

        time_left = deadline - time.monotonic()
        if time_left <= 0:
            fail("MODEL_FETCH_TIMEOUT", "models request exceeded total_sec")
        if connection.sock is not None:
            connection.sock.settimeout(min(config["timeouts"]["read_sec"], time_left))

        response = connection.getresponse()
        if 300 <= response.status < 400:
            fail("HTTP_REDIRECT", "HTTP redirects are forbidden")
        if response.status != 200:
            fail("HTTP_ERROR", "models endpoint returned HTTP status " + str(response.status))

        time_left = deadline - time.monotonic()
        if time_left <= 0:
            fail("MODEL_FETCH_TIMEOUT", "models request exceeded total_sec")
        if connection.sock is not None:
            connection.sock.settimeout(min(config["timeouts"]["read_sec"], time_left))

        body = response.read(config["limits"]["max_response_bytes"] + 1)
        if len(body) > config["limits"]["max_response_bytes"]:
            fail("RESPONSE_TOO_LARGE", "models response exceeded max_response_bytes")
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            fail("MODEL_LIST_ERROR", "models endpoint returned invalid JSON: " + str(exc))
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            fail("MODEL_LIST_ERROR", "models response must contain a data list")

        model_ids = []
        for index, item in enumerate(payload["data"]):
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("id"), str)
                or not item["id"].strip()
            ):
                fail(
                    "MODEL_LIST_ERROR",
                    "models response data item "
                    + str(index)
                    + " must contain a non-empty string id",
                )
            model_ids.append(item["id"])

        return model_ids, response.getheader("X-Aurora-Registry-Fingerprint")
    except RunnerError:
        raise
    except (socket.timeout, TimeoutError) as exc:
        fail("MODEL_FETCH_TIMEOUT", "models request timed out: " + str(exc))
    except (OSError, http.client.HTTPException) as exc:
        fail("MODEL_FETCH_ERROR", "models request failed: " + str(exc))
    finally:
        if connection is not None:
            connection.close()


def _same_endpoint(left, right):
    return normalize_endpoint(left) == normalize_endpoint(right)


def _config_number(value, label, minimum):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        fail("CONFIG_ERROR", label + " must be a number")
    result = float(value)
    if result < minimum:
        fail("CONFIG_ERROR", label + " must be at least " + str(minimum))
    return result


def load_config(config_path):
    path = Path(config_path).expanduser()
    try:
        metadata = path.lstat()
    except OSError as exc:
        fail("CONFIG_ERROR", "cannot access config file: " + str(exc))
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        fail("CONFIG_ERROR", "config must be a regular file and not a symbolic link")
    if stat.S_IMODE(metadata.st_mode) != 0o600:
        fail("CONFIG_ERROR", "config permissions must be exactly 0600")
    try:
        raw = path.read_bytes()
        config = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        fail("CONFIG_ERROR", "cannot read valid UTF-8 JSON config: " + str(exc))
    if not isinstance(config, dict):
        fail("CONFIG_ERROR", "config root must be a JSON object")
    if _contains_secret_field(config):
        fail("CONFIG_ERROR", "config must not contain api_key, apiKey, or token fields")
    required = ("endpoint", "models", "timeouts", "limits")
    for key in required:
        if key not in config:
            fail("CONFIG_ERROR", "config is missing required field: " + key)
    try:
        normalize_endpoint(config["endpoint"])
    except (TypeError, ValueError) as exc:
        fail("CONFIG_ERROR", "invalid endpoint: " + str(exc))
    models = config["models"]
    if not isinstance(models, dict):
        fail("CONFIG_ERROR", "models must be a JSON object")
    for name in ("review_a", "review_b", "arbitrator", "coder"):
        if not isinstance(models.get(name), str) or not models[name].strip():
            fail("CONFIG_ERROR", "models." + name + " must be a non-empty string")
    timeouts = config["timeouts"]
    if not isinstance(timeouts, dict):
        fail("CONFIG_ERROR", "timeouts must be a JSON object")
    validated_timeouts = {}
    for name in ("connect_sec", "read_sec", "total_sec", "lock_wait_sec"):
        if name not in timeouts:
            fail("CONFIG_ERROR", "timeouts is missing " + name)
        validated_timeouts[name] = _config_number(
            timeouts[name], "timeouts." + name, 0 if name == "lock_wait_sec" else 0.01
        )
    limits = config["limits"]
    if not isinstance(limits, dict):
        fail("CONFIG_ERROR", "limits must be a JSON object")
    validated_limits = {}
    for name in ("max_input_bytes", "max_response_bytes", "max_arbitration_bytes"):
        value = limits.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            fail("CONFIG_ERROR", "limits." + name + " must be a positive integer")
        validated_limits[name] = value
    fallback_value = config.get("fallback_endpoints", config.get("endpoints", []))
    if not isinstance(fallback_value, list):
        fail("CONFIG_ERROR", "fallback_endpoints must be a list")
    fallback_endpoints = []
    seen_endpoints = {normalize_endpoint(config["endpoint"])}
    for index, fallback in enumerate(fallback_value):
        try:
            normalized_fallback = normalize_endpoint(fallback)
        except (TypeError, ValueError) as exc:
            fail("CONFIG_ERROR", "invalid fallback_endpoints[" + str(index) + "]: " + str(exc))
        if normalized_fallback not in seen_endpoints:
            seen_endpoints.add(normalized_fallback)
            fallback_endpoints.append(fallback)
    return {
        "endpoint": config["endpoint"],
        "fallback_endpoints": fallback_endpoints,
        "models": models,
        "timeouts": validated_timeouts,
        "limits": validated_limits,
        "config_path": path,
    }


@contextlib.contextmanager
def exclusive_lock(lock_path, wait_seconds):
    path = Path(lock_path).expanduser()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(str(path), flags, 0o600)
    except OSError as exc:
        fail("LOCK_ERROR", "cannot open lock file: " + str(exc))
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            fail("LOCK_ERROR", "lock file must be a regular file")
        os.fchmod(fd, 0o600)
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    fail("LOCK_TIMEOUT", "timed out waiting for the runner lock")
                time.sleep(min(0.05, max(0.001, deadline - time.monotonic())))
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _find_forbidden_call_fields(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ("tool_calls", "function_call"):
                return True
            if _find_forbidden_call_fields(child):
                return True
    elif isinstance(value, list):
        return any(_find_forbidden_call_fields(child) for child in value)
    return False


def parse_sse_stream(lines_iter, max_bytes):
    total = 0
    data_lines = []
    answer = []
    received_done = False

    def dispatch(payload):
        nonlocal received_done
        data = "\n".join(payload)
        if data == "[DONE]":
            received_done = True
            return
        if received_done:
            fail("PROTOCOL_ERROR", "received SSE data after [DONE]")
        try:
            event = json.loads(data)
        except (json.JSONDecodeError, UnicodeError) as exc:
            fail("PROTOCOL_ERROR", "malformed JSON in SSE data: " + str(exc))
        if not isinstance(event, dict):
            fail("PROTOCOL_ERROR", "SSE JSON event must be an object")
        if _find_forbidden_call_fields(event):
            fail("PROTOCOL_ERROR", "tool_calls and function_call are not supported")
        choices = event.get("choices")
        if choices is None:
            return
        if not isinstance(choices, list):
            fail("PROTOCOL_ERROR", "SSE choices must be a list")
        if not choices:
            return
        choice = choices[0]
        if not isinstance(choice, dict):
            fail("PROTOCOL_ERROR", "SSE choice must be an object")
        if choice.get("finish_reason") == "length":
            fail("PROTOCOL_ERROR", "model response was truncated because of length")
        delta = choice.get("delta")
        if delta is None:
            return
        if not isinstance(delta, dict):
            fail("PROTOCOL_ERROR", "SSE delta must be an object")
        content = delta.get("content")
        if content is not None:
            if not isinstance(content, str):
                fail("PROTOCOL_ERROR", "SSE delta content must be a string")
            answer.append(content)

    for raw_line in lines_iter:
        if isinstance(raw_line, bytes):
            total += len(raw_line)
            try:
                line = raw_line.decode("utf-8")
            except UnicodeDecodeError as exc:
                fail("PROTOCOL_ERROR", "SSE stream is not valid UTF-8: " + str(exc))
        elif isinstance(raw_line, str):
            encoded = raw_line.encode("utf-8")
            total += len(encoded)
            line = raw_line
        else:
            fail("PROTOCOL_ERROR", "SSE line must be text or bytes")
        if total > max_bytes:
            fail(
                "RESPONSE_TOO_LARGE",
                f"response exceeded max_response_bytes ({total} > {max_bytes})",
            )
        if line.endswith("\n"):
            line = line[:-1]
        if line.endswith("\r"):
            line = line[:-1]
        if line == "":
            if data_lines:
                dispatch(data_lines)
                data_lines = []
            continue
        if line.startswith(":"):
            continue
        field, separator, value = line.partition(":")
        if not separator:
            value = ""
        elif value.startswith(" "):
            value = value[1:]
        if field == "data":
            data_lines.append(value)
    if not received_done:
        fail("PROTOCOL_ERROR", "SSE stream ended without [DONE]")
    return "".join(answer)


def _response_lines(response, max_bytes, deadline, read_seconds, connection):
    consumed = 0
    while True:
        remaining = max_bytes - consumed
        if remaining < 0:
            fail(
                "RESPONSE_TOO_LARGE",
                f"response exceeded max_response_bytes ({consumed} > {max_bytes})",
            )
        time_left = deadline - time.monotonic()
        if time_left <= 0:
            fail("UNKNOWN_OUTCOME", "total request timeout; request outcome is unknown")
        if connection.sock is not None:
            connection.sock.settimeout(min(read_seconds, time_left))
        line = response.readline(remaining + 1)
        if not line:
            return
        consumed += len(line)
        if consumed > max_bytes:
            fail(
                "RESPONSE_TOO_LARGE",
                f"response exceeded max_response_bytes ({consumed} > {max_bytes})",
            )
        yield line


def _call_chat_completion_once(endpoint, model, messages, config, lock_file=None):
    normalized_endpoint = normalize_endpoint(endpoint)
    parsed = urllib.parse.urlsplit(endpoint)
    target = parsed.path or "/"
    body_object = {
        "model": model,
        "stream": True,
        "n": 1,
        "messages": messages,
    }
    try:
        body = json.dumps(body_object, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        fail("REQUEST_ERROR", "cannot encode request: " + str(exc))
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    api_key = os.environ.get("SUBAGENT_API_KEY")
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    if lock_file is None:
        lock_file = DEFAULT_LOCK
    wait = config["timeouts"]["lock_wait_sec"]
    with exclusive_lock(lock_file, wait):
        connection = None
        request_started = False
        deadline = time.monotonic() + config["timeouts"]["total_sec"]
        try:
            scheme, host, port, unused_path = normalized_endpoint
            timeout = min(config["timeouts"]["connect_sec"], config["timeouts"]["total_sec"])
            if scheme == "https":
                connection = http.client.HTTPSConnection(host, port, timeout=timeout)
            else:
                connection = http.client.HTTPConnection(host, port, timeout=timeout)
            request_started = True
            connection.request("POST", target, body=body, headers=headers)
            if connection.sock is not None:
                time_left = deadline - time.monotonic()
                if time_left <= 0:
                    fail("UNKNOWN_OUTCOME", "total request timeout; request outcome is unknown")
                connection.sock.settimeout(min(config["timeouts"]["read_sec"], time_left))
            response = connection.getresponse()
            if 300 <= response.status < 400:
                fail("HTTP_REDIRECT", "HTTP redirects are forbidden")
            if response.status < 200 or response.status >= 300:
                error = RunnerError("HTTP_ERROR", "endpoint returned HTTP status " + str(response.status))
                error.status_code = response.status
                raise error
            try:
                result = parse_sse_stream(
                    _response_lines(
                        response,
                        config["limits"]["max_response_bytes"],
                        deadline,
                        config["timeouts"]["read_sec"],
                        connection,
                    ),
                    config["limits"]["max_response_bytes"],
                )
            except RunnerError:
                raise
            except (socket.timeout, TimeoutError, OSError, http.client.HTTPException) as exc:
                fail("UNKNOWN_OUTCOME", "response stream failed; request outcome is unknown: " + str(exc))
            return redact(result)
        except RunnerError:
            raise
        except (socket.timeout, TimeoutError, OSError, http.client.HTTPException) as exc:
            if request_started:
                fail("UNKNOWN_OUTCOME", "HTTP request failed; request outcome is unknown: " + str(exc))
            error = RunnerError("HTTP_ERROR", redact("could not connect to endpoint: " + str(exc)))
            error.retryable = True
            raise error
        finally:
            if connection is not None:
                connection.close()


def call_chat_completion(
    endpoint,
    model,
    messages,
    config,
    control_plane_url=None,
    lock_file=None,
):
    try:
        normalized_endpoint = normalize_endpoint(endpoint)
    except (TypeError, ValueError) as exc:
        fail("URL_ERROR", "invalid data-plane endpoint: " + str(exc))
    if not isinstance(config, dict):
        fail("CONFIG_ERROR", "chat completion config must be an object")
    fallback_value = config.get("fallback_endpoints", config.get("endpoints", []))
    if not isinstance(fallback_value, list):
        fail("CONFIG_ERROR", "fallback_endpoints must be a list")
    candidates = [(endpoint, normalized_endpoint)]
    seen_endpoints = {normalized_endpoint}
    for index, fallback in enumerate(fallback_value):
        try:
            normalized_fallback = normalize_endpoint(fallback)
        except (TypeError, ValueError) as exc:
            fail("CONFIG_ERROR", "invalid fallback_endpoints[" + str(index) + "]: " + str(exc))
        if normalized_fallback not in seen_endpoints:
            seen_endpoints.add(normalized_fallback)
            candidates.append((fallback, normalized_fallback))
    normalized_control = None
    if control_plane_url is not None:
        try:
            normalized_control = normalize_endpoint(control_plane_url)
        except (TypeError, ValueError) as exc:
            fail("URL_ERROR", "invalid control-plane URL: " + str(exc))
    if normalized_control is not None and any(
        normalized == normalized_control for unused_url, normalized in candidates
    ):
        fail("SELF_LOCK_RISK", "control-plane and data-plane endpoints are the same")
    try:
        timeouts = config["timeouts"]
        limits = config["limits"]
        if not isinstance(timeouts, dict) or not isinstance(limits, dict):
            raise TypeError
        for name in ("connect_sec", "read_sec", "total_sec"):
            _config_number(timeouts[name], "timeouts." + name, 0.01)
        _config_number(timeouts["lock_wait_sec"], "timeouts.lock_wait_sec", 0)
        response_limit = limits["max_response_bytes"]
        if isinstance(response_limit, bool) or not isinstance(response_limit, int) or response_limit < 1:
            fail("CONFIG_ERROR", "limits.max_response_bytes must be a positive integer")
    except RunnerError:
        raise
    except (KeyError, TypeError) as exc:
        fail("CONFIG_ERROR", "invalid chat completion config: " + str(exc))

    failures = []
    for index, (candidate, unused_normalized) in enumerate(candidates):
        try:
            return _call_chat_completion_once(candidate, model, messages, config, lock_file)
        except RunnerError as exc:
            status = getattr(exc, "status_code", None)
            retryable = (
                getattr(exc, "retryable", False)
                or exc.code == "UNKNOWN_OUTCOME"
                or (
                    exc.code == "PROTOCOL_ERROR"
                    and exc.message == "SSE stream ended without [DONE]"
                )
            )
            if status is not None:
                retryable = status in (500, 502, 503, 504)
            if not retryable:
                raise
            if len(candidates) == 1:
                raise
            summary = "endpoint " + str(index + 1) + ": " + exc.code
            if status is not None:
                summary += " status=" + str(status)
            failures.append(redact(summary))
    fail("ENDPOINTS_EXHAUSTED", "all candidate endpoints failed: " + "; ".join(failures))


def _safe_artifact_dir(path):
    directory = Path(path).expanduser()
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        metadata = directory.lstat()
    except OSError as exc:
        fail("ARTIFACT_ERROR", "cannot create artifact directory: " + str(exc))
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        fail("ARTIFACT_ERROR", "artifact path must be a directory and not a symbolic link")
    try:
        os.chmod(str(directory), 0o700)
    except OSError as exc:
        fail("ARTIFACT_ERROR", "cannot set artifact directory permissions: " + str(exc))
    return directory


def _write_artifact(directory, name, content):
    if isinstance(content, str):
        data = redact(content).encode("utf-8")
    else:
        data = content
    path = directory / name
    flags = os.O_CREAT | os.O_WRONLY | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(path), flags, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                fail("ARTIFACT_ERROR", "artifact file must be a regular file")
            os.fchmod(fd, 0o600)
            offset = 0
            while offset < len(data):
                offset += os.write(fd, data[offset:])
        finally:
            os.close(fd)
    except OSError as exc:
        fail("ARTIFACT_ERROR", "cannot write artifact " + name + ": " + str(exc))
    return path


def _write_json(directory, name, value):
    serialized = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return _write_artifact(directory, name, serialized)


def _read_input(path, maximum):
    if path == "-":
        try:
            data = sys.stdin.buffer.read(maximum + 1)
        except OSError as exc:
            fail("INPUT_ERROR", "cannot read standard input: " + str(exc))
    else:
        try:
            with open(path, "rb") as handle:
                data = handle.read(maximum + 1)
        except OSError as exc:
            fail("INPUT_ERROR", "cannot read input file: " + str(exc))
    if len(data) > maximum:
        fail("BUDGET_EXCEEDED", "input exceeded max_input_bytes")
    try:
        return redact(data.decode("utf-8"))
    except UnicodeDecodeError as exc:
        fail("INPUT_ERROR", "input must be UTF-8 text: " + str(exc))


def _progress(message):
    sys.stderr.write(redact(message) + "\n")
    sys.stderr.flush()


def _review_prompts(profile, scenario):
    if profile == "bmad-rigor":
        review_system = (
            "You are an independent, rigorous software reviewer. Assess correctness, "
            "security, maintainability, and concrete failure modes. Prioritize actionable "
            "findings with severity and evidence. Do not invent repository context."
        )
    else:
        review_system = (
            "You are an independent software reviewer. Identify concrete defects, risks, "
            "and useful improvements, with evidence and actionable recommendations."
        )
    arbitration_system = (
        "You are the final independent reviewer. Reconcile the two anonymous reviews "
        "against the original material. Correct unsupported claims, identify disagreements, "
        "and provide a concise prioritized conclusion. Do not assume either reviewer is right."
    )
    if scenario:
        extension = (
            "\n\nRequested review scenario: "
            + scenario
            + ". Focus explicitly on this scenario while still reporting other material defects."
        )
        review_system += extension
        arbitration_system += extension
    return review_system, arbitration_system


def _validate_model_suffix(model_id, label):
    if ":" not in model_id:
        return model_id
    parts = model_id.split(":")
    if len(parts) != 2 or not parts[0] or parts[1] not in ("academic", "factcheck"):
        fail(
            "ARGUMENT_ERROR",
            label + " must use a non-empty base model ID with the exact suffix :academic or :factcheck",
        )
    return model_id


def _validate_model_ids(model_ids, label, expected_count):
    if len(model_ids) != expected_count:
        fail(
            "ARGUMENT_ERROR",
            label + " must contain exactly " + str(expected_count) + " model IDs",
        )
    if any(
        not isinstance(model_id, str)
        or not model_id
        or model_id != model_id.strip()
        for model_id in model_ids
    ):
        fail("ARGUMENT_ERROR", label + " must contain non-empty exact model IDs")
    for model_id in model_ids:
        _validate_model_suffix(model_id, label)
    if len(set(model_ids)) != len(model_ids):
        fail("ARGUMENT_ERROR", label + " must not contain duplicate model IDs")
    return model_ids


def _select_review_models(config, cli_models):
    if cli_models is None:
        model_ids = [
            config["models"]["review_a"],
            config["models"]["review_b"],
            config["models"]["arbitrator"],
        ]
        label = "configured review models"
    else:
        model_ids = cli_models.split(",")
        label = "--models"
    return _validate_model_ids(model_ids, label, 3)


def _select_coder_model(config, cli_model=None, saved_model=None):
    if saved_model is not None:
        model = saved_model
        label = "saved patch model"
    elif cli_model is not None:
        model = cli_model
        label = "--model"
    else:
        model = config["models"]["coder"]
        label = "configured coder model"
    if not isinstance(model, str) or not model or model != model.strip():
        fail("ARGUMENT_ERROR", label + " must be a non-empty exact model ID")
    _validate_model_suffix(model, label)
    return model


def _require_models(requested, available):
    missing = [model_id for model_id in requested if model_id not in available]
    if missing:
        fail(
            "MODEL_NOT_FOUND",
            "requested model ID(s) are not present in /v1/models: "
            + ", ".join(missing)
            + "; available models: "
            + ", ".join(available),
        )


def run_review(args, config):
    selected_models = _select_review_models(config, getattr(args, "models", None))
    available_models, registry_fingerprint = fetch_models(
        config["endpoint"],
        config,
        control_plane_url=args.control_plane_url,
    )
    _require_models(selected_models, available_models)

    directory = _safe_artifact_dir(args.artifact_dir)
    original = _read_input(args.input, config["limits"]["max_input_bytes"])
    review_system, arbitration_system = _review_prompts(args.profile, args.scenario)
    metadata = {
        "command": "review",
        "profile": args.profile,
        "scenario": args.scenario,
        "prompt_versions": PROMPT_VERSIONS,
        "models": {
            "review_a": selected_models[0],
            "review_b": selected_models[1],
            "arbitrator": selected_models[2],
        },
        "registry_fingerprint": registry_fingerprint,
    }
    _write_json(directory, "meta.json", metadata)
    _write_artifact(directory, "input.txt", original)
    _progress("Review 1/3: independent first review")
    review_a = call_chat_completion(
        config["endpoint"],
        selected_models[0],
        [
            {"role": "system", "content": review_system},
            {"role": "user", "content": original},
        ],
        config,
        control_plane_url=args.control_plane_url,
        lock_file=args.lock_file,
    )
    _write_artifact(directory, "rev1.txt", review_a)

    _progress("Review 2/3: independent second review")
    review_b = call_chat_completion(
        config["endpoint"],
        selected_models[1],
        [
            {"role": "system", "content": review_system},
            {"role": "user", "content": original},
        ],
        config,
        control_plane_url=args.control_plane_url,
        lock_file=args.lock_file,
    )
    _write_artifact(directory, "rev2.txt", review_b)

    arbitration_input = (
        "Original material:\n"
        + original
        + "\n\nReviewer X report:\n"
        + review_a
        + "\n\nReviewer Y report:\n"
        + review_b
    )
    arbitration_size = len(arbitration_input.encode("utf-8"))
    if arbitration_size > config["limits"]["max_arbitration_bytes"]:
        fail("BUDGET_EXCEEDED", "arbitration input exceeded max_arbitration_bytes")
    _progress("Review 3/3: independent arbitration")
    final_text = call_chat_completion(
        config["endpoint"],
        selected_models[2],
        [
            {"role": "system", "content": arbitration_system},
            {"role": "user", "content": arbitration_input},
        ],
        config,
        control_plane_url=args.control_plane_url,
        lock_file=args.lock_file,
    )
    _write_artifact(directory, "final.txt", final_text)
    summary = {
        "status": "SUCCESS",
        "command": "review",
        "artifact_dir": redact(str(directory)),
        "completed_reviews": 3,
        "final_artifact": "final.txt",
    }
    _write_json(directory, "summary.json", summary)
    return summary


def _parse_test_argv(raw):
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        fail("ARGUMENT_ERROR", "--test-argv must be a JSON array: " + str(exc))
    if not isinstance(value, list) or not value:
        fail("ARGUMENT_ERROR", "--test-argv must be a non-empty JSON array")
    if any(not isinstance(item, str) or not item for item in value):
        fail("ARGUMENT_ERROR", "every --test-argv element must be a non-empty string")
    return value


def _run_process(argv, cwd, timeout_seconds):
    env = {key: value for key, value in os.environ.items() if key != "SUBAGENT_API_KEY"}
    try:
        completed = subprocess.run(
            argv,
            cwd=str(cwd),
            env=env,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
        )
        return completed.returncode, redact(completed.stdout.decode("utf-8", "replace")), redact(
            completed.stderr.decode("utf-8", "replace")
        )
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or b""
        error = exc.stderr or b""
        if isinstance(output, bytes):
            output = output.decode("utf-8", "replace")
        if isinstance(error, bytes):
            error = error.decode("utf-8", "replace")
        return 124, redact(output), redact(error + "\nprocess timed out")
    except OSError as exc:
        return 127, "", redact(str(exc))


def _write_process_result(directory, prefix, result):
    code, stdout_text, stderr_text = result
    _write_artifact(directory, prefix + ".stdout.txt", stdout_text)
    _write_artifact(directory, prefix + ".stderr.txt", stderr_text)
    return code


def _git_root(repo):
    result = _run_process(["git", "rev-parse", "--show-toplevel"], repo, 30)
    if result[0] != 0:
        fail("REPO_ERROR", "repo is not a usable Git working tree")
    return Path(result[1].strip()).resolve()


def _validate_base_ref(base_ref):
    if not base_ref or base_ref.startswith("-") or "\n" in base_ref or "\r" in base_ref:
        fail("ARGUMENT_ERROR", "base-ref must be a non-empty Git ref and must not start with '-'")
    return base_ref


def _load_state(directory):
    path = directory / "state.json"
    try:
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            fail("STATE_ERROR", "state.json must be a regular file and not a symbolic link")
        state = json.loads(path.read_text(encoding="utf-8"))
    except RunnerError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        fail("STATE_ERROR", "cannot read valid patch state: " + str(exc))
    if not isinstance(state, dict):
        fail("STATE_ERROR", "patch state must be a JSON object")
    generations = state.get("generations")
    if isinstance(generations, bool) or not isinstance(generations, int) or generations < 0:
        fail("STATE_ERROR", "patch state has an invalid generation count")
    if state.get("max_generations") != MAX_GENERATIONS:
        fail("STATE_ERROR", "patch state has an unsupported generation limit")
    return state


def _save_state(directory, state):
    _write_json(directory, "state.json", state)


def _patch_messages(original, receipt=None, previous_patch=None, missing_context=None):
    system = (
        "Return only one plain JSON object with exactly the keys summary and operations. "
        "operations may contain create, overwrite, replace, or delete edits. Do not use "
        "Markdown fences or text outside the JSON object. If essential context is missing, "
        "return MISSING_CONTEXT: followed by the exact missing file paths or symbols, one "
        "per line. Do not claim tests were run."
    )
    user = "Change request:\n" + original
    if previous_patch is not None:
        user += "\n\nPrevious generated edit response:\n" + previous_patch
    if missing_context is not None:
        user += "\n\nPrevious context request:\n" + missing_context
    if receipt is not None:
        user += "\n\nFailure receipt from isolated worktree:\n" + receipt
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _generate_patch(directory, config, args, state, original, receipt=None, previous_patch=None,
                    missing_context=None):
    if state["generations"] >= MAX_GENERATIONS:
        fail("CIRCUIT_BREAKER", "maximum patch generations reached")
    number = state["generations"] + 1
    state["generations"] = number
    state["status"] = "GENERATING"
    _save_state(directory, state)
    _progress("Patch generation " + str(number) + " of " + str(MAX_GENERATIONS))
    cascade_cli = _load_cascade_cli()
    nonce = cascade_cli.derive_deterministic_nonce(original, attempt_index=number)
    messages = _patch_messages(original, receipt, previous_patch, missing_context)
    messages[1]["content"] += (
        "\n\nEdit transport instructions:\n"
        "Return one JSON object with summary and operations. For raw edit content, use the "
        "hybrid delimited-block format supported by the parser, beginning block markers with "
        "<<<BLOCK:. Use this exact nonce for the delimited blocks and do not alter it:\n"
        + str(nonce)
    )
    if sum(len(item["content"].encode("utf-8")) for item in messages) > config["limits"]["max_arbitration_bytes"]:
        state["status"] = "BUDGET_EXCEEDED"
        _save_state(directory, state)
        fail("BUDGET_EXCEEDED", "patch request exceeded max_arbitration_bytes")
    try:
        response = call_chat_completion(
            config["endpoint"], state["model"], messages, config,
            control_plane_url=args.control_plane_url, lock_file=args.lock_file,
        )
    except RunnerError as exc:
        state["status"] = exc.code
        _save_state(directory, state)
        raise
    response = redact(response)
    if response.startswith("MISSING_CONTEXT:"):
        _write_artifact(directory, "missing_context_gen" + str(number) + ".txt", response)
        state["status"] = "MISSING_CONTEXT"
        state["missing_context_file"] = "missing_context_gen" + str(number) + ".txt"
        _save_state(directory, state)
        return {"kind": "MISSING_CONTEXT", "number": number, "text": response}
    response_name = "patch_gen" + str(number) + ".response.txt"
    _write_artifact(directory, response_name, response)
    try:
        stripped_response = response.lstrip()
        if stripped_response.startswith(("```", "~~~")):
            raise ValueError("Markdown fences are not allowed")
        if "<<<BLOCK:" in response:
            payload = cascade_cli.parse_hybrid_edit_payload(response, nonce)
        else:
            payload = cascade_cli.parse_strict_edit_payload(response)
        operations = payload["operations"]
    except Exception as exc:
        receipt_text = redact(cascade_cli.format_json_error_receipt(response, exc))
        _write_artifact(directory, "failure_receipt.txt", receipt_text)
        state["status"] = "INVALID_PATCH"
        state["failure_receipt"] = receipt_text
        _save_state(directory, state)
        return {"kind": "FAILURE", "number": number, "receipt": receipt_text}
    state["last_patch"] = response_name
    state["patch_sha256"] = hashlib.sha256(response.encode("utf-8")).hexdigest()
    _save_state(directory, state)
    return {
        "kind": "OPERATIONS", "number": number, "operations": operations,
        "base_sha": state["base_sha"], "text": response,
    }


def _verify_patch(directory, repo, base_ref, test_argv, config, generated):
    number = generated["number"]
    worktree_parent = None
    worktree = None
    receipt_parts = []
    try:
        worktree_parent = Path(tempfile.mkdtemp(prefix="veryfd-subagent-worktree-"))
        worktree = worktree_parent / "tree"
        added = _run_process(
            ["git", "worktree", "add", "--detach", str(worktree), base_ref],
            repo, config["timeouts"]["total_sec"],
        )
        _write_process_result(directory, "worktree_add_gen" + str(number), added)
        if added[0] != 0:
            return False, "git worktree add failed:\n" + added[2] + added[1]
        core = _load_phase1_core()
        core.validate_and_apply_operations(worktree, generated["operations"])
        canonical = core.generate_canonical_diff(worktree, generated["base_sha"])
        _write_artifact(directory, "patch_gen" + str(number) + ".diff", canonical)
        generated["sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        test_result = _run_process(test_argv, worktree, config["timeouts"]["total_sec"])
        _write_process_result(directory, "test_gen" + str(number), test_result)
        if test_result[0] != 0:
            receipt_parts.append(
                "test command failed with exit code " + str(test_result[0]) + ":\n"
                + test_result[2] + test_result[1]
            )
            return False, "\n".join(receipt_parts)
        _write_artifact(directory, "verified.diff", canonical)
        return True, "Edit operations validated and the requested test command passed in an isolated worktree."
    except RunnerError:
        raise
    except Exception as exc:
        receipt_parts.append("isolated edit validation failed: " + redact(exc))
        return False, "\n".join(receipt_parts)
    finally:
        if worktree is not None and worktree.exists():
            removal = _run_process(
                ["git", "worktree", "remove", "--force", str(worktree)],
                repo, config["timeouts"]["total_sec"],
            )
            _write_process_result(directory, "worktree_remove_gen" + str(number), removal)
            if worktree.exists():
                shutil.rmtree(str(worktree), ignore_errors=True)
        if worktree_parent is not None:
            shutil.rmtree(str(worktree_parent), ignore_errors=True)


def _apply_and_test(directory, repo, base_ref, test_argv, config, generated):
    return _verify_patch(directory, repo, base_ref, test_argv, config, generated)


def _finish_patch_generation(directory, repo, config, args, state, original, test_argv,
                             generated, auto_repair):
    if generated["kind"] == "MISSING_CONTEXT":
        summary = {
            "status": "MISSING_CONTEXT",
            "command": "patch",
            "artifact_dir": redact(str(directory)),
            "generation": generated["number"],
            "missing_context": state.get("missing_context_file"),
            "base_sha": state.get("base_sha"),
            "stop_reason": generated.get("stop_reason"),
            "executed_checks": generated.get("executed_checks", []),
        }
        _write_json(directory, "summary.json", summary)
        return summary
    if generated["kind"] == "FAILURE":
        state["status"] = "NEEDS_REPAIR" if state["generations"] < MAX_GENERATIONS else "FAILED"
        state["failure_receipt"] = generated["receipt"]
        _save_state(directory, state)
        failure_receipt = generated["receipt"]
        previous_patch = ""
        success = False
    else:
        success, failure_receipt = _apply_and_test(
            directory, repo, state.get("effective_sha", state["base_ref"]),
            test_argv, config, generated
        )
        if success:
            state["status"] = "SUCCESS"
            state["failure_receipt"] = ""
            _save_state(directory, state)
            summary = {
                "status": "SUCCESS",
                "command": "patch",
                "artifact_dir": redact(str(directory)),
                "generation": generated["number"],
                "patch": "patch_gen" + str(generated["number"]) + ".diff",
                "sha256": generated["sha256"],
                "main_worktree_modified": False,
                "base_sha": state.get("base_sha"),
                "stop_reason": generated.get("stop_reason"),
                "executed_checks": generated.get("executed_checks", []),
            }
            _write_json(directory, "summary.json", summary)
            return summary
        state["failure_receipt"] = redact(failure_receipt)
        state["status"] = "NEEDS_REPAIR" if state["generations"] < MAX_GENERATIONS else "FAILED"
        _save_state(directory, state)
        previous_patch = generated["text"]

    if auto_repair and state["generations"] < MAX_GENERATIONS:
        _progress("Initial patch validation failed; making the single permitted repair attempt")
        repair_generated = _generate_patch(
            directory,
            config,
            args,
            state,
            original,
            receipt=failure_receipt,
            previous_patch=previous_patch,
        )
        return _finish_patch_generation(
            directory,
            repo,
            config,
            args,
            state,
            original,
            test_argv,
            repair_generated,
            False,
        )

    status = state["status"]
    summary = {
        "status": status,
        "command": "patch",
        "artifact_dir": redact(str(directory)),
        "generation": generated["number"],
        "failure_receipt": "failure_receipt.txt",
        "main_worktree_modified": False,
        "base_sha": state.get("base_sha"),
        "stop_reason": generated.get("stop_reason"),
        "executed_checks": generated.get("executed_checks", []),
    }
    _write_artifact(directory, "failure_receipt.txt", failure_receipt)
    _write_json(directory, "summary.json", summary)
    return summary


def _load_phase1_core():
    import importlib.util
    import sys

    path = Path(__file__).resolve().parent / "phase1_core.py"
    spec = importlib.util.spec_from_file_location("phase1_core", str(path))
    if spec is None or spec.loader is None:
        raise RunnerError("PHASE1_ERROR", "could not load phase1_core.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def run_patch(args, config):
    model = _select_coder_model(config, getattr(args, "model", None))
    available_models, registry_fingerprint = fetch_models(
        config["endpoint"],
        config,
        control_plane_url=args.control_plane_url,
    )
    _require_models([model], available_models)

    directory = _safe_artifact_dir(args.artifact_dir)
    if (directory / "state.json").exists():
        fail("STATE_ERROR", "patch state already exists; use repair or choose a new artifact directory")
    original = _read_input(args.input, config["limits"]["max_input_bytes"])
    test_argv = _parse_test_argv(args.test_argv)
    repo_path = Path(args.repo).expanduser().resolve()
    if not repo_path.is_dir():
        fail("REPO_ERROR", "repo must be an existing directory")
    repo = _git_root(repo_path)
    base_ref = _validate_base_ref(args.base_ref)
    phase1_core = _load_phase1_core()
    try:
        baseline = phase1_core.prepare_baseline(
            repo, base_ref, snapshot_dirty=getattr(args, "snapshot_dirty", False)
        )
    except phase1_core.Phase1Error as exc:
        fail(exc.code, exc.message)
    base_sha = baseline["base_sha"]
    snapshot_sha = baseline["snapshot_sha"]
    effective_sha = baseline["effective_sha"]
    _write_artifact(directory, "request.txt", original)
    state = {
        "max_generations": MAX_GENERATIONS,
        "generations": 0,
        "status": "READY",
        "base_ref": redact(base_ref),
        "base_sha": base_sha,
        "snapshot_sha": snapshot_sha,
        "effective_sha": effective_sha,
        "repo": redact(str(repo)),
        "failure_receipt": "",
        "model": model,
        "registry_fingerprint": registry_fingerprint,
        "prompt_versions": PROMPT_VERSIONS,
    }
    _save_state(directory, state)
    generated = _generate_patch(directory, config, args, state, original)
    summary = _finish_patch_generation(
        directory,
        repo,
        config,
        args,
        state,
        original,
        test_argv,
        generated,
        args.auto_repair,
    )
    return summary


def run_repair(args, config):
    directory = _safe_artifact_dir(args.artifact_dir)
    state = _load_state(directory)
    if state["generations"] >= MAX_GENERATIONS:
        fail("CIRCUIT_BREAKER", "maximum patch generations reached")
    if state.get("status") not in ("NEEDS_REPAIR", "MISSING_CONTEXT", "INVALID_PATCH", "ERROR",
                                   "UNKNOWN_OUTCOME", "HTTP_ERROR", "PROTOCOL_ERROR"):
        fail("STATE_ERROR", "patch state is not waiting for a repair attempt")

    model = _select_coder_model(
        config,
        getattr(args, "model", None),
        saved_model=state.get("model"),
    )
    available_models, registry_fingerprint = fetch_models(
        config["endpoint"],
        config,
        control_plane_url=args.control_plane_url,
    )
    _require_models([model], available_models)
    state["model"] = model
    state["registry_fingerprint"] = registry_fingerprint

    request_path = directory / "request.txt"
    try:
        original = request_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        fail("STATE_ERROR", "cannot read saved patch request: " + str(exc))
    repo_path = Path(args.repo).expanduser().resolve()
    if not repo_path.is_dir():
        fail("REPO_ERROR", "repo must be an existing directory")
    repo = _git_root(repo_path)
    base_ref = _validate_base_ref(state.get("base_ref", ""))
    test_argv = _parse_test_argv(args.test_argv)
    receipt = state.get("failure_receipt", "")
    previous_patch = ""
    last_patch = state.get("last_patch")
    if last_patch:
        try:
            previous_patch = (directory / last_patch).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            previous_patch = ""
    missing_context = None
    missing_file = state.get("missing_context_file")
    if missing_file:
        try:
            missing_context = (directory / missing_file).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            missing_context = None
    state["repo"] = redact(str(repo))
    state["status"] = "REPAIRING"
    _save_state(directory, state)
    generated = _generate_patch(
        directory,
        config,
        args,
        state,
        original,
        receipt=receipt or None,
        previous_patch=previous_patch or None,
        missing_context=missing_context,
    )
    summary = _finish_patch_generation(
        directory,
        repo,
        config,
        args,
        state,
        original,
        test_argv,
        generated,
        False,
    )
    summary["command"] = "repair"
    _write_json(directory, "summary.json", summary)
    return summary


def _print_json(value):
    sys.stdout.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _add_common_options(parser):
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--control-plane-url")
    parser.add_argument("--lock-file")


def _load_cascade_cli():
    import importlib.util
    import sys
    path = Path(__file__).resolve().parent / "cascade_cli.py"
    spec = importlib.util.spec_from_file_location("cascade_cli", str(path))
    if spec is None or spec.loader is None:
        raise ImportError("could not load cascade_cli.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["cascade_cli"] = module
    spec.loader.exec_module(module)
    return module


def build_parser():
    parser = argparse.ArgumentParser(prog="runner.py")
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor")
    _add_common_options(doctor)

    review = subparsers.add_parser("review")
    _add_common_options(review)
    review.add_argument("--input", required=True)
    review.add_argument("--artifact-dir", required=True)
    review.add_argument("--profile", choices=("bmad-rigor", "generic"), default="bmad-rigor")
    review.add_argument("--scenario")
    review.add_argument("--models")

    inspect = subparsers.add_parser("inspect")
    _add_common_options(inspect)
    inspect.add_argument("--input", required=True)
    inspect.add_argument("--artifact-dir", required=True)
    inspect.add_argument("--model")
    inspect.add_argument("--scenario")

    models = subparsers.add_parser("models")
    _add_common_options(models)
    models.add_argument("--json", action="store_true")

    patch = subparsers.add_parser("patch")
    _add_common_options(patch)
    patch.add_argument("--input", required=True)
    patch.add_argument("--artifact-dir", required=True)
    patch.add_argument("--repo", required=True)
    patch.add_argument("--base-ref", default="HEAD")
    patch.add_argument("--test-argv", required=True)
    patch.add_argument("--auto-repair", action="store_true")
    patch.add_argument("--snapshot-dirty", action="store_true")
    patch.add_argument("--model")

    repair = subparsers.add_parser("repair")
    _add_common_options(repair)
    repair.add_argument("--artifact-dir", required=True)
    repair.add_argument("--repo", required=True)
    repair.add_argument("--test-argv", required=True)
    repair.add_argument("--model")

    cascade = subparsers.add_parser("cascade")
    _add_common_options(cascade)
    cascade.add_argument("--mode", choices=("code", "debug"), default="code")
    cascade.add_argument("--input", required=True)
    cascade.add_argument("--artifact-dir", required=True)
    cascade.add_argument("--repo", required=True)
    cascade.add_argument("--base-ref", default="HEAD")
    cascade.add_argument("--snapshot-dirty", action="store_true")
    cascade.add_argument("--test-argv", required=True)
    cascade.add_argument("--test-framework", choices=("pytest", "unittest", "generic"), default="unittest")
    cascade.add_argument("--models")
    cascade.add_argument("--target-files")
    cascade.add_argument("--test-files")
    cascade.add_argument("--deadline-sec", type=float, default=600.0)
    cascade.add_argument("--max-rounds-per-role", type=int, default=2)
    return parser


def run_doctor(args, config):
    endpoint = config["endpoint"]
    try:
        normalized_data = normalize_endpoint(endpoint)
    except (TypeError, ValueError) as exc:
        fail("URL_ERROR", "invalid data-plane endpoint: " + str(exc))
    report = {
        "status": "OK",
        "config": redact(str(config["config_path"])),
        "data_plane": redact(endpoint),
        "data_plane_normalized": list(normalized_data),
        "control_plane": None,
        "self_lock_risk": None,
    }
    if args.control_plane_url is not None:
        try:
            normalized_control = normalize_endpoint(args.control_plane_url)
        except (TypeError, ValueError) as exc:
            fail("URL_ERROR", "invalid control-plane URL: " + str(exc))
        same = normalized_data == normalized_control
        report["control_plane"] = redact(args.control_plane_url)
        report["control_plane_normalized"] = list(normalized_control)
        report["self_lock_risk"] = same
        if same:
            report["status"] = "SELF_LOCK_RISK"
    return report


def run_inspect(args, config):
    import json
    from pathlib import Path

    model = _select_coder_model(config, getattr(args, "model", None))
    available_models, _ = fetch_models(
        config["endpoint"],
        config,
        control_plane_url=getattr(args, "control_plane_url", None),
    )
    _require_models([model], available_models)

    try:
        input_limit = config["limits"]["max_input_bytes"]
    except (KeyError, TypeError) as exc:
        fail("CONFIG_ERROR", "invalid limits.max_input_bytes: " + str(exc))
    if type(input_limit) is not int or input_limit <= 0:
        fail("CONFIG_ERROR", "limits.max_input_bytes must be a positive integer")
    try:
        with open(args.input, "rb") as source:
            input_bytes = source.read(input_limit + 1)
    except OSError as exc:
        fail("INPUT_ERROR", "could not read input: " + str(exc))
    if len(input_bytes) > input_limit:
        fail("INPUT_TOO_LARGE", "input exceeds max_input_bytes")
    try:
        input_text = input_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        fail("INPUT_ERROR", "input must be UTF-8: " + str(exc))

    directory = Path(args.artifact_dir)
    directory.mkdir(parents=True, exist_ok=True)
    meta = {
        "command": "inspect",
        "model": model,
        "scenario": getattr(args, "scenario", None),
        "read_only": True,
        "input_bytes": len(input_bytes),
    }
    (directory / "meta.json").write_text(
        json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (directory / "input.txt").write_bytes(input_bytes)

    system_prompt = (
        "Perform a read-only audit and diagnostic analysis of the supplied input. "
        "Do not produce a patch, diff, or other patch output. Do not claim that "
        "tests or commands were run, files were changed, or verification occurred. "
        "Ground findings only in the supplied input and clearly identify unknowns."
    )
    completion = call_chat_completion(
        config["endpoint"],
        model,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": input_text},
        ],
        config,
        control_plane_url=getattr(args, "control_plane_url", None),
    )
    if isinstance(completion, dict):
        inspect_text = completion.get("content")
        if inspect_text is None:
            choices = completion.get("choices") or []
            if choices:
                inspect_text = (choices[0].get("message") or {}).get("content")
    else:
        inspect_text = completion
    if not isinstance(inspect_text, str):
        fail("MODEL_ERROR", "model returned no inspection text")

    (directory / "inspect.txt").write_text(inspect_text, encoding="utf-8")
    summary = {
        "status": "SUCCESS",
        "command": "inspect",
        "model": model,
        "artifact_dir": redact(str(directory)),
        "inspect_artifact": "inspect.txt",
        "read_only": True,
        "main_worktree_modified": False,
        "tests_executed": False,
    }
    (directory / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def _cascade_dispatch(original):
    import functools
    import json
    import sys

    @functools.wraps(original)
    def wrapped(*call_args, **call_kwargs):
        argv = call_kwargs.get("argv", call_args[0] if call_args else None)
        parsed = build_parser().parse_args(argv)
        if parsed.command != "cascade":
            return original(*call_args, **call_kwargs)
        try:
            loader = globals().get("load_config") or globals().get("_load_config")
            if not callable(loader):
                raise RuntimeError("runner configuration loader is unavailable")
            config_path = getattr(parsed, "config", getattr(parsed, "config_path", None))
            config = loader(config_path)
            module = _load_cascade_cli()
            summary = module.run_cascade_cli(parsed, config, sys.modules[__name__])
            print(json.dumps(summary, sort_keys=True))
            return 0 if summary.get("status") == "SUCCESS" and summary.get("exit_code") == 0 else 1
        except Exception as exc:
            print(json.dumps({"command": "cascade", "status": "ERROR", "error": str(exc)}, sort_keys=True))
            return 1
    return wrapped


@_cascade_dispatch
def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if args.command == "doctor":
            summary = run_doctor(args, config)
            _print_json(summary)
            return 1 if summary["status"] == "SELF_LOCK_RISK" else 0
        if args.command == "models":
            available_models, fingerprint = fetch_models(
                config["endpoint"],
                config,
                control_plane_url=args.control_plane_url,
            )
            if args.json:
                _print_json(
                    {
                        "status": "OK",
                        "endpoint": redact(models_endpoint_from_chat_endpoint(config["endpoint"])),
                        "fingerprint": redact(fingerprint) if fingerprint is not None else None,
                        "models": [redact(model_id) for model_id in available_models],
                    }
                )
            else:
                for model_id in available_models:
                    sys.stdout.write(redact(model_id) + "\n")
                sys.stdout.flush()
            return 0
        if args.command == "inspect":
            if args.scenario is not None and not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.scenario
            ):
                fail("ARGUMENT_ERROR", "scenario must be 1 to 64 letters, digits, '_' or '-'")
            summary = run_inspect(args, config)
            _print_json(summary)
            return 0
        if args.command == "review":
            if args.scenario is not None and not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.scenario
            ):
                fail("ARGUMENT_ERROR", "scenario must be 1 to 64 letters, digits, '_' or '-'")
            summary = run_review(args, config)
            _print_json(summary)
            return 0
        if args.command == "patch":
            summary = run_patch(args, config)
            _print_json(summary)
            return 0 if summary["status"] == "SUCCESS" else 1
        if args.command == "repair":
            summary = run_repair(args, config)
            _print_json(summary)
            return 0 if summary["status"] == "SUCCESS" else 1
        fail("ARGUMENT_ERROR", "unsupported command")
    except RunnerError as exc:
        message = redact(exc.message)
        if getattr(args, "command", None) in ("review", "inspect"):
            _print_json({"status": exc.code, "error": message})
        elif getattr(args, "command", None) in ("patch", "repair"):
            _print_json({"status": exc.code, "error": message})
        sys.stderr.write(message + "\n")
        sys.stderr.flush()
        return 2
    except Exception as exc:
        message = redact("unexpected error: " + str(exc))
        if getattr(args, "command", None) in ("review", "inspect", "patch", "repair"):
            _print_json({"status": "INTERNAL_ERROR", "error": message})
        sys.stderr.write(message + "\n")
        sys.stderr.flush()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
