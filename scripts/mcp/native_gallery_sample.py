"""Run one bounded sample using an explicitly configured local PostTrainLLM CLI."""

from __future__ import annotations

import json
import re
import socket
import tempfile
from pathlib import Path
from typing import Any

import native_cli

MAX_MODEL_BYTES = 24_000_000
MAX_PROMPT_BYTES = 512
MAX_TOKENS = 64
MODEL_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

TOOL = {
    "name": "sample_gallery_model",
    "description": (
        "Generate a short continuation locally with a bundled PostTrainLLM gallery model. "
        "Choose a bundled .bin entry with fileBytes up to 24000000 and no URL from "
        "browse_gallery_catalog. The catalog-only flagship-huge is unavailable. "
        "The prompt enters the trusted native "
        "sampler through standard input."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "model_id": {"type": "string", "maxLength": 64},
            "prompt": {"type": "string", "maxLength": MAX_PROMPT_BYTES},
            "max_tokens": {"type": "integer", "minimum": 1, "maximum": MAX_TOKENS},
        },
        "required": ["model_id", "prompt"],
        "additionalProperties": False,
    },
    "annotations": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "openWorldHint": False,
    },
}


class SampleError(ValueError):
    """Fixed diagnostic for a rejected gallery sample."""


def parse_request(arguments: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    model_id = arguments["model_id"]
    if not MODEL_ID.fullmatch(model_id):
        raise SampleError("Invalid gallery model ID.")
    prompt = arguments["prompt"]
    if not prompt or len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
        raise SampleError("The prompt must contain between 1 and 512 UTF-8 bytes.")
    return model_id, {"prompt": prompt, "max_tokens": arguments.get("max_tokens", 32)}


def sample(
    cli: Path, filename: str, model_bytes: bytes, request: dict[str, Any]
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="posttrainllm-sample-") as tmp:
        root = Path(tmp)
        model = root / filename
        model.write_bytes(model_bytes)
        payload = json.dumps(request, ensure_ascii=False).encode("utf-8")
        sender, receiver = socket.socketpair()
        with sender, receiver, receiver.makefile("rb") as prompt:
            sender.settimeout(1)
            sender.sendall(payload)
            sender.shutdown(socket.SHUT_WR)
            reply = native_cli.run(
                [str(cli), "sample", str(model), "--json-stdin", "--temperature", "0"],
                root,
                label="Native gallery sample",
                timeout_seconds=20,
                max_output_bytes=8192,
                stdin=prompt,
            )
    response = json.loads(reply)
    if (
        not isinstance(response, dict)
        or not isinstance(response.get("text"), str)
        or type(response.get("generated_tokens")) is not int
        or not 0 <= response["generated_tokens"] <= request["max_tokens"]
    ):
        raise SampleError("The native sampler returned an invalid result.")
    return {"text": response["text"], "generated_tokens": response["generated_tokens"]}
