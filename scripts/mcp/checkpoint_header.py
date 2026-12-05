"""Project browser TGPT checkpoint headers without opening or decoding weights."""

from __future__ import annotations

import base64
import binascii
import json
import os
import select
import struct
import subprocess
import time
from pathlib import Path
from typing import Any

PREFIX_SIZE = 12
MAX_HEADER_BYTES = 1_000_000
MAX_PREFIX_BASE64 = 4 * ((PREFIX_SIZE + MAX_HEADER_BYTES + 2) // 3)
# The browser samples up to 512 points, then may append the final step.
MAX_HISTORY_POINTS = 513
MAX_SAFE_INTEGER = (1 << 53) - 1
CONFIG_DIMENSIONS = ("ctx", "layers", "heads", "dModel", "dMlp", "batchSize")
CONFIG_COUNTS = ("maxSteps", "evalEvery", "seed")
CONFIG_NUMBERS = ("learningRate", "gradClip")


def prefix_details(prefix: bytes) -> tuple[int, int]:
    if len(prefix) < PREFIX_SIZE:
        raise ValueError("Incomplete TGPT prefix.")
    magic, version, count = struct.unpack_from("<4sII", prefix)
    if magic != b"TGPT" or version not in (1, 2):
        raise ValueError("Use a TGPT version 1 or 2 checkpoint.")
    if not 1 <= count <= MAX_HEADER_BYTES:
        raise ValueError("Checkpoint header exceeds the 1 MB inspection limit.")
    return version, count


def decode_prefix_base64(value: str) -> bytes:
    if len(value) > MAX_PREFIX_BASE64:
        raise ValueError("Checkpoint header exceeds the 1 MB inspection limit.")
    try:
        encoded = value.encode("ascii")
        decoded = base64.b64decode(encoded, validate=True)
    except (UnicodeEncodeError, binascii.Error):
        raise ValueError(
            "Use standard base64 for the TGPT prefix and header."
        ) from None
    if base64.b64encode(decoded) != encoded:
        raise ValueError("Use standard base64 for the TGPT prefix and header.")
    return decoded


def _read_exact(fd: int, count: int, deadline: float) -> bytes:
    result = bytearray()
    while len(result) < count:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            raise ValueError("Timed out reading the tracked checkpoint header.")
        part = os.read(fd, min(count - len(result), 65536))
        if not part:
            raise ValueError("Incomplete tracked checkpoint header.")
        result.extend(part)
    return bytes(result)


def tracked_prefix(root: Path, object_id: str, file_bytes: int) -> bytes:
    command = [
        "git",
        "--no-replace-objects",
        "-C",
        str(root),
        "cat-file",
        "blob",
        object_id,
    ]
    with subprocess.Popen(
        command,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            fd = process.stdout.fileno()
            deadline = time.monotonic() + 5
            prefix = _read_exact(fd, PREFIX_SIZE, deadline)
            _, header_length = prefix_details(prefix)
            if PREFIX_SIZE + header_length >= file_bytes:
                raise ValueError("The tracked checkpoint has no state payload.")
            return prefix + _read_exact(fd, header_length, deadline)
        finally:
            # Reading stops before the state, even for a very large tracked blob.
            if process.poll() is None:
                process.kill()


def _integer(value: Any, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= MAX_SAFE_INTEGER:
        raise ValueError("Checkpoint contains an invalid integer field.")
    return value


def _number(value: Any) -> float:
    if type(value) not in (float, int) or not 0 <= value <= MAX_SAFE_INTEGER:
        raise ValueError("Checkpoint contains an invalid numeric field.")
    return value


def _configuration(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("backend") not in ("wasm", "webgpu"):
        raise ValueError("Checkpoint has no valid Playground configuration.")
    config = {"backend": value["backend"]}
    for key in CONFIG_DIMENSIONS:
        config[key] = _integer(value.get(key), 1)
    if config["dModel"] % config["heads"]:
        raise ValueError("Checkpoint width does not divide evenly into its heads.")
    for key in CONFIG_COUNTS:
        if key in value:
            config[key] = _integer(value[key])
    for key in CONFIG_NUMBERS:
        if key in value:
            config[key] = _number(value[key])
    return config


def _loss_point(record: Any) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise ValueError("Checkpoint has an invalid loss point.")
    val = record.get("val")
    return {
        "step": _integer(record.get("step")),
        "train": _number(record.get("train")),
        "val": None if val is None else _number(val),
    }


def _training(header: dict[str, Any]) -> dict[str, Any]:
    history = header.get("lossHistory", [])
    if not isinstance(history, list) or len(history) > MAX_HISTORY_POINTS:
        raise ValueError(
            "Checkpoint loss history exceeds the 513-point inspection limit."
        )
    points = [_loss_point(point) for point in history]
    for former, latter in zip(points, points[1:]):
        if former["step"] >= latter["step"]:
            raise ValueError("Checkpoint loss steps are not increasing.")
    best = min(
        (point for point in points if point["val"] is not None),
        key=lambda point: point["val"],
        default=None,
    )
    final = header.get("finalLoss")
    return {
        "final_loss": None if final is None else _loss_point(final),
        "history": points,
        "best_validation": None
        if best is None
        else {"step": best["step"], "loss": best["val"]},
    }


def _bad_json_constant(_: str) -> Any:
    raise ValueError("Checkpoint header is not valid JSON.")


def inspect_prefix(prefix: bytes, *, file_bytes: int | None = None) -> dict[str, Any]:
    version, length = prefix_details(prefix)
    if len(prefix) != PREFIX_SIZE + length:
        raise ValueError(
            "Supply the complete TGPT prefix and JSON header, without state bytes."
        )
    try:
        header = json.loads(
            prefix[PREFIX_SIZE:].decode("utf-8"), parse_constant=_bad_json_constant
        )
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("Checkpoint header is not valid UTF-8 JSON.") from None
    if (
        not isinstance(header, dict)
        or _integer(header.get("version", version), 1) != version
    ):
        raise ValueError("Checkpoint header version does not match its prefix.")
    dtype = header.get("weightDtype")
    optimizer = header.get("includesOptimizerState")
    if dtype not in (None, "fp16", "fp32", "int4") or (
        optimizer is not None and type(optimizer) is not bool
    ):
        raise ValueError("Checkpoint has an invalid storage format declaration.")
    declared = header.get("stateByteLength")
    if declared is not None:
        declared = _integer(declared, 1)
        if file_bytes is not None and declared != file_bytes - len(prefix):
            raise ValueError(
                "Tracked checkpoint size differs from its header declaration."
            )
    return {
        "format": {
            "magic": "TGPT",
            "version": version,
            "weight_dtype": dtype,
            "includes_optimizer_state": optimizer,
            "declared_state_bytes": declared,
        },
        "configuration": _configuration(header.get("config")),
        "training": _training(header),
        "weights_validated": False,
    }
