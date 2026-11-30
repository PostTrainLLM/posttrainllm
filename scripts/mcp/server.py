#!/usr/bin/env python3
"""Local, read-only MCP discovery for PostTrainLLM's tracked catalogs.

Run with: python3 scripts/mcp/server.py
Uses the tracked recipe, learning-path, and public experiment catalogues.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RECIPE_REGISTRY = ROOT / "docs/recipes/registry.json"
PATH_REGISTRY = ROOT / "docs/learn/path-registry.json"
EXPERIMENT_ARCHIVE = ROOT / "docs/attempts.json"
EXPERIMENTS_URL = "https://posttrainllm.com/experiments"
PROTOCOL_VERSION = "2026-07-28"
LEGACY_PROTOCOL_VERSION = "2025-11-25"
legacy_session = False
SERVER_INFO = {"name": "posttrainllm-local", "version": "1.1.0"}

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
    {
        "name": "list_experiments",
        "description": "Browse the public experiment archive by keyword, family, or outcome.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "maxLength": 160},
                "family": {"type": "string", "maxLength": 60},
                "status": {"type": "string", "maxLength": 60},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "default": 20,
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 10000,
                    "default": 0,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_experiment",
        "description": "Read the published evidence summary and lessons for one experiment.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"experiment_id": {"type": "string", "maxLength": 100}},
            "required": ["experiment_id"],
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


def _tool_error(message: str) -> dict[str, Any]:
    return {
        "resultType": "complete",
        "content": [{"type": "text", "text": message}],
        "isError": True,
    }


def _tool_success(result: dict[str, Any]) -> dict[str, Any]:
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return {
        "resultType": "complete",
        "content": [{"type": "text", "text": encoded}],
        "structuredContent": result,
    }


def _list_recipes(_: dict[str, Any]) -> dict[str, Any]:
    recipes = _registry(RECIPE_REGISTRY).get("recipes", [])
    items = [
        {
            "id": recipe.get("id"),
            "title": recipe.get("title"),
            "status": recipe.get("status"),
            "target": recipe.get("target"),
            "learning_path": recipe.get("learning_path"),
        }
        for recipe in recipes
        if isinstance(recipe, dict)
    ]
    return {"recipes": items}


def _get_recipe(args: dict[str, Any]) -> dict[str, Any]:
    item = _find(_registry(RECIPE_REGISTRY).get("recipes", []), args.get("recipe_id"))
    return {"recipe": item} if item is not None else _tool_error("Recipe not found.")


def _list_learning_paths(_: dict[str, Any]) -> dict[str, Any]:
    paths = _registry(PATH_REGISTRY).get("paths", [])
    items = [
        {
            "id": path.get("id"),
            "title": path.get("title"),
            "prerequisites": path.get("prerequisites"),
            "mastery_gate": path.get("mastery_gate"),
            "cli_commands": path.get("cli_commands"),
        }
        for path in paths
        if isinstance(path, dict)
    ]
    return {"paths": items}


def _get_learning_path(args: dict[str, Any]) -> dict[str, Any]:
    item = _find(_registry(PATH_REGISTRY).get("paths", []), args.get("path_id"))
    return (
        {"path": item} if item is not None else _tool_error("Learning path not found.")
    )


EXPERIMENT_INDEX_FIELDS = ("id", "name", "family", "status", "kind")
EXPERIMENT_DETAIL_FIELDS = (
    "evidence",
    "failure_reason",
    "failure_reason_confidence",
    "lesson",
    "next_action",
    "objective",
    "methods",
    "bases",
    "data_rows",
)


def _experiment_summary(attempt: dict[str, Any]) -> dict[str, Any]:
    return {
        **{field: attempt[field] for field in EXPERIMENT_INDEX_FIELDS},
        "public_url": f"{EXPERIMENTS_URL}/{attempt['id']}",
    }


def _list_experiments(args: dict[str, Any]) -> dict[str, Any]:
    query = args.get("query", "").strip().casefold()
    family = args.get("family", "").strip().casefold()
    status = args.get("status", "").strip().casefold()
    limit = args.get("limit", 20)
    offset = args.get("offset", 0)
    attempts = _registry(EXPERIMENT_ARCHIVE)["attempts"]
    matching = []
    for attempt in attempts:
        if family and attempt["family"].casefold() != family:
            continue
        if status and attempt["status"].casefold() != status:
            continue
        if query:
            searchable = " ".join(
                attempt.get(field, "")
                for field in (
                    "id",
                    "name",
                    "family",
                    "evidence",
                    "lesson",
                    "next_action",
                    "objective",
                )
            )
            searchable += " " + " ".join(attempt.get("methods", []))
            if query not in searchable.casefold():
                continue
        matching.append(attempt)
    return {
        "experiments": [
            _experiment_summary(attempt)
            for attempt in matching[offset : offset + limit]
        ],
        "families": sorted({attempt["family"] for attempt in attempts}),
        "statuses": sorted({attempt["status"] for attempt in attempts}),
        "total": len(matching),
        "next_offset": offset + limit if offset + limit < len(matching) else None,
    }


def _get_experiment(args: dict[str, Any]) -> dict[str, Any]:
    attempt = _find(
        _registry(EXPERIMENT_ARCHIVE)["attempts"], args.get("experiment_id")
    )
    if attempt is None:
        return _tool_error("Experiment not found.")
    record = _experiment_summary(attempt)
    record.update(
        {
            field: attempt[field]
            for field in EXPERIMENT_DETAIL_FIELDS
            if field in attempt
        }
    )
    return {"experiment": record}


TOOL_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in TOOLS}
TOOL_HANDLERS = {
    "list_recipes": _list_recipes,
    "get_recipe": _get_recipe,
    "list_learning_paths": _list_learning_paths,
    "get_learning_path": _get_learning_path,
    "list_experiments": _list_experiments,
    "get_experiment": _get_experiment,
}


def _tool_call(name: Any, arguments: Any) -> dict[str, Any]:
    if not isinstance(name, str) or name not in TOOL_SCHEMAS:
        return _tool_error("Unknown tool.")
    schema = TOOL_SCHEMAS[name]
    if not isinstance(arguments, dict) or not (
        set(schema.get("required", ()))
        <= arguments.keys()
        <= schema["properties"].keys()
    ):
        return _tool_error("Invalid tool arguments.")
    for field, value in arguments.items():
        rule = schema["properties"][field]
        if rule["type"] == "string" and (
            not isinstance(value, str) or len(value) > rule.get("maxLength", 100)
        ):
            return _tool_error(f"Invalid value for {field}.")
        if rule["type"] == "integer" and (
            type(value) is not int or not rule["minimum"] <= value <= rule["maximum"]
        ):
            return _tool_error(f"Invalid value for {field}.")
    result = TOOL_HANDLERS[name](arguments)
    return result if result.get("isError") else _tool_success(result)


def _error_response(
    request_id: Any, code: int, message: str, data: Any = None
) -> dict[str, Any]:
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def _initialize(request_id: Any, params: Any) -> dict[str, Any]:
    global legacy_session
    params = params if isinstance(params, dict) else {}
    requested = params.get("protocolVersion", LEGACY_PROTOCOL_VERSION)
    if requested != LEGACY_PROTOCOL_VERSION:
        return _error_response(
            request_id,
            -32602,
            "Legacy protocol version not supported",
            {
                "supported": [PROTOCOL_VERSION, LEGACY_PROTOCOL_VERSION],
                "requested": requested,
            },
        )
    legacy_session = True
    result = {
        "protocolVersion": LEGACY_PROTOCOL_VERSION,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": SERVER_INFO,
        "instructions": "Read-only discovery of tracked recipe and learning-path catalogs. No training, filesystem search, or artifact access.",
    }
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _modern_metadata_error(request_id: Any, metadata: Any) -> dict[str, Any] | None:
    metadata = metadata if isinstance(metadata, dict) else {}
    requested = metadata.get("io.modelcontextprotocol/protocolVersion")
    if requested != PROTOCOL_VERSION:
        return _error_response(
            request_id,
            -32022,
            "Unsupported protocol version",
            {"supported": [PROTOCOL_VERSION], "requested": requested},
        )
    if not isinstance(metadata.get("io.modelcontextprotocol/clientCapabilities"), dict):
        return _error_response(
            request_id, -32602, "Missing client capabilities metadata"
        )
    return None


def _discover(request_id: Any) -> dict[str, Any]:
    result = {
        "protocolVersions": [PROTOCOL_VERSION],
        "capabilities": {"tools": {}},
        "instructions": "Read-only discovery of tracked recipe and learning-path catalogs. No training, filesystem search, or artifact access.",
    }
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": result,
        "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_INFO},
    }


def _tool_list(_: Any) -> dict[str, Any]:
    return {"resultType": "complete", "tools": TOOLS}


def _tool_dispatch(params: Any) -> dict[str, Any]:
    params = params if isinstance(params, dict) else {}
    return _tool_call(params.get("name"), params.get("arguments", {}))


def _ping(_: Any) -> dict[str, Any]:
    return {}


METHOD_HANDLERS = {
    "ping": _ping,
    "tools/list": _tool_list,
    "tools/call": _tool_dispatch,
}


def _method_result(request_id: Any, method: str, params: Any) -> dict[str, Any]:
    if method == "server/discover":
        return _discover(request_id)
    handler = METHOD_HANDLERS.get(method)
    if handler is None:
        return _error_response(request_id, -32601, "Method not found")
    response = {"jsonrpc": "2.0", "id": request_id, "result": handler(params)}
    if not legacy_session:
        response["_meta"] = {"io.modelcontextprotocol/serverInfo": SERVER_INFO}
    return response


def _handle(message: Any) -> dict[str, Any] | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return None
    method = message.get("method")
    request_id = message.get("id")
    if method is None or request_id is None:
        return None
    if method == "initialize":
        return _initialize(request_id, message.get("params"))
    if not legacy_session:
        error = _modern_metadata_error(request_id, message.get("_meta"))
        if error is not None:
            return error
    return _method_result(request_id, method, message.get("params"))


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
