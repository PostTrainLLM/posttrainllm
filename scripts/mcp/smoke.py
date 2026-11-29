#!/usr/bin/env python3
"""Bounded end-to-end stdio protocol smoke for the local PostTrainLLM MCP."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "scripts/mcp/server.py"


def main() -> int:
    meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "smoke", "version": "1"},
    }
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "_meta": meta},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "_meta": meta},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "list_recipes"},
            "_meta": meta,
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "get_recipe", "arguments": {"recipe_id": "lora"}},
            "_meta": meta,
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "list_learning_paths", "arguments": {}},
            "_meta": meta,
        },
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "get_learning_path",
                "arguments": {"path_id": "runtime-and-agents"},
            },
            "_meta": meta,
        },
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "get_recipe", "arguments": {"recipe_id": "../../runs"}},
            "_meta": meta,
        },
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {"name": "list_recipes", "arguments": {"path": "../../runs"}},
            "_meta": meta,
        },
    ]
    proc = subprocess.run(
        [sys.executable, str(SERVER)],
        input="".join(json.dumps(r) + "\n" for r in requests),
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
        timeout=5,
    )
    assert not proc.stderr, proc.stderr
    responses = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in responses] == [1, 2, 3, 4, 5, 6, 7, 8], responses
    assert responses[0]["result"]["protocolVersions"] == ["2026-07-28"]
    assert (
        responses[0]["_meta"]["io.modelcontextprotocol/serverInfo"]["name"]
        == "posttrainllm-local"
    )
    names = {tool["name"] for tool in responses[1]["result"]["tools"]}
    assert names == {
        "list_recipes",
        "get_recipe",
        "list_learning_paths",
        "get_learning_path",
    }
    recipes = responses[2]["result"]["structuredContent"]["recipes"]
    assert len(recipes) == 18 and any(r["id"] == "lora" for r in recipes)
    assert responses[3]["result"]["structuredContent"]["recipe"]["id"] == "lora"
    paths = responses[4]["result"]["structuredContent"]["paths"]
    assert len(paths) == 9
    assert (
        responses[5]["result"]["structuredContent"]["path"]["id"]
        == "runtime-and-agents"
    )
    assert responses[6]["result"]["isError"] is True
    assert responses[7]["result"]["isError"] is True
    legacy = subprocess.run(
        [sys.executable, str(SERVER)],
        input=json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "smoke", "version": "1"},
                },
            }
        )
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        + "\n",
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
        timeout=5,
    )
    legacy_responses = [json.loads(line) for line in legacy.stdout.splitlines()]
    assert legacy_responses[0]["result"]["protocolVersion"] == "2025-11-25"
    assert len(legacy_responses[1]["result"]["tools"]) == 4
    print(
        "MCP stdio smoke passed: modern discovery, tools/list, 4 catalog calls, invalid input rejection, legacy fallback"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
