from __future__ import annotations

import json
import os
import re
import selectors
import signal
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

TOOL_NAME = "check_model_compatibility"
MAX_OUTPUT_BYTES = 96_000
TIMEOUT_SECONDS = 60
HUB_HOSTS = {"huggingface.co", "www.huggingface.co", "hf.co"}
REPO_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}")
PATH_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. @+-]{0,127}")
VERDICTS = {
    "expected_to_work",
    "changes_required",
    "unsupported_on_checked_path",
    "unknown",
}
OVERRIDES = {
    "chip": "--chip",
    "ram_gb": "--ram-gb",
    "disk_gb": "--disk-gb",
    "macos": "--macos",
}
PROBE_PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
TOOL = {
    "name": TOOL_NAME,
    "description": (
        "Run PostTrainLLM’s native model compatibility check against public Hugging Face "
        "metadata and this Mac, or caller-supplied Mac specs. Reports separately on "
        "inspection, download eligibility, loading, inference, tuning and agentic use. "
        "The check reads metadata and optional tensor headers. It does not fetch weights "
        "or execute models."
    ),
    "annotations": {"readOnlyHint": True, "openWorldHint": True},
    "inputSchema": {
        "type": "object",
        "properties": {
            "model": {"type": "string", "maxLength": 512},
            "chip": {"type": "string", "maxLength": 64},
            "ram_gb": {"type": "integer", "minimum": 1, "maximum": 65_536},
            "disk_gb": {"type": "integer", "minimum": 1, "maximum": 65_536},
            "macos": {"type": "string", "maxLength": 32},
        },
        "required": ["model"],
        "additionalProperties": False,
    },
}


class CheckError(ValueError):
    """A bounded diagnostic that can be returned to the MCP caller."""


def _reference_segments(raw: str) -> list[str]:
    if any(ord(char) < 33 or ord(char) > 126 for char in raw):
        raise CheckError("Invalid model reference.")
    parsed = urlsplit(raw)
    if parsed.scheme or parsed.netloc:
        if (
            parsed.scheme != "https"
            or parsed.netloc not in HUB_HOSTS
            or parsed.query
            or parsed.fragment
        ):
            raise CheckError(
                "Use an HTTPS Hugging Face model URL without query or fragment."
            )
        return parsed.path.removeprefix("/").removesuffix("/").split("/")
    segments = raw.split("/")
    if len(segments) != 2:
        raise CheckError("Use an owner/repository model ID.")
    return segments


def _target_model(raw: str) -> tuple[str, str]:
    segments = _reference_segments(raw)
    if len(segments) < 2 or not all(
        REPO_SEGMENT.fullmatch(part) for part in segments[:2]
    ):
        raise CheckError("Invalid model ID.")
    model_id = "/".join(segments[:2])
    if len(segments) == 2:
        return raw, model_id
    kind, *suffix = segments[2:]
    if not (
        (kind == "tree" and len(suffix) == 1)
        or (kind in {"blob", "resolve"} and len(suffix) >= 2)
    ) or not all(PATH_SEGMENT.fullmatch(unquote(part)) for part in suffix):
        raise CheckError("Use a valid Hugging Face revision or file URL.")
    return raw, model_id


def _override_arguments(arguments: dict[str, Any]) -> list[str]:
    result = []
    for key, flag in OVERRIDES.items():
        if key not in arguments:
            continue
        value = arguments[key]
        if isinstance(value, str) and (
            not value.strip()
            or value.startswith("-")
            or any(ord(char) < 32 or ord(char) > 126 for char in value)
        ):
            raise CheckError("Invalid manual environment value.")
        result.extend([flag, str(value)])
    return result


def _read_report(command: list[str], cwd: Path) -> dict[str, Any]:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    with subprocess.Popen(
        command,
        cwd=cwd,
        env={"PATH": PROBE_PATH, "LANG": "en_US.UTF-8"},
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        assert process.stdout is not None
        output = bytearray()
        try:
            with selectors.DefaultSelector() as readable:
                readable.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not readable.select(remaining):
                        raise CheckError("Native model compatibility check timed out.")
                    block = os.read(process.stdout.fileno(), 8192)
                    if not block:
                        break
                    output.extend(block)
                    if len(output) > MAX_OUTPUT_BYTES:
                        raise CheckError(
                            "Native model compatibility report exceeded its output limit."
                        )
            if process.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                raise CheckError("Native model compatibility check failed.")
            return json.loads(output)
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()


def _fields(value: dict[str, Any], keys: str) -> dict[str, Any]:
    return {key: value[key] for key in keys.split() if key in value}


def _public_report(report: Any, model_id: str, source: str) -> dict[str, Any]:
    if (
        not isinstance(report, dict)
        or report.get("schema_version") != 2
        or not isinstance(report.get("verdict"), str)
        or report["verdict"] not in VERDICTS
        or not isinstance(report.get("model"), dict)
        or not isinstance(report.get("environment"), dict)
        or str(report["model"].get("id", "")).casefold() != model_id.casefold()
        or report["environment"].get("source") != source
        or not isinstance(report.get("operations"), list)
        or not isinstance(report.get("execution_stages"), list)
    ):
        raise CheckError("Installed checker returned an incompatible report.")
    result = _fields(
        report,
        "schema_version checked_at verdict verdict_summary checked_path other_paths required_changes "
        "next_actions limitations operations execution_stages",
    )
    result["model"] = _fields(
        report["model"],
        "id revision resolved_revision file_path task library architectures formats selected_variant gated",
    )
    environment = report["environment"]
    result["environment"] = _fields(
        environment, "chip arch ram_bytes free_disk_bytes macos_version source"
    )
    result["environment"]["runtimes"] = [
        _fields(probe, "name found version")
        for probe in environment.get("runtimes", [])
        if isinstance(probe, dict)
    ]
    return result


def check(cli: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    model, model_id = _target_model(arguments["model"])
    overrides = _override_arguments(arguments)
    report = _read_report(
        [str(cli), "model-check", model, "--json", *overrides], cli.parent
    )
    return _public_report(report, model_id, "manual" if overrides else "detected")
