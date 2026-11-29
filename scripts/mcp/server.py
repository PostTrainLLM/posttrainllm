#!/usr/bin/env python3
"""Local, read-only MCP discovery for PostTrainLLM's tracked catalogs.

Run with: python3 scripts/mcp/server.py
Only the recipe and learning-path registries are read; no runs, datasets,
artifacts, environment files, or credentials are accessed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RECIPE_REGISTRY = ROOT / "docs/recipes/registry.json"
PATH_REGISTRY = ROOT / "docs/learn/path-registry.json"
PROTOCOL_VERSION = "2026-07-28"
LEGACY_PROTOCOL_VERSION = "2025-11-25"
legacy_session = False
SERVER_INFO = {"name": "posttrainllm-local", "version": "1.0.0"}

TOOLS = [
    {
        "name": "list_recipes",
        "description": "List retained PostTrainLLM recipes and their dispositions. Does not start or authorize an experiment.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_recipe",
        "description": "Read one retained recipe by its catalog ID.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "recipe_id": {
                    "type": "string",
                    "description": "An ID returned by list_recipes.",
                }
            },
            "required": ["recipe_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_learning_paths",
        "description": "List the curated learning paths and their prerequisites.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_learning_path",
        "description": "Read one curated learning path by its catalog ID.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "path_id": {
                    "type": "string",
                    "description": "An ID returned by list_learning_paths.",
                }
            },
            "required": ["path_id"],
            "additionalProperties": False,
        },
    },
]


def _registry(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as source:
        value = json.load(source)
    if not isinstance(value, dict):
        raise ValueError("Catalog root must be an object")
    return value


def _find(items: Any, wanted: Any) -> dict[str, Any] | None:
    if not isinstance(wanted, str) or not wanted or len(wanted) > 100:
        return None
    if not isinstance(items, list):
        raise ValueError("Catalog collection must be an array")
    return next(
        (item for item in items if isinstance(item, dict) and item.get("id") == wanted),
        None,
    )


def _tool_call(name: Any, arguments: Any) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    expected = {
        "list_recipes": set(),
        "get_recipe": {"recipe_id"},
        "list_learning_paths": set(),
        "get_learning_path": {"path_id"},
    }
    if not isinstance(name, str) or name not in expected:
        return {
            "resultType": "complete",
            "content": [{"type": "text", "text": "Unknown tool."}],
            "isError": True,
        }
    if not isinstance(arguments, dict) or set(args) != expected[name]:
        return {
            "resultType": "complete",
            "content": [{"type": "text", "text": "Invalid tool arguments."}],
            "isError": True,
        }
    if name == "list_recipes":
        recipes = _registry(RECIPE_REGISTRY).get("recipes", [])
        items = [
            {
                "id": r.get("id"),
                "title": r.get("title"),
                "status": r.get("status"),
                "target": r.get("target"),
                "learning_path": r.get("learning_path"),
            }
            for r in recipes
            if isinstance(r, dict)
        ]
        result = {"recipes": items}
    elif name == "get_recipe":
        item = _find(
            _registry(RECIPE_REGISTRY).get("recipes", []), args.get("recipe_id")
        )
        if item is None:
            return {
                "content": [{"type": "text", "text": "Recipe not found."}],
                "isError": True,
            }
        result = {"recipe": item}
    elif name == "list_learning_paths":
        paths = _registry(PATH_REGISTRY).get("paths", [])
        items = [
            {
                "id": p.get("id"),
                "title": p.get("title"),
                "prerequisites": p.get("prerequisites"),
                "mastery_gate": p.get("mastery_gate"),
                "cli_commands": p.get("cli_commands"),
            }
            for p in paths
            if isinstance(p, dict)
        ]
        result = {"paths": items}
    elif name == "get_learning_path":
        item = _find(_registry(PATH_REGISTRY).get("paths", []), args.get("path_id"))
        if item is None:
            return {
                "content": [{"type": "text", "text": "Learning path not found."}],
                "isError": True,
            }
        result = {"path": item}
    else:  # guarded by the name check above
        return {
            "resultType": "complete",
            "content": [{"type": "text", "text": "Unknown tool."}],
            "isError": True,
        }
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return {
        "resultType": "complete",
        "content": [{"type": "text", "text": encoded}],
        "structuredContent": result,
    }


def _handle(message: Any) -> dict[str, Any] | None:
    global legacy_session
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return None
    method = message.get("method")
    request_id = message.get("id")
    if method is None:
        return None
    if request_id is None:
        return None  # notification
    metadata = message.get("_meta", {})
    if method == "initialize":
        params = message.get("params", {})
        requested = params.get("protocolVersion", LEGACY_PROTOCOL_VERSION)
        if requested != LEGACY_PROTOCOL_VERSION:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32602,
                    "message": "Legacy protocol version not supported",
                    "data": {
                        "supported": [PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION],
                        "requested": requested,
                    },
                },
            }
        legacy_session = True
        result = {
            "protocolVersion": LEGACY_PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": "Read-only discovery of tracked recipe and learning-path catalogs. No training, filesystem search, or artifact access.",
        }
        response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        return response
    if not legacy_session:
        requested = (
            metadata.get("io.modelcontextprotocol/protocolVersion")
            if isinstance(metadata, dict)
            else None
        )
        if requested != PROTOCOL_VERSION:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32022,
                    "message": "Unsupported protocol version",
                    "data": {"supported": [PROTOCOL_VERSION], "requested": requested},
                },
            }
        if not isinstance(
            metadata.get("io.modelcontextprotocol/clientCapabilities"), dict
        ):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32602,
                    "message": "Missing client capabilities metadata",
                },
            }
    if method == "server/discover":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersions": [PROTOCOL_VERSION],
                "capabilities": {"tools": {}},
                "instructions": "Read-only discovery of tracked recipe and learning-path catalogs. No training, filesystem search, or artifact access.",
            },
            "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_INFO},
        }
    if method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"resultType": "complete", "tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params", {})
        result = _tool_call(params.get("name"), params.get("arguments", {}))
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": "Method not found"},
        }
    response = {"jsonrpc": "2.0", "id": request_id, "result": result}
    if not legacy_session:
        response["_meta"] = {"io.modelcontextprotocol/serverInfo": SERVER_INFO}
    return response


def main() -> int:
    for line in sys.stdin:
        request: Any = None
        try:
            request = json.loads(line)
            response = _handle(request)
            if response is not None:
                sys.stdout.write(
                    json.dumps(response, ensure_ascii=False, separators=(",", ":"))
                    + "\n"
                )
                sys.stdout.flush()
        except (
            Exception
        ) as exc:  # protocol errors stay on stdout; details remain bounded
            request_id = request.get("id") if isinstance(request, dict) else None
            if request_id is not None:
                response = {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32603,
                        "message": f"Catalog read failed: {type(exc).__name__}",
                    },
                }
                sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
                sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
