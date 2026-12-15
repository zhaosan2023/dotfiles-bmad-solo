#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.parse


DEFAULT_PROVIDERS = Path.home() / ".cline" / "data" / "settings" / "providers.json"


def normalize_base_url(url):
    if not isinstance(url, str) or not url:
        raise ValueError("baseUrl must be a non-empty string")
    if any(ord(char) < 33 or ord(char) > 126 for char in url) or "\\" in url:
        raise ValueError("baseUrl contains unsupported characters")
    if "?" in url or "#" in url:
        raise ValueError("baseUrl must not contain a query or fragment")
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("baseUrl scheme must be http or https")
    if not parsed.netloc or parsed.username is not None or parsed.password is not None:
        raise ValueError("baseUrl must have a host and must not contain userinfo")
    if "@" in parsed.netloc:
        raise ValueError("baseUrl must not contain userinfo")
    host = parsed.hostname
    if not host:
        raise ValueError("baseUrl has no hostname")
    host = host.lower()
    port = parsed.port
    if port is None:
        port = 443 if scheme == "https" else 80
    path = parsed.path or "/"
    while len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    if path.endswith("/chat/completions"):
        path = path[:-len("/chat/completions")]
        while len(path) > 1 and path.endswith("/"):
            path = path[:-1]
    if path == "":
        path = "/"
    return scheme, host, port, path


def read_control_plane(providers_file):
    path = Path(providers_file).expanduser()
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("cannot read valid providers.json: " + str(exc))
    if not isinstance(data, dict):
        raise ValueError("providers.json root must be a JSON object")
    providers = data.get("providers")
    if not isinstance(providers, dict) or not providers:
        raise ValueError("providers.json has no configured providers")
    candidates = []
    for provider in providers.values():
        if not isinstance(provider, dict):
            continue
        settings = provider.get("settings")
        if not isinstance(settings, dict) or "baseUrl" not in settings:
            continue
        base_url = settings.get("baseUrl")
        try:
            normalized = normalize_base_url(base_url)
        except (TypeError, ValueError) as exc:
            raise ValueError("providers.json contains an invalid baseUrl: " + str(exc))
        candidates.append((normalized, base_url))
    if not candidates:
        raise ValueError("providers.json contains no usable baseUrl")
    distinct = {}
    for normalized, url in candidates:
        distinct.setdefault(normalized, url)
    if len(distinct) != 1:
        raise ValueError("providers.json contains multiple different baseUrl values")
    return next(iter(distinct.values()))


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    providers_file = str(DEFAULT_PROVIDERS)
    forwarded = []
    index = 0
    while index < len(argv):
        item = argv[index]
        if item == "--providers-file":
            if index + 1 >= len(argv):
                sys.stderr.write("bridge: --providers-file requires a path\n")
                return 2
            providers_file = argv[index + 1]
            index += 2
            continue
        if item.startswith("--providers-file="):
            providers_file = item.split("=", 1)[1]
            if not providers_file:
                sys.stderr.write("bridge: --providers-file requires a path\n")
                return 2
            index += 1
            continue
        forwarded.append(item)
        index += 1
    try:
        control_plane_url = read_control_plane(providers_file)
    except ValueError as exc:
        sys.stderr.write("bridge: " + str(exc) + "\n")
        return 2
    runner = Path(__file__).resolve().parents[2] / "runner.py"
    if not runner.is_file():
        sys.stderr.write("bridge: runner.py was not found beside the Cline host files\n")
        return 2
    if not forwarded:
        sys.stderr.write("bridge: missing runner subcommand (e.g. doctor, review, patch, repair)\n")
        return 2
    command = [
        sys.executable,
        str(runner),
        forwarded[0],
        "--control-plane-url",
        control_plane_url,
    ] + forwarded[1:]
    try:
        completed = subprocess.run(command, shell=False, check=False)
    except OSError as exc:
        sys.stderr.write("bridge: cannot start runner.py: " + str(exc) + "\n")
        return 2
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
