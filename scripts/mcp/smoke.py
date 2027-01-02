#!/usr/bin/env python3
"""Bounded end-to-end stdio protocol smoke for the local PostTrainLLM MCP."""

import base64
import hashlib
import json
import math
import runpy
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "scripts/mcp/server.py"
FACTORY_OPT_IN = "--local-factory-status"


def _copy_server(server: Path) -> None:
    server.write_bytes(SERVER.read_bytes())
    for name in ("checkpoint_header.py", "benchmark_replay.py"):
        (server.parent / name).write_bytes((SERVER.parent / name).read_bytes())


def _modern_requests() -> list[dict[str, object]]:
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
    archive_calls = [
        ("list_experiments", {"limit": 1}),
        ("list_experiments", {"limit": 1, "offset": 1}),
        (
            "list_experiments",
            {"query": "Needle2", "family": "tool-calling", "status": "failed"},
        ),
        ("get_experiment", {"experiment_id": "needle2-base-public-gate"}),
        ("get_experiment", {"experiment_id": "../../runs"}),
        ("list_experiments", {"limit": True}),
    ]
    for request_id, (name, arguments) in enumerate(archive_calls, start=9):
        requests.append(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
                "_meta": meta,
            }
        )
    return requests


def _run_server(
    requests: list[dict[str, object]], server: Path = SERVER, *server_args: str
) -> list[dict[str, object]]:
    payload = "".join(json.dumps(request) + "\n" for request in requests)
    proc = subprocess.run(
        [sys.executable, str(server), *server_args],
        input=payload,
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
        timeout=5,
    )
    assert not proc.stderr, proc.stderr
    return [json.loads(line) for line in proc.stdout.splitlines()]


DEFAULT_TOOL_COUNT = 6


def _check_modern() -> None:
    responses = _run_server(_modern_requests())
    assert [r["id"] for r in responses] == list(range(1, 15)), responses
    assert responses[0]["result"]["protocolVersions"] == ["2026-07-28"]
    assert (
        responses[0]["_meta"]["io.modelcontextprotocol/serverInfo"]["name"]
        == "posttrainllm-local"
    )
    import server

    tools = responses[1]["result"]["tools"]
    assert len(tools) == DEFAULT_TOOL_COUNT
    assert {tool["name"] for tool in tools} == set(server.TOOL_VIEWS) - {"read_factory"}
    names = set()
    for tool in tools:
        schema = tool["inputSchema"]
        assert schema["minProperties"] == schema["maxProperties"] == 1
        assert schema["additionalProperties"] is False
        for key, nested in schema["properties"].items():
            name = server.TOOL_VIEWS[tool["name"]][1][key]
            assert name not in names
            names.add(name)
            assert nested == {
                **server.TOOL_SCHEMAS[name],
                "description": nested["description"],
            }
            assert server.TOOL_HANDLERS[name]
            assert server._tool_dispatch(
                {"name": tool["name"], "arguments": {key: {"invalid_key": True}}}
            ) == server._tool_call(name, {"invalid_key": True})
    assert names == {
        "list_recipes",
        "get_recipe",
        "list_learning_paths",
        "get_learning_path",
        "browse_learning_sessions",
        "list_experiments",
        "get_experiment",
        "read_experiment_evidence",
        "browse_studies",
        "browse_learning_artifacts",
        "browse_benchmarks",
        "inspect_benchmark_replay",
        "browse_saved_evaluations",
        "browse_gallery_catalog",
        "inspect_playground_checkpoint",
        "browse_playground_training_presets",
        "estimate_playground_training",
        "prepare_playground_config_link",
        "prepare_kitchen_data",
        "browse_gallery_leaderboard",
        "browse_public_artifacts",
        "browse_inspirations",
        "get_mac_release",
        "browse_report_cards",
        "summarize_training_log",
        "compare_training_logs",
        "summarize_inference_trace",
        "summarize_sae_timeline",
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
    first_page, second_page, filtered, detail = (
        item["result"]["structuredContent"] for item in responses[8:12]
    )
    assert len(first_page["experiments"]) == len(second_page["experiments"]) == 1
    assert first_page["total"] == second_page["total"] >= 2
    assert first_page["next_offset"] == 1
    assert first_page["experiments"][0]["id"] != second_page["experiments"][0]["id"]
    assert all(item["status"] == "failed" for item in filtered["experiments"])
    assert any(
        item["id"] == "needle2-base-public-gate" for item in filtered["experiments"]
    )
    experiment = detail["experiment"]
    assert (
        experiment["public_url"]
        == "https://posttrainllm.com/experiments/needle2-base-public-gate"
    )
    assert experiment["evidence"] and experiment["lesson"]
    assert "source" not in experiment and "evidence_sources" not in experiment
    assert responses[12]["result"]["isError"] is True
    assert responses[13]["result"]["isError"] is True


def _check_grouped_calls() -> None:
    meta = _modern_requests()[0]["_meta"]
    calls = [
        ("explore_learning", {"recipes": {}}),
        ("list_recipes", {}),
        ("explore_learning", {"recipes": {}, "path": {}}),
        ("explore_learning", {}),
        ("explore_learning", {"recipes": []}),
        ("explore_learning", {"run": {}}),
        ("read_factory", {}),
        ("read_factory", {"runs": {}}),
        ("read_factory", {"run": {"run_id": "disabled"}}),
    ]
    replies = _run_server(
        [
            {
                "jsonrpc": "2.0",
                "id": i,
                "method": "tools/call",
                "_meta": meta,
                "params": {"name": name, "arguments": args},
            }
            for i, (name, args) in enumerate(calls, 1)
        ]
    )
    assert len(replies) == len(calls)
    assert replies[0]["result"] == replies[1]["result"]
    assert replies[0]["result"]["structuredContent"]["recipes"]
    assert all(r["result"]["isError"] for r in replies[2:])
    assert replies[5]["result"]["content"][0]["text"] == "Unknown option."
    for reply in replies[6:]:
        assert reply["result"]["content"][0]["text"] == "Unknown tool."


def _check_current_protocol_envelope() -> None:
    meta = _modern_requests()[0]["_meta"]
    bad_meta = {**meta, "io.modelcontextprotocol/protocolVersion": "1900-01-01"}
    calls = [
        ("server/discover", {"_meta": meta}),
        ("tools/list", {"_meta": meta}),
        ("tools/call", {"_meta": meta, "name": "list_recipes"}),
        ("server/discover", {"_meta": bad_meta}),
    ]
    discover, listing, recipes, unsupported = _run_server(
        [
            {"jsonrpc": "2.0", "id": index, "method": method, "params": params}
            for index, (method, params) in enumerate(calls, start=1)
        ]
    )
    result = discover["result"]
    assert result["resultType"] == "complete"
    assert result["supportedVersions"] == ["2026-07-28"]
    assert result["ttlMs"] == 0 and result["cacheScope"] == "private"
    assert listing["result"]["ttlMs"] == 0
    assert listing["result"]["cacheScope"] == "private"
    assert (
        result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"]
        == "posttrainllm-local"
    )
    assert "explore_evaluations" in {
        tool["name"] for tool in listing["result"]["tools"]
    }
    assert len(recipes["result"]["structuredContent"]["recipes"]) == 18
    assert "io.modelcontextprotocol/serverInfo" in recipes["result"]["_meta"]
    assert unsupported["error"]["code"] == -32022


def _check_training_log_comparison() -> None:
    first = "\n".join(
        [
            '{"type":"meta","name":"PRIVATE-RUN-NAME"}',
            '{"type":"step","step":1,"loss":3.0,"lr":0.02,"step_per_s":20,"spike":true}',
            '{"type":"step","step":3,"loss":2.0,"lr":0.01,"step_per_s":22}',
            '{"type":"step","step":3,"loss":0.0,"lr":0.0,"step_per_s":23}',
            '{"type":"val","step":3,"val_loss":0.5}',
            '{"type":"done","step":3}',
        ]
    )
    second = "\n".join(
        [
            '{"type":"step","step":2,"loss":2.5,"lr":0.02,"step_per_s":15}',
            '{"type":"step","step":3,"loss":1.0,"lr":0.01,"step_per_s":18}',
            '{"type":"val","step":4,"val_loss":0.25}',
            "malformed training log line",
        ]
    )
    third = '{"type":"meta","note":"PRIVATE-NOTE"}'
    logs = [first, second]
    tool = "compare_training_logs"
    meta = _modern_requests()[0]["_meta"]
    arguments = [
        {"logs": logs, "limit": 2},
        {"logs": logs, "offset": 2},
        {"logs": logs, "metric": "validation_loss"},
        {"logs": [*logs, third], "metric": "learning_rate"},
        {"logs": logs, "metric": "step_rate"},
        {"logs": [third, third]},
        {"logs": [""]},
        {"logs": [first] * 9},
        {"logs": [first, 2]},
        {"logs": [first, second], "metric": "private"},
        {"logs": [first, second], "path": "/private/data.jsonl"},
        {"logs": ["é" * 80_000, "é" * 80_000]},
    ]
    results = [
        reply["result"]
        for reply in _call_snapshot_tools(
            SERVER, meta, [(tool, args) for args in arguments]
        )
    ]
    page, tail, validation, rate, speed, empty = (
        result["structuredContent"] for result in results[:6]
    )
    assert page["rows"] == [
        {"step": 1, "values": [3.0, None], "spike_runs": [1]},
        {"step": 2, "values": [None, 2.5], "spike_runs": []},
    ]
    assert page["metric"] == "loss" and page["next_offset"] == 2
    assert page["total_steps"] == 3 and page["shared_steps"] == 1
    assert [run["status"] for run in page["runs"]] == ["completed", "in_progress"]
    assert tail["next_offset"] is None
    assert tail["rows"] == [{"step": 3, "values": [0.0, 1.0], "spike_runs": []}]
    assert validation["shared_steps"] == 0
    assert [row["values"] for row in validation["rows"]] == [[0.5, None], [None, 0.25]]
    assert rate["rows"][-1]["values"] == [0.0, 0.01, None] and rate["shared_steps"] == 0
    assert speed["rows"][-1]["values"] == [23, 18]
    assert empty["rows"] == [] and empty["next_offset"] is None
    assert [run["status"] for run in empty["runs"]] == ["no_events"] * 2
    assert "PRIVATE-" not in json.dumps(results)
    assert all(result["isError"] for result in results[6:])


def _check_training_log_tool() -> None:
    meta = _modern_requests()[0]["_meta"]
    valid = "\n".join(
        json.dumps(item)
        for item in [
            {"type": "meta", "preset": "PRIVATE-PRESET-MARKER", "seed": "secret"},
            {
                "type": "step",
                "step": 1,
                "loss": 2.5,
                "lr": 0.1,
                "step_per_s": 4.0,
                "spike": True,
                "private_text": "PRIVATE-STEP-MARKER",
            },
            {"type": "val", "step": 1, "val_loss": 1.75},
            {"type": "step", "step": 2, "loss": 1.25, "lr": 0.05},
            {"type": "done", "step": 2, "loss": 1.25, "total_s": 0.5},
        ]
    )
    in_progress = json.dumps(
        {"type": "step", "step": 3, "loss": float("nan"), "lr": 0.0}
    )
    malformed = "PRIVATE-MALFORMED-MARKER\n{" + "\n"
    deep = "[" * 1200 + "]" * 1200
    too_many_lines = "x\n" * 4097
    too_many = "\n".join(
        json.dumps({"type": "step", "step": index}) for index in range(1001)
    )
    calls = [
        ("summarize_training_log", {"jsonl": valid}),
        ("summarize_training_log", {"jsonl": in_progress}),
        ("summarize_training_log", {"jsonl": malformed}),
        ("summarize_training_log", {"jsonl": ""}),
        ("summarize_training_log", {"jsonl": "x" * 256001}),
        ("summarize_training_log", {"jsonl": "é" * 128001}),
        ("summarize_training_log", {"jsonl": deep}),
        ("summarize_training_log", {"jsonl": too_many_lines}),
        ("summarize_training_log", {"jsonl": too_many}),
        ("summarize_training_log", {"jsonl": 12}),
        ("summarize_training_log", {"jsonl": valid, "path": "/private/data.jsonl"}),
        ("summarize_training_log", {}),
    ]
    results = [
        response["result"] for response in _call_snapshot_tools(SERVER, meta, calls)
    ]
    completed = results[0]["structuredContent"]["summary"]
    assert completed["status"] == "completed"
    assert completed["provenance"] == {
        "source": "caller_supplied_payload",
        "format": "posttrainllm_train_jsonl",
        "schema_version": 1,
    }
    assert completed["event_counts"] == {
        "steps": 2,
        "validations": 1,
        "completed": 1,
        "meta": 1,
    }
    assert completed["loss_series"] == [
        {"step": 1, "value": 2.5},
        {"step": 2, "value": 1.25},
    ]
    assert completed["learning_rate_series"] == [
        {"step": 1, "value": 0.1},
        {"step": 2, "value": 0.05},
    ]
    assert completed["validation_loss_series"] == [{"step": 1, "value": 1.75}]
    assert completed["step_rate_series"] == [{"step": 1, "value": 4.0}]
    assert completed["spike_steps"] == [1]
    in_progress_summary = results[1]["structuredContent"]["summary"]
    assert in_progress_summary["status"] == "in_progress"
    assert in_progress_summary["loss_series"] == []
    assert in_progress_summary["learning_rate_series"] == [{"step": 3, "value": 0.0}]
    assert results[2]["structuredContent"]["summary"]["status"] == "no_events"
    assert results[3]["structuredContent"]["summary"]["status"] == "no_events"
    assert results[6]["structuredContent"]["summary"]["status"] == "no_events"
    assert "PRIVATE-MALFORMED-MARKER" not in json.dumps(results[2])
    assert "PRIVATE-PRESET-MARKER" not in json.dumps(results[0])
    assert "PRIVATE-STEP-MARKER" not in json.dumps(results[0])
    errors = [results[index] for index in (4, 5, 7, 8, 9, 10, 11)]
    assert all(result["isError"] for result in errors)
    assert all(
        result["content"][0]["text"]
        in {
            "Invalid or oversized training log payload.",
            "Invalid value for jsonl.",
            "Invalid tool arguments.",
        }
        for result in errors
    )


def _check_legacy() -> None:
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "smoke", "version": "1"},
            },
        },
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "summarize_training_log",
                "arguments": {"jsonl": '{"type":"done","step":7}\n'},
            },
        },
    ]
    legacy_responses = _run_server(requests)
    assert legacy_responses[0]["result"]["protocolVersion"] == "2025-11-25"
    assert len(legacy_responses[1]["result"]["tools"]) == DEFAULT_TOOL_COUNT
    assert (
        legacy_responses[2]["result"]["structuredContent"]["summary"]["status"]
        == "completed"
    )


def _seed_dossier_catalogs(root: Path) -> None:
    gallery = root / "browser/public/gallery/shakespeare.bin"
    gallery.parent.mkdir(parents=True, exist_ok=True)
    gallery.write_bytes(_checkpoint_fixture() + b"PRIVATE-MODEL-WEIGHTS")
    for name in (
        "docs/studies/registry.json",
        "docs/learn/artifact-journey.json",
        "browser/public/data/leaderboard.json",
        "browser/public/gallery/manifest.json",
        "scripts/mcp/public-artifacts.json",
        "scripts/mcp/playground-training-presets.json",
        "scripts/mcp/learning-sessions.json",
        "configs/llm-kitchen-lesson.json",
        "browser/src/data/inspiration-registry.json",
        "browser/src/data/mac-release-record.json",
    ):
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((ROOT / name).read_bytes())
    benchmark_data = Path("browser/src/data/benchmarks")
    (root / benchmark_data).mkdir(parents=True)
    for path in (ROOT / benchmark_data).glob("*.json"):
        (root / benchmark_data / path.name).write_bytes(path.read_bytes())
    saved_evaluations = Path("docs/artifacts")
    (root / saved_evaluations).mkdir(parents=True)
    for artifact in (ROOT / saved_evaluations).glob("*.jsonl"):
        (root / saved_evaluations / artifact.name).write_bytes(artifact.read_bytes())
    report_cards = Path("browser/public/report-cards")
    (root / report_cards).mkdir(parents=True)
    for path in (ROOT / report_cards).iterdir():
        (root / report_cards / path.name).write_bytes(path.read_bytes())
    (root / report_cards / "unpaired.json").write_text("{}", encoding="utf-8")


def _replace_unpublished_evidence(root: Path) -> None:
    (root / "browser/public/gallery/shakespeare.bin").write_bytes(
        b"PRIVATE-UNPUBLISHED-CHECKPOINT"
    )
    docs = root / "docs"
    (docs / "public.md").write_text("Unpublished local commit", encoding="utf-8")
    (docs / "studies/registry.json").write_text('{"studies":[]}', encoding="utf-8")
    (root / "scripts/mcp/playground-training-presets.json").write_text(
        '{"schema_version":1,"cpu_probe_ms":10,"presets":[]}', encoding="utf-8"
    )
    (root / "configs/llm-kitchen-lesson.json").write_text(
        '{"ingredients":[],"dinnerPrompt":"Unpublished","tasteResponses":{}}',
        encoding="utf-8",
    )
    (root / "scripts/mcp/learning-sessions.json").write_text(
        '{"schema_version":1,"routes":[]}', encoding="utf-8"
    )
    (root / "scripts/mcp/public-artifacts.json").write_text(
        '{"schema_version":1,"artifacts":[]}', encoding="utf-8"
    )
    (root / "browser/src/data/inspiration-registry.json").write_text(
        '{"schema_version":1,"entries":[{"slug":"unpublished"}]}', encoding="utf-8"
    )
    (root / "browser/src/data/mac-release-record.json").write_text(
        '{"state":"pending-notarization","version":"99.0.0"}', encoding="utf-8"
    )
    (root / "browser/public/gallery/manifest.json").write_text(
        '{"version":1,"models":[{"id":"unpublished"}]}', encoding="utf-8"
    )
    saved_evaluations = docs / "artifacts"
    (saved_evaluations / "score-n02-final-20260607-0017.jsonl").write_text(
        "", encoding="utf-8"
    )
    (saved_evaluations / "local-only.jsonl").write_text("{}\n", encoding="utf-8")
    report_cards = root / "browser/public/report-cards"
    (report_cards / "qwen06-sql-routed-v1.json").write_text(
        '{"title":"Unpublished replacement"}', encoding="utf-8"
    )


def _check_evidence_snapshot() -> None:
    with tempfile.TemporaryDirectory(prefix="posttrain-mcp-evidence-") as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        _copy_server(server)
        docs = root / "docs"
        docs.mkdir()
        source = docs / "public.md"
        text = "Public evidence\nPublished fixture content."
        source.write_text(text, encoding="utf-8")
        (docs / "link.md").symlink_to("public.md")
        (docs / "attempts.json").write_text(
            json.dumps(
                {
                    "attempts": [
                        {
                            "id": "fixture",
                            "source": "docs/public.md",
                            "evidence_sources": [
                                "docs/public.md",
                                "https://example.com/artifact",
                                "docs/link.md",
                            ],
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        _seed_dossier_catalogs(root)

        def git(*args: str) -> str:
            return subprocess.check_output(
                ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL, text=True
            ).strip()

        git("init")
        git(
            "remote",
            "add",
            "origin",
            "https://github.com/PostTrainLLM/posttrainllm.git",
        )
        git("config", "user.email", "fixture@example.com")
        git("config", "user.name", "Evidence fixture")
        git("add", ".")
        git("commit", "-m", "Public snapshot")
        revision = git("rev-parse", "HEAD")
        git("update-ref", "refs/remotes/origin/main", revision)
        _replace_unpublished_evidence(root)
        git("commit", "-am", "Unpublished replacement")
        git("replace", revision, "HEAD")

        meta = _modern_requests()[0]["_meta"]
        arguments = [
            {"limit": 6},
            {"offset": 6},
            {"source_index": 1},
            {"source_index": 2},
            {"source_index": 3},
            {"source": "../private"},
        ]
        calls = [
            ("read_experiment_evidence", {"experiment_id": "fixture", **item})
            for item in arguments
        ]
        result = [
            response["result"] for response in _call_snapshot_tools(server, meta, calls)
        ]
        first, second, external = (
            output["structuredContent"]["evidence"] for output in result[:3]
        )
        assert first["revision"] == revision and first["next_offset"] == 6
        assert first["text"] + second["text"] == text and second["next_offset"] is None
        assert first["sources"] == [
            f"https://github.com/PostTrainLLM/posttrainllm/blob/{revision}/docs/public.md",
            "https://example.com/artifact",
            f"https://github.com/PostTrainLLM/posttrainllm/blob/{revision}/docs/link.md",
        ]
        assert external["availability"] == "external_link" and "text" not in external
        assert all(output["isError"] for output in result[3:])

        _check_dossiers(server, revision, meta)
        _check_benchmarks(server, revision, meta)
        _check_benchmark_replay(server, revision, meta)
        _check_saved_evaluations(server, revision, meta)
        _check_gallery_catalog(server, revision, meta)
        _check_playground_checkpoint(server, revision, meta)
        _check_playground_training_presets(server, revision, meta)
        _check_playground_custom_estimate(server, revision, meta)
        _check_playground_share_link(server, revision, meta)
        _check_learning_sessions(server, revision, meta)
        _check_kitchen_data(server, revision, meta)
        _check_gallery_leaderboard(server, revision, meta)
        _check_report_cards(server, revision, meta)
        _check_public_artifacts(server, revision, meta)
        _check_inspirations(server, revision, meta)
        _check_mac_release(server, revision, meta)


def _call_snapshot_tools(
    server: Path, meta: object, calls: list[tuple[str, dict]]
) -> list[dict]:
    return _run_server(
        [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "_meta": meta,
                "params": {"name": name, "arguments": args},
            }
            for index, (name, args) in enumerate(calls, start=1)
        ],
        server,
    )


def _check_playground_training_presets(
    server: Path, revision: str, meta: object
) -> None:
    tool = "browse_playground_training_presets"
    calls = [
        (tool, {}),
        (tool, {"preset_id": "behemoth"}),
        (tool, {"preset_id": "xl"}),
        (tool, {"preset_id": "../private"}),
        (tool, {"preset_id": "custom"}),
        (tool, {"start": True}),
    ]
    replies = [reply["result"] for reply in _call_snapshot_tools(server, meta, calls)]
    listing, large, gpu = (reply["structuredContent"] for reply in replies[:3])
    presets = listing["presets"]
    assert [preset["id"] for preset in presets] == [
        "tiny",
        "small",
        "medium",
        "large",
        "xl",
        "huge",
        "massive",
        "mega",
        "behemoth",
    ]
    assert listing["wasm_reference_cpu_probe_ms"] == 10
    assert listing["playground_url"] == "https://posttrainllm.com/playground"
    assert listing["source"].endswith(f"/blob/{revision}/browser/src/sizing.ts")
    assert listing["revision"] == large["revision"] == gpu["revision"] == revision
    assert presets[0]["attention_heads"] == 3
    assert presets[0]["estimated_parameters"] == 69_120
    assert presets[0]["wasm_reference_seconds"] > 0
    assert large["preset"] == presets[-1]
    assert large["preset"]["requires_memory64"] is True
    assert large["preset"]["max_steps"] == 50
    assert gpu["preset"]["recommended_backend"] == "webgpu"
    assert gpu["preset"]["wasm_reference_seconds"] is None
    assert all(reply["isError"] for reply in replies[3:])


def _check_playground_custom_estimate(
    server: Path, revision: str, meta: object
) -> None:
    tool = "estimate_playground_training"
    args = {
        "layers": 5,
        "model_width": 144,
        "context_length": 80,
        "batch_size": 8,
        "max_steps": 400,
        "backend": "wasm",
    }
    gpu_args = {**args, "backend": "webgpu"}
    behemoth_args = {
        **args,
        "layers": 24,
        "model_width": 1280,
        "context_length": 512,
        "batch_size": 1,
        "max_steps": 50,
    }
    calls = [
        (tool, args),
        (tool, gpu_args),
        (tool, behemoth_args),
        (tool, {**args, "model_width": 64}),
        (tool, {**args, "backend": "cpu"}),
        (tool, {**args, "layers": True}),
        (tool, {**args, "max_steps": 49}),
        (tool, {**args, "start": True}),
        (tool, {}),
    ]
    replies = [reply["result"] for reply in _call_snapshot_tools(server, meta, calls)]
    wasm, gpu, behemoth = (reply["structuredContent"] for reply in replies[:3])
    assert wasm["configuration"] == args
    assert wasm["revision"] == gpu["revision"] == behemoth["revision"] == revision
    assert wasm["source"].endswith(f"/blob/{revision}/browser/src/sizing.ts")
    assert wasm["estimated_parameters"] == gpu["estimated_parameters"] == 1_292_544
    assert wasm["attention_heads"] == gpu["attention_heads"] == 3
    assert wasm["wasm_reference_cpu_probe_ms"] == 10
    assert math.isclose(wasm["wasm_reference_seconds"], 194.64192)
    assert gpu["wasm_reference_seconds"] is None
    assert behemoth["attention_heads"] == 20
    assert behemoth["estimated_parameters"] == 472_842_240
    assert all(reply["isError"] for reply in replies[3:])


def _check_playground_share_link(server: Path, revision: str, meta: object) -> None:
    tool = "prepare_playground_config_link"
    args = {
        "layers": 24,
        "model_width": 1280,
        "context_length": 512,
        "batch_size": 1,
        "max_steps": 50,
        "learning_rate": 0.0003,
        "backend": "wasm",
    }
    requests = [
        args,
        {**args, "dataset_id": "tinystories"},
        {**args, "hf_dataset": "Trelis/tiny-shakespeare", "hf_column": "Text"},
        {**args, "dataset_id": "unlisted"},
        {**args, "dataset_id": "tinystories", "hf_dataset": "owner/dataset"},
        {**args, "hf_config": "missing-dataset"},
        {**args, "hf_dataset": "https://example.com/foreign"},
        {**args, "model_width": 64},
        {**args, "learning_rate": True},
        {**args, "learning_rate": 0.05},
        {**args, "corpus": "private fixture"},
    ]
    replies = [
        reply["result"]
        for reply in _call_snapshot_tools(
            server, meta, [(tool, request) for request in requests]
        )
    ]
    expected = {
        "layers": ["24"],
        "dModel": ["1280"],
        "ctx": ["512"],
        "maxSteps": ["50"],
        "batch": ["1"],
        "lr": ["0.0003"],
        "backend": ["wasm"],
    }
    expected_queries = [
        expected,
        {**expected, "hf": ["tinystories"]},
        {
            **expected,
            "hf": ["custom"],
            "hfDataset": ["Trelis/tiny-shakespeare"],
            "hfConfig": ["default"],
            "hfSplit": ["train"],
            "hfColumn": ["Text"],
        },
    ]
    assert len(replies) == len(requests)
    for reply, query in zip(replies[:3], expected_queries):
        body = reply["structuredContent"]
        url = urlsplit(body["url"])
        assert (url.scheme, url.netloc, url.path) == (
            "https",
            "posttrainllm.com",
            "/playground",
        )
        assert parse_qs(url.query) == query and not url.fragment
        assert body["revision"] == revision
        assert body["source"].endswith(
            f"/blob/{revision}/browser/src/playground-share.ts"
        )
    assert all(reply["isError"] for reply in replies[3:])


def _check_learning_sessions(server: Path, revision: str, meta: object) -> None:
    inference_route = "inference-systems-13w"
    session_id = "inference-w01-d01"
    calls = [
        {},
        {"route_id": "ground-up", "session_id": "functions-data-parameters"},
        {"route_id": inference_route, "session_id": session_id},
        {"session_id": session_id, "include_solutions": True},
        {"route_id": "ground-up", "session_id": session_id},
        {"route_id": "unpublished"},
        {"include_solutions": True},
        {"session_id": session_id, "include_solutions": "false"},
    ]
    results = [
        reply["result"]
        for reply in _call_snapshot_tools(
            server,
            meta,
            [("browse_learning_sessions", arguments) for arguments in calls],
        )
    ]
    catalog, foundation, inference, solutions = (
        result["structuredContent"] for result in results[:4]
    )
    assert catalog["revision"] == revision
    assert [route["route_id"] for route in catalog["routes"]] == [
        "ground-up",
        inference_route,
    ]
    assert [route["sessions"][0]["id"] for route in catalog["routes"]] == [
        "functions-data-parameters",
        session_id,
    ]
    assert "exercise" not in catalog["routes"][1]["sessions"][0]
    assert (
        foundation["session"]["lesson"]
        and len(foundation["session"]["recallPrompts"]) == 2
    )
    assert foundation["source"].endswith(
        f"/blob/{revision}/browser/src/learning/content.ts"
    )
    assert inference["workspace_url"].endswith(f"?route={inference_route}")
    assert inference["source"].endswith(
        f"/blob/{revision}/browser/src/learning/inference-content.ts"
    )
    assert all(
        inference["session"][key]
        for key in ("exercise", "starterCode", "sections", "checks")
    )
    assert "answerGuide" not in inference["session"]
    assert "diagnosticRepair" not in inference["session"]
    assert (
        solutions["session"]["answerGuide"] and solutions["session"]["diagnosticRepair"]
    )
    assert all(result["isError"] for result in results[4:])


def _check_kitchen_data(server: Path, revision: str, meta: object) -> None:
    calls = [
        {},
        {
            "ingredient_ids": [
                "weather",
                "broken",
                "conversation",
                "duplicate",
                "explanation",
            ]
        },
        {"ingredient_ids": ["broken"]},
        {"preference": "b"},
        {"preference": "a"},
        {"ingredient_ids": "../private"},
        {"ingredient_ids": ["../private"]},
        {"ingredient_ids": ["explanation"], "preference": "a"},
        {"preference": "x"},
    ]
    replies = [
        response["result"]
        for response in _call_snapshot_tools(
            server, meta, [("prepare_kitchen_data", arguments) for arguments in calls]
        )
    ]
    ingredients, batch, empty, preferred, alternative = [
        reply["structuredContent"] for reply in replies[:5]
    ]
    assert len(ingredients["ingredients"]) == 7
    assert all(
        item["revision"] == revision
        for item in (ingredients, batch, empty, preferred, alternative)
    )
    assert ingredients["source"].endswith(
        f"/blob/{revision}/configs/llm-kitchen-lesson.json"
    )
    assert batch["selected"] == 5 and batch["kept"] == 3 and batch["duplicates"] == 1
    assert batch["rejected"] == ["An imported recipe note"]
    ingredient_text = {item["id"]: item["text"] for item in ingredients["ingredients"]}
    expected = "\n\n".join(
        ingredient_text[name] for name in ("explanation", "conversation", "weather")
    )
    assert "24°C" in expected
    assert batch["download"]["filename"] == "llm-kitchen-batch.txt"
    assert batch["download"]["text"] == expected
    assert batch["token_count"] == len(expected.encode("utf-8"))
    assert batch["token_preview"] == list(expected.encode("utf-8")[:64])
    assert replies[1]["content"][1]["resource"]["text"] == expected
    assert empty["token_count"] == 0 and empty["download"] is None
    assert len(replies[2]["content"]) == 1
    pair = json.loads(preferred["download"]["text"])
    picked = json.loads(alternative["download"]["text"])
    assert preferred["illustration"] is True and alternative["illustration"] is True
    assert preferred["download"]["filename"] == "llm-kitchen-preference.jsonl"
    assert preferred["download"]["text"].endswith("\n")
    assert pair["chosen"] == picked["rejected"] == ingredients["taste_choices"]["b"]
    assert pair["rejected"] == picked["chosen"] == ingredients["taste_choices"]["a"]
    assert "Unpublished" not in json.dumps(replies)
    assert all(reply["isError"] for reply in replies[5:])


def _check_gallery_catalog(server: Path, revision: str, meta: object) -> None:
    path = "browser/public/gallery/manifest.json"
    manifest = json.loads((ROOT / path).read_text(encoding="utf-8"))
    expected = next(model for model in manifest["models"] if model["id"] == "chat")
    listing, detail, *invalid = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [
                ("browse_gallery_catalog", {}),
                ("browse_gallery_catalog", {"model_id": expected["id"]}),
                ("browse_gallery_catalog", {"model_id": "unpublished"}),
                ("browse_gallery_catalog", {"model_id": "../gallery"}),
                ("browse_gallery_catalog", {"path": "runs/private"}),
            ],
        )
    ]
    browse = listing["structuredContent"]
    assert browse["models"] == manifest["models"]
    assert browse["manifest_version"] == manifest["version"]
    assert browse["note"] == manifest.get("note")
    assert browse["revision"] == revision
    assert browse["source"].endswith(f"/blob/{revision}/{path}")
    assert browse["manifest_url"] == "https://posttrainllm.com/gallery/manifest.json"
    assert browse["playground_url"] == "https://posttrainllm.com/playground"
    assert detail["structuredContent"]["model"] == expected
    assert detail["structuredContent"]["source"] == browse["source"]
    assert all(result["isError"] is True for result in invalid)


def _checkpoint_fixture(**extras) -> bytes:
    value = {
        "version": 2,
        "config": {
            "backend": "wasm",
            "ctx": 256,
            "layers": 12,
            "heads": 8,
            "dModel": 256,
            "dMlp": 1024,
            "batchSize": 8,
            "corpus": "PRIVATE-CONFIG-CORPUS",
        },
        "weightDtype": "fp16",
        "includesOptimizerState": False,
        "stateByteLength": len(b"PRIVATE-MODEL-WEIGHTS"),
        "corpus": "PRIVATE-TRAINING-CORPUS",
        "sample": "PRIVATE-CHECKPOINT-SAMPLE",
        "lossHistory": [
            {"step": 0, "train": 5.55, "val": 5.6},
            {"step": 4990, "train": 1.3, "val": 1.36},
            {"step": 5000, "train": 1.22, "val": None},
        ],
        "finalLoss": {"step": 5000, "train": 1.220048, "val": None},
        **extras,
    }
    metadata = json.dumps(value).encode()
    return struct.pack("<4sII", b"TGPT", value["version"], len(metadata)) + metadata


def _check_playground_checkpoint(server: Path, revision: str, meta: object) -> None:
    tool = "inspect_playground_checkpoint"

    def inline(data: bytes) -> dict[str, str]:
        return {"header_base64": base64.b64encode(data).decode()}

    prefix = _checkpoint_fixture()
    inputs = [
        {"model_id": "shakespeare"},
        inline(prefix),
        inline(_checkpoint_fixture(version=1, lossHistory=[])),
        {"model_id": "flagship-huge"},
        {"model_id": "../private"},
        {"path": "/private/checkpoint.tinygpt"},
        {"model_id": "shakespeare", **inline(prefix)},
        inline(prefix + b"PRIVATE-MODEL-WEIGHTS"),
        inline(b"FAIL" + prefix[4:]),
        inline(_checkpoint_fixture(lossHistory=[{"step": 0, "train": True}])),
        inline(struct.pack("<4sII", b"TGPT", 2, 1_000_001)),
        {"header_base64": "not base64"},
    ]
    replies = [
        response["result"]
        for response in _call_snapshot_tools(
            server, meta, [(tool, item) for item in inputs]
        )
    ]
    public, supplied, v1, unavailable = (
        reply["structuredContent"] for reply in replies[:4]
    )
    assert public["revision"] == revision and public["availability"] == "available"
    assert public["source"].endswith(
        f"/blob/{revision}/browser/public/gallery/shakespeare.bin"
    )
    assert public["file_bytes"] == len(prefix) + len(b"PRIVATE-MODEL-WEIGHTS")
    assert public["configuration"]["dModel"] == 256
    assert public["configuration"]["layers"] == 12
    assert public["format"]["weight_dtype"] == "fp16"
    assert public["training"]["final_loss"] == {
        "step": 5000,
        "train": 1.220048,
        "val": None,
    }
    assert public["training"]["best_validation"] == {"step": 4990, "loss": 1.36}
    assert public["training"]["history"][-1] == {
        "step": 5000,
        "train": 1.22,
        "val": None,
    }
    assert (
        public["weights_validated"] is False and supplied["weights_validated"] is False
    )
    assert supplied["training"] == public["training"] and "file_bytes" not in supplied
    assert v1["format"]["version"] == 1 and v1["training"]["history"] == []
    assert (
        unavailable["availability"] == "not_tracked" and "training" not in unavailable
    )
    assert all(reply.get("isError") is True for reply in replies[4:])
    assert "PRIVATE-" not in json.dumps(replies)


def _check_mac_release(server: Path, revision: str, meta: object) -> None:
    path = "browser/src/data/mac-release-record.json"
    expected = json.loads((ROOT / path).read_text(encoding="utf-8"))
    request = [("get_mac_release", {}), ("get_mac_release", {"path": "anything"})]
    good, invalid = _call_snapshot_tools(server, meta, request)
    record = good["result"]["structuredContent"]
    available = expected["state"] == "available"
    assert record["release"] == {
        **expected,
        "downloadable": available,
        "artifactURL": expected["artifactURL"] if available else None,
        "sha256": expected["sha256"].lower() if available else None,
    }
    assert record["revision"] == revision
    assert record["source"].endswith(f"/blob/{revision}/{path}")
    assert record["published_manifest"] == "https://posttrainllm.com/releases/mac.json"
    assert invalid["result"]["isError"] is True
    project = runpy.run_path(str(server))["_mac_release_projection"]
    for changes in [
        {"state": "pending-notarization"},
        {"artifactURL": "https://example.com/posttrainllm.dmg"},
        {"sha256": "unknown"},
        {"verification": {**expected["verification"], "stapled": False}},
    ]:
        pending = project({**expected, **changes})
        assert pending["state"] == "pending-notarization"
        assert pending["downloadable"] is False
        assert pending["artifactURL"] is None and pending["sha256"] is None


def _check_inspirations(server: Path, revision: str, meta: object) -> None:
    registry_path = "browser/src/data/inspiration-registry.json"
    entries = json.loads((ROOT / registry_path).read_text(encoding="utf-8"))["entries"]
    first, next_page, detail, fallback, *invalid = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [
                ("browse_inspirations", {"limit": 1}),
                ("browse_inspirations", {"offset": 1, "limit": 1}),
                ("browse_inspirations", {"slug": "trainloop-ai"}),
                ("browse_inspirations", {"slug": "weco"}),
                ("browse_inspirations", {"slug": "../unpublished"}),
                ("browse_inspirations", {"slug": "unpublished"}),
                ("browse_inspirations", {"limit": True}),
            ],
        )
    ]
    listing = first["structuredContent"]
    assert listing["revision"] == revision and listing["total"] == len(entries)
    assert listing["next_offset"] == 1
    assert listing["inspirations"][0]["slug"] == entries[0]["slug"]
    assert (
        next_page["structuredContent"]["inspirations"][0]["slug"] == entries[1]["slug"]
    )
    source = f"https://github.com/PostTrainLLM/posttrainllm/blob/{revision}"
    assert listing["source"] == f"{source}/{registry_path}"
    article = detail["structuredContent"]
    expected = next(entry for entry in entries if entry["slug"] == "trainloop-ai")
    assert article["inspiration"] == {
        **expected,
        "public_url": "https://posttrainllm.com/inspiration/trainloop-ai",
    }
    assert [study["id"] for study in article["related_studies"]] == expected["studyIds"]
    assert article["study_source"] == f"{source}/docs/studies/registry.json"
    assert all(
        study["what_mattered"] and study["boundary"]
        for study in article["related_studies"]
    )
    standalone = fallback["structuredContent"]
    assert (
        standalone["inspiration"]["localRead"] and standalone["inspiration"]["boundary"]
    )
    assert standalone["related_studies"] == []
    assert all(response["isError"] for response in invalid)


def _check_dossiers(server: Path, revision: str, meta: object) -> None:
    responses = _call_snapshot_tools(
        server,
        meta,
        [
            ("browse_studies", {}),
            ("browse_studies", {"study_id": "trainloop-ai"}),
            ("browse_learning_artifacts", {}),
            ("browse_learning_artifacts", {"artifact_id": "byte-tinygpt"}),
            ("browse_learning_artifacts", {"artifact_id": "../../runs"}),
        ],
    )
    for response in responses[:4]:
        assert f"/blob/{revision}/" in response["result"]["structuredContent"]["source"]
    listed, study, artifacts, artifact = (
        response["result"]["structuredContent"] for response in responses[:4]
    )
    assert any(item["id"] == "trainloop-ai" for item in listed["studies"])
    assert study["study"]["what_mattered"]
    assert (
        study["study"]["public_url"] == "https://posttrainllm.com/studies/trainloop-ai"
    )
    assert any(item["id"] == "byte-tinygpt" for item in artifacts["artifacts"])
    assert artifact["artifact"]["build"] and artifact["artifact"]["evaluate"]
    assert (
        artifact["artifact"]["public_url"]
        == "https://posttrainllm.com/learn/artifacts/byte-tinygpt"
    )
    assert responses[4]["result"]["isError"] is True


def _check_saved_evaluations(server: Path, revision: str, meta: object) -> None:
    slug = "score-n02-final-20260607-0017"
    requests = [
        {"limit": 1},
        {"offset": 1, "limit": 1},
        {"slug": slug, "limit": 1},
        {"slug": slug, "offset": 2, "limit": 1},
        {"slug": "local-only"},
        {"slug": "../public"},
    ]
    calls = [("browse_saved_evaluations", args) for args in requests]
    results = [reply["result"] for reply in _call_snapshot_tools(server, meta, calls)]
    first, second, candidate, baseline = (
        item["structuredContent"] for item in results[:4]
    )
    assert first["revision"] == second["revision"] == revision
    assert first["total"] >= 4 and first["next_offset"] == 1
    assert first["artifacts"][0]["slug"] != second["artifacts"][0]["slug"]
    assert candidate["source"].endswith(f"/blob/{revision}/docs/artifacts/{slug}.jsonl")
    assert candidate["total"] == 4 and candidate["next_offset"] == 1
    assert candidate["rows"][0]["score"] == 0.2
    assert candidate["rows"][0]["n_examples"] == 30
    assert candidate["rows"][0]["baseline"] is False
    assert baseline["rows"][0]["baseline"] is True
    assert "model_path" not in candidate["rows"][0]
    assert all(item["isError"] for item in results[4:])


def _check_benchmarks(server: Path, revision: str, meta: object) -> None:
    arena = {"benchmark_id": "arena", "section": "config"}
    requests = [
        {},
        {"benchmark_id": "game-2048"},
        {**arena, "limit": 40},
        {**arena, "offset": 40},
        {"benchmark_id": "chess", "section": "candidate_matrix"},
        {"benchmark_id": "arena", "section": "candidate_matrix"},
        {"benchmark_id": "../../../private"},
    ]
    results = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [("browse_benchmarks", args) for args in requests],
        )
    ]
    catalog, game, first, rest, matrix = (
        result["structuredContent"] for result in results[:5]
    )
    assert {entry["id"] for entry in catalog["benchmarks"]} == {
        "arena",
        "chess",
        "game-2048",
    }
    assert game["benchmark"]["status"] == "rejected-current-character-form"
    assert game["benchmark"]["protocol"]["command_template"]
    assert first["next_offset"] == 40 and rest["next_offset"] is None
    assert json.loads(first["text"] + rest["text"])["qualification"]
    assert f"/blob/{revision}/" in matrix["source"]
    assert matrix["source"].endswith("/chess-candidate-model-matrix-v1.json")
    assert all(result["isError"] for result in results[5:])


def _check_benchmark_replay(server: Path, revision: str, meta: object) -> None:
    chess = {"benchmark_id": "chess"}
    chess_match = {**chess, "mode": "match"}
    episode = {"benchmark_id": "game-2048", "mode": "episode", "entry_index": 3}
    arena = {"benchmark_id": "arena"}
    requests = [
        chess,
        {
            **chess,
            "mode": "puzzle",
            "model_id": "codex-gpt-5.5-development",
            "entry_index": 1,
        },
        {**chess_match, "entry_index": 0, "frame": 1},
        {**chess_match, "entry_index": 1, "frame": 2},
        episode,
        {**episode, "frame": 80},
        {**arena, "mode": "game", "entry_index": 1},
        {**arena, "mode": "download"},
        {**chess, "mode": "episode", "entry_index": 0},
        {**episode, "frame": 81},
        {**chess_match, "entry_index": 99},
        {**chess, "entry_index": 0},
        {**chess, "mode": "puzzle", "model_id": "custom-chess-slm", "entry_index": 0},
        {**arena, "mode": "download", "path": "/tmp/private.json"},
        {**episode, "frame": True},
    ]
    results = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [("inspect_benchmark_replay", args) for args in requests],
        )
    ]
    chess_catalog, puzzle, match, failed, first, final, game, download = (
        result["structuredContent"] for result in results[:8]
    )
    assert len(chess_catalog["matches"]) == 4
    assert len(chess_catalog["puzzle_models"]) == 3
    assert puzzle["position_label"] == "Puzzle 2 / 20"
    assert puzzle["replay"]["parsed_move"] == "g3g7"
    assert puzzle["verdict"] == "exact"
    assert match["position_label"] == "Ply 2 / 14"
    assert match["replay"]["policy_id"] == "qwen3.5-9b-mlx-4bit"
    assert match["replay"]["parsed_move"] == "b8c6"
    assert match["replay"]["pre_fen"] != match["replay"]["post_fen"]
    assert failed["verdict"] == "forfeit" and failed["replay"]["failure"]
    assert first["episode"]["seed"] == 2048000000 and first["score"] == 0
    assert final["status"] == "rejected-current-character-form"
    assert final["replay"] is None and final["verdict"] == "complete"
    assert final["move_count"] == 80 and final["score"] == 592
    assert final["board"] == [2, 4, 2, 4, 4, 2, 8, 16, 16, 32, 2, 64, 2, 16, 4, 2]
    assert game["status"] == "candidate-only-not-a-public-rating"
    assert game["game"]["game_id"] == "character-2048"
    assert game["game"]["result"]["rating_name"] == "Paired score"
    raw = (
        ROOT / "browser/src/data/benchmarks/game-arena-candidate-v1.json"
    ).read_bytes()
    artifact = download["download"]
    assert artifact["filename"] == "character-game-arena-candidate-v1.json"
    assert artifact["bytes"] == len(raw)
    assert artifact["sha256"] == hashlib.sha256(raw).hexdigest()
    assert f"/{revision}/browser/src/data/" in artifact["url"]
    assert results[7]["content"][1]["type"] == "resource_link"
    assert results[7]["content"][1]["uri"] == artifact["url"]
    assert all(result["isError"] for result in results[8:])


def _check_gallery_leaderboard(server: Path, revision: str, meta: object) -> None:
    results = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [
                ("browse_gallery_leaderboard", {}),
                ("browse_gallery_leaderboard", {"benchmark_id": "tinystories-ppl"}),
                ("browse_gallery_leaderboard", {"benchmark_id": "sort-6"}),
                ("browse_gallery_leaderboard", {"benchmark_id": "../unpublished"}),
            ],
        )
    ]
    catalog, perplexity, accuracy = (
        result["structuredContent"] for result in results[:3]
    )
    assert len(catalog["benchmarks"]) == 4
    assert catalog["generated_at"]
    assert f"/blob/{revision}/browser/public/data/leaderboard.json" in catalog["source"]
    assert perplexity["benchmark"]["lowerIsBetter"] is True
    assert accuracy["benchmark"]["lowerIsBetter"] is False
    assert [entry["rank"] for entry in perplexity["entries"]] == list(range(1, 7))
    assert any(entry["score"] == 0 for entry in accuracy["entries"])
    assert results[3]["isError"] is True


def _check_report_cards(server: Path, revision: str, meta: object) -> None:
    slug = "qwen06-sql-routed-v1"
    results = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [
                ("browse_report_cards", {"limit": 1}),
                ("browse_report_cards", {"offset": 1}),
                ("browse_report_cards", {"slug": slug}),
                ("browse_report_cards", {"slug": "../unpublished"}),
                ("browse_report_cards", {"slug": "unpaired"}),
            ],
        )
    ]
    first, rest, detail = (result["structuredContent"] for result in results[:3])
    assert first["revision"] == rest["revision"] == detail["revision"] == revision
    assert first["total"] == 3 and first["next_offset"] == 1
    assert len(rest["cards"]) == 2 and rest["next_offset"] is None
    card = detail["card"]
    path = f"browser/public/report-cards/{slug}.json"
    assert first["cards"] == [
        {key: value for key, value in card.items() if key != "report"}
    ]
    assert card["source"].endswith(f"/blob/{revision}/{path}")
    assert card["public_url"] == f"https://posttrainllm.com/report-cards/{slug}"
    assert card["outcome_label"] == "report-only" and card["verified"] is False
    assert card["report"] == json.loads((ROOT / path).read_text(encoding="utf-8"))
    assert all(result["isError"] for result in results[3:])


def _check_public_artifacts(server: Path, revision: str, meta: object) -> None:
    path = "scripts/mcp/public-artifacts.json"
    expected = json.loads((ROOT / path).read_text(encoding="utf-8"))["artifacts"]
    slug = expected[0]["slug"]
    results = [
        response["result"]
        for response in _call_snapshot_tools(
            server,
            meta,
            [
                ("browse_public_artifacts", {"limit": 1}),
                ("browse_public_artifacts", {"offset": 1}),
                ("browse_public_artifacts", {"slug": slug}),
                ("browse_public_artifacts", {"slug": "../unpublished"}),
                ("browse_public_artifacts", {"slug": "unpublished"}),
            ],
        )
    ]
    first, rest, detail = (result["structuredContent"] for result in results[:3])
    assert first["revision"] == rest["revision"] == detail["revision"] == revision
    assert first["total"] == len(expected) and first["next_offset"] == 1
    assert [item["slug"] for item in first["artifacts"] + rest["artifacts"]] == [
        item["slug"] for item in expected[:21]
    ]
    assert detail["source"].endswith(f"/blob/{revision}/browser/src/artifacts.ts")
    assert detail["registry"].endswith(f"/blob/{revision}/{path}")
    assert detail["artifact"] == {
        **expected[0],
        "public_url": f"https://posttrainllm.com/artifacts/{slug}",
    }
    assert "metrics" not in first["artifacts"][0]
    assert all(result["isError"] for result in results[3:])


def _write_run_fixture(runs: Path, run_id: str, payload: dict[str, Any]) -> None:
    directory = runs / run_id
    directory.mkdir()
    (directory / "run-status.json").write_text(json.dumps(payload), encoding="utf-8")


def _seed_basic_factory_runs(runs: Path) -> None:
    _write_run_fixture(
        runs,
        "fixture-active",
        {
            "schemaVersion": 1,
            "runId": "fixture-active",
            "revision": 2,
            "phase": "training",
            "updatedAt": "2099-01-01T00:00:00Z",
            "lastTransition": {"source": "test", "command": "private command"},
            "failure": None,
            "imported": False,
        },
    )
    (runs / "fixture-active" / "config.json").write_text(
        '{"secret":"config must never be read or returned"}', encoding="utf-8"
    )
    _write_run_fixture(
        runs,
        "fixture-failed",
        {
            "schema_version": 1,
            "run_id": "fixture-failed",
            "revision": 1,
            "phase": "failed",
            "updated_at": "2099-01-02T00:00:00Z",
            "last_transition": {"source": "test", "command": "private command"},
            "failure": {"code": "evaluation-failed", "summary": "private"},
            "imported": True,
        },
    )
    _write_run_fixture(
        runs,
        "fixture-stale-imported",
        {
            "schema_version": 1,
            "run_id": "fixture-stale-imported",
            "revision": 1,
            "phase": "training",
            "updated_at": "2000-01-01T00:00:00Z",
            "failure": None,
            "imported": True,
        },
    )
    _write_run_fixture(
        runs,
        "fixture-decided",
        {
            "schema_version": 1,
            "run_id": "fixture-decided",
            "revision": 1,
            "phase": "decided",
            "updated_at": "2000-01-01T00:00:00Z",
            "imported": False,
        },
    )
    _write_run_fixture(
        runs,
        "fixture-unsafe-summary",
        {
            "schema_version": 1,
            "run_id": "fixture-unsafe-summary",
            "revision": 1,
            "phase": "failed",
            "updated_at": "2099-01-03T00:00:00Z",
            "failure": {"code": "failed", "summary": "token leaked"},
        },
    )


def _seed_invalid_factory_runs(root: Path, runs: Path) -> None:
    _write_run_fixture(
        runs,
        "fixture-malformed-phase",
        {
            "schema_version": 1,
            "run_id": "fixture-malformed-phase",
            "revision": 1,
            "phase": [],
            "updated_at": "2099-01-06T00:00:00Z",
        },
    )
    _write_run_fixture(
        runs,
        "fixture-boolean-schema",
        {
            "schemaVersion": True,
            "runId": "fixture-boolean-schema",
            "revision": 1,
            "phase": "training",
            "updatedAt": "2099-01-08T00:00:00Z",
        },
    )
    _write_run_fixture(
        runs,
        "fixture-boundary-time",
        {
            "schema_version": 1,
            "run_id": "fixture-boundary-time",
            "revision": 1,
            "phase": "failed",
            "updated_at": "9999-12-31T23:59:59-01:00",
            "failure": {"code": "timestamp-invalid", "summary": "private text"},
        },
    )
    nested = runs / "fixture-deeply-nested"
    nested.mkdir()
    (nested / "run-status.json").write_text(
        '{"schema_version":1,"run_id":"fixture-deeply-nested","revision":1,'
        '"phase":"training","updated_at":"2099-01-07T00:00:00Z","extra":'
        + "[" * 1200
        + "0"
        + "]" * 1200
        + "}",
        encoding="utf-8",
    )
    outside = root / "outside"
    outside.mkdir()
    _write_run_fixture(
        outside,
        "fixture-link",
        {
            "schemaVersion": 1,
            "runId": "fixture-link",
            "revision": 1,
            "phase": "training",
            "updatedAt": "2099-01-04T00:00:00Z",
        },
    )
    (runs / "fixture-link").symlink_to(
        outside / "fixture-link", target_is_directory=True
    )
    _write_run_fixture(
        outside,
        "fixture-status-link",
        {
            "schemaVersion": 1,
            "runId": "fixture-status-link",
            "revision": 1,
            "phase": "training",
            "updatedAt": "2099-01-05T00:00:00Z",
        },
    )
    (runs / "fixture-status-link").mkdir()
    (runs / "fixture-status-link" / "run-status.json").symlink_to(
        outside / "fixture-status-link" / "run-status.json"
    )


def _seed_factory_run_fixtures(root: Path) -> Path:
    runs = root / "runs"
    runs.mkdir()
    _seed_basic_factory_runs(runs)
    _seed_invalid_factory_runs(root, runs)
    return runs


def _factory_run_requests(meta: dict[str, Any]) -> list[dict[str, Any]]:
    calls = [
        ("list_factory_runs", {}),
        ("list_factory_runs", {"filter": "failed"}),
        ("list_factory_runs", {"filter": "active"}),
        ("list_factory_runs", {"filter": "terminal"}),
        ("list_factory_runs", {"filter": "imported"}),
        ("list_factory_runs", {"filter": "stale"}),
        ("list_factory_runs", {"filter": "all"}),
        ("list_factory_runs", {"filter": "all", "limit": 1}),
        ("get_factory_run", {"run_id": "fixture-active"}),
        ("get_factory_run", {"run_id": "../outside"}),
        ("list_factory_runs", {"filter": ["invalid"]}),
        ("get_factory_run", {"run_id": "fixture-link"}),
        ("get_factory_run", {"run_id": "fixture-status-link"}),
        ("get_factory_run", {"run_id": "fixture-malformed-phase"}),
        ("get_factory_run", {"run_id": "fixture-boolean-schema"}),
        ("get_factory_run", {"run_id": "fixture-boundary-time"}),
        ("list_factory_runs", {"filter": "invalid"}),
        ("get_factory_run", {"run_id": "fixture-unsafe-summary"}),
        ("get_factory_run", {"run_id": "fixture-decided"}),
        ("list_factory_runs", {"limit": 5}),
        ("list_factory_runs", {"limit": 0}),
        ("list_factory_runs", {"limit": -1}),
        ("list_factory_runs", {"limit": 26}),
        ("list_factory_runs", {"limit": True}),
        ("list_factory_runs", {"limit": "10"}),
        ("get_factory_run", {}),
        ("get_factory_run", {"run_id": []}),
        ("get_factory_run", {"run_id": 1}),
        ("get_factory_run", {"run_id": "fixture-deeply-nested"}),
    ]
    return [
        {
            "jsonrpc": "2.0",
            "id": index,
            "method": "tools/call",
            "_meta": meta,
            "params": {"name": name, "arguments": arguments},
        }
        for index, (name, arguments) in enumerate(calls, start=1)
    ]


def _assert_factory_run_responses(responses: list[dict[str, Any]]) -> None:
    listed = responses[0]["result"]["structuredContent"]
    assert [item["run_id"] for item in listed["runs"]] == [
        "fixture-unsafe-summary",
        "fixture-failed",
        "fixture-active",
        "fixture-stale-imported",
        "fixture-decided",
    ]
    assert listed["runs"][0]["failure"] == {"code": "failed"}
    assert listed["runs"][1]["failure"] == {"code": "evaluation-failed"}
    assert all("summary" not in item.get("failure", {}) for item in listed["runs"])
    assert all("private command" not in json.dumps(item) for item in listed["runs"])
    assert all("token leaked" not in json.dumps(item) for item in listed["runs"])
    assert all("config" not in json.dumps(item) for item in listed["runs"])
    assert (
        responses[1]["result"]["structuredContent"]["runs"][0]["run_id"]
        == "fixture-unsafe-summary"
    )
    assert [
        item["run_id"] for item in responses[2]["result"]["structuredContent"]["runs"]
    ] == ["fixture-active", "fixture-stale-imported"]
    assert [
        item["run_id"] for item in responses[3]["result"]["structuredContent"]["runs"]
    ] == ["fixture-unsafe-summary", "fixture-failed", "fixture-decided"]
    assert [
        item["run_id"] for item in responses[4]["result"]["structuredContent"]["runs"]
    ] == ["fixture-failed", "fixture-stale-imported"]
    assert [
        item["run_id"] for item in responses[5]["result"]["structuredContent"]["runs"]
    ] == ["fixture-stale-imported"]
    assert responses[5]["result"]["structuredContent"]["runs"][0]["stale"] is True
    assert responses[6]["result"]["structuredContent"]["runs"] == listed["runs"]
    assert responses[7]["result"]["structuredContent"] == {
        "runs": [listed["runs"][0]],
        "truncated": True,
    }
    assert responses[8]["result"]["structuredContent"]["run"]["revision"] == 2
    assert all(response["result"]["isError"] for response in responses[9:17])
    assert responses[17]["result"]["structuredContent"]["run"]["failure"] == {
        "code": "failed"
    }
    assert "token leaked" not in json.dumps(responses[17])
    assert responses[18]["result"]["structuredContent"]["run"]["stale"] is False
    assert responses[19]["result"]["structuredContent"]["truncated"] is False
    assert len(responses[19]["result"]["structuredContent"]["runs"]) == 5
    assert all(response["result"]["isError"] for response in responses[20:29])


def _check_run_limit(meta: dict[str, Any]) -> None:
    with tempfile.TemporaryDirectory(
        prefix="posttrain-mcp-too-many-runs-"
    ) as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        _copy_server(server)
        runs = root / "runs"
        runs.mkdir()
        for index in range(501):
            (runs / f"empty-{index:03d}").mkdir()
        response = _run_server(_factory_run_requests(meta)[:1], server, FACTORY_OPT_IN)[
            0
        ]
        assert response["result"]["isError"] is True


def _check_missing_run_directory(meta: dict[str, Any]) -> None:
    with tempfile.TemporaryDirectory(prefix="posttrain-mcp-no-runs-") as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        _copy_server(server)
        response = _run_server(_factory_run_requests(meta)[:1], server, FACTORY_OPT_IN)[
            0
        ]
        assert response["result"]["structuredContent"] == {
            "runs": [],
            "truncated": False,
        }


def _write_fixture_server(root: Path) -> Path:
    server = root / "scripts/mcp/server.py"
    server.parent.mkdir(parents=True)
    _copy_server(server)
    return server


def _check_unusable_run_directories(meta: dict[str, Any]) -> None:
    for kind in ("symlink", "file"):
        with tempfile.TemporaryDirectory(prefix="posttrain-mcp-bad-runs-") as directory:
            root = Path(directory)
            server = _write_fixture_server(root)
            runs = root / "runs"
            if kind == "symlink":
                outside = root / "outside"
                outside.mkdir()
                runs.symlink_to(outside, target_is_directory=True)
            else:
                runs.write_text("not a directory", encoding="utf-8")
            response = _run_server(
                _factory_run_requests(meta)[:1], server, FACTORY_OPT_IN
            )[0]
            assert response["result"]["isError"] is True


def _check_invalid_status_files(meta: dict[str, Any]) -> None:
    with tempfile.TemporaryDirectory(
        prefix="posttrain-mcp-invalid-status-"
    ) as directory:
        root = Path(directory)
        server = _write_fixture_server(root)
        runs = root / "runs"
        runs.mkdir()
        oversized = runs / "fixture-oversized"
        oversized.mkdir()
        (oversized / "run-status.json").write_text(" " * 16_385, encoding="utf-8")
        directory_status = runs / "fixture-directory-status"
        directory_status.mkdir()
        (directory_status / "run-status.json").mkdir()
        requests = [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "_meta": meta,
                "params": {
                    "name": "get_factory_run",
                    "arguments": {"run_id": run_id},
                },
            }
            for index, run_id in enumerate(
                ("fixture-oversized", "fixture-directory-status"), start=1
            )
        ]
        responses = _run_server(requests, server, FACTORY_OPT_IN)
        assert all(response["result"]["isError"] for response in responses)


def _check_factory_runs() -> None:
    meta = _modern_requests()[0]["_meta"]
    with tempfile.TemporaryDirectory(prefix="posttrain-mcp-runs-") as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        _copy_server(server)
        _seed_factory_run_fixtures(root)
        requests = _factory_run_requests(meta)
        list_request = {**_modern_requests()[1], "id": 100}
        factory_tools = {"read_factory"}
        disabled = _run_server([list_request, requests[0], requests[8]], server)
        disabled_tools = {tool["name"] for tool in disabled[0]["result"]["tools"]}
        assert disabled_tools.isdisjoint(factory_tools)
        for response in disabled[1:]:
            assert response["result"]["isError"] is True
            assert response["result"]["content"] == [
                {"type": "text", "text": "Unknown tool."}
            ]
        enabled = _run_server([list_request, *requests], server, FACTORY_OPT_IN)
        enabled_tools = {tool["name"] for tool in enabled[0]["result"]["tools"]}
        assert enabled_tools == disabled_tools | factory_tools
        assert len(enabled_tools) == DEFAULT_TOOL_COUNT + 1
        _assert_factory_run_responses(enabled[1:])

        legacy_requests = [
            {
                "jsonrpc": "2.0",
                "id": 100,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25"},
            },
            {"jsonrpc": "2.0", "id": 101, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 102,
                "method": "tools/call",
                "params": requests[8]["params"],
            },
        ]
        legacy_disabled = _run_server(legacy_requests, server)
        assert len(legacy_disabled[1]["result"]["tools"]) == DEFAULT_TOOL_COUNT
        assert legacy_disabled[2]["result"]["isError"] is True
        legacy_enabled = _run_server(legacy_requests, server, FACTORY_OPT_IN)
        assert legacy_enabled[0]["result"]["protocolVersion"] == "2025-11-25"
        assert {
            tool["name"] for tool in legacy_enabled[1]["result"]["tools"]
        } == enabled_tools
        assert (
            legacy_enabled[2]["result"]["structuredContent"]["run"]["run_id"]
            == "fixture-active"
        )
    _check_run_limit(meta)
    _check_missing_run_directory(meta)
    _check_unusable_run_directories(meta)
    _check_invalid_status_files(meta)


def _seed_factory_scorecard_receipts(
    root: Path, run_id: str, suite: str, score: float
) -> Path:
    run = root / "runs" / run_id
    run.mkdir(parents=True)
    baseline = {"score": 0.25, "suite": "suite-a", "passed": False}
    candidate = {
        "score": score,
        "suite": suite,
        "passed": True,
        "latencyMs": 12.5,
        "peakRssMb": 640,
        "tokensPerSecond": 21,
        "command": "private-command-marker",
        "modelId": "private-model-marker",
        "notes": "private-notes-marker",
    }
    (run / "eval-baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
    (run / "eval-candidate.json").write_text(json.dumps(candidate), encoding="utf-8")
    return run


def _check_factory_scorecards() -> None:
    meta = _modern_requests()[0]["_meta"]
    tool = "get_factory_run_scorecard"
    with tempfile.TemporaryDirectory(prefix="posttrain-mcp-scorecards-") as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        _copy_server(server)

        comparable = _seed_factory_scorecard_receipts(
            root, "fixture-comparable", "suite-a", 0.75
        )
        (comparable / "decision.json").write_text(
            json.dumps({"decision": "ship", "reason": "private-reason-marker"}),
            encoding="utf-8",
        )
        _seed_factory_scorecard_receipts(root, "fixture-other-suite", "suite-b", 0.75)
        _seed_factory_scorecard_receipts(
            root, "fixture-infinite", "suite-a", float("inf")
        )
        linked = root / "runs" / "fixture-linked"
        linked.mkdir()
        (linked / "eval-baseline.json").symlink_to(comparable / "eval-baseline.json")
        (linked / "eval-candidate.json").symlink_to(comparable / "eval-candidate.json")

        listing = _modern_requests()[1]
        requests = [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "params": {"name": tool, "arguments": {"run_id": run_id}},
                "_meta": meta,
            }
            for index, run_id in enumerate(
                (
                    "fixture-comparable",
                    "fixture-other-suite",
                    "fixture-infinite",
                    "fixture-linked",
                    "../runs",
                ),
                start=20,
            )
        ]
        disabled = _run_server([listing, requests[0]], server, FACTORY_OPT_IN)
        assert tool not in {entry["name"] for entry in disabled[0]["result"]["tools"]}
        assert disabled[1]["result"]["isError"] is True

        enabled = _run_server(
            [listing, *requests], server, FACTORY_OPT_IN, "--local-factory-scorecards"
        )
        names = {entry["name"] for entry in enabled[0]["result"]["tools"]}
        assert tool in names and len(names) == DEFAULT_TOOL_COUNT + 2
        expected = {
            "run_id": "fixture-comparable",
            "baseline": {"score": 0.25, "passed": False},
            "candidate": {
                "score": 0.75,
                "passed": True,
                "latency_ms": 12.5,
                "peak_rss_mb": 640,
                "tokens_per_second": 21,
            },
            "same_declared_suite": True,
            "score_delta": 0.5,
            "decision": "ship",
        }
        assert enabled[1]["result"]["structuredContent"] == expected
        different = enabled[2]["result"]["structuredContent"]
        assert different["same_declared_suite"] is False
        assert different["score_delta"] is None and different["decision"] is None
        assert all(reply["result"]["isError"] is True for reply in enabled[3:])
        assert "private-" not in json.dumps(enabled[1:])

        legacy = _run_server(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 100,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-11-25"},
                },
                {key: value for key, value in requests[0].items() if key != "_meta"},
            ],
            server,
            "--local-factory-scorecards",
        )
        assert legacy[1]["result"]["structuredContent"] == expected


def _check_native_model_compatibility() -> None:
    import native_model_check

    tool_name = "check_model_compatibility"
    listing = _modern_requests()[1]
    meta = listing["_meta"]
    with tempfile.TemporaryDirectory(prefix="posttrain-model-check-") as directory:
        cli = Path(directory) / "posttrainllm-cli"
        cli.write_text(
            f"#!{sys.executable}\n"
            """import json, os, sys, time
assert sys.argv[1] == 'model-check' and sys.argv[3] == '--json'
assert set(os.environ) <= {'PATH', 'LANG', 'LC_CTYPE', '__CF_USER_TEXT_ENCODING'}
model = sys.argv[2]
if model == 'owner/oversized':
    print('x' * 100_000)
    sys.exit(0)
if model == 'owner/slow':
    time.sleep(30)
    sys.exit(1)
manual = '--ram-gb' in sys.argv
if manual:
    assert sys.argv[4:] == ['--chip', 'Apple M4', '--ram-gb', '24', '--disk-gb', '200', '--macos', '26.1']
print(json.dumps({
    'schema_version': 2,
    'verdict': 'changes_required',
    'model': {'id': 'owner/model', 'revision': 'main'},
    'environment': {
        'source': 'manual' if manual else 'detected',
        'runtimes': [{'name': 'mlx', 'found': True, 'detail': 'private-local-path'}],
    },
    'operations': [{'operation': 'load', 'status': 'unverified'}],
    'execution_stages': [{'stage': 'download', 'status': 'pending'}],
    'verification_receipt': {'stderr': 'private-receipt'},
    'agent_prompt': 'private-raw-prompt',
}))
""",
            encoding="utf-8",
        )
        cli.chmod(0o700)
        requests = [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "_meta": meta,
                "params": {"name": tool_name, "arguments": arguments},
            }
            for index, arguments in enumerate(
                (
                    {"model": "owner/model"},
                    {
                        "model": "https://huggingface.co/owner/model/tree/main",
                        "chip": "Apple M4",
                        "ram_gb": 24,
                        "disk_gb": 200,
                        "macos": "26.1",
                    },
                    {"model": "https://huggingface.co@elsewhere.invalid/owner/model"},
                    {
                        "model": "https://huggingface.co/owner/model/blob/main/%2e%2e/model.gguf"
                    },
                    {"model": "owner/model", "chip": "--help"},
                    {"model": "owner/model", "download": True},
                    {"model": "owner/oversized"},
                ),
                start=50,
            )
        ]
        disabled = _run_server([listing, requests[0]])
        assert tool_name not in {
            entry["name"] for entry in disabled[0]["result"]["tools"]
        }
        assert disabled[1]["result"]["isError"] is True
        enabled = _run_server(
            [listing, *requests], SERVER, "--native-model-check-cli", str(cli)
        )
        names = {entry["name"] for entry in enabled[0]["result"]["tools"]}
        assert tool_name in names
        assert all("structuredContent" in reply["result"] for reply in enabled[1:3]), (
            enabled[1:3]
        )
        local, manual = (reply["result"]["structuredContent"] for reply in enabled[1:3])
        assert local["environment"]["source"] == "detected"
        assert manual["environment"]["source"] == "manual"
        assert local["operations"][0]["status"] == "unverified"
        assert all(reply["result"]["isError"] is True for reply in enabled[3:])
        assert "private-" not in json.dumps(enabled)

        timeout = native_model_check.TIMEOUT_SECONDS
        try:
            native_model_check.TIMEOUT_SECONDS = 0.1
            native_model_check.check(cli, {"model": "owner/slow"})
        except native_model_check.CheckError as exc:
            assert "timed out" in str(exc)
        else:
            raise AssertionError("Native checker exceeded its deadline.")
        finally:
            native_model_check.TIMEOUT_SECONDS = timeout


def _check_inference_trace_tool() -> None:
    meta = _modern_requests()[0]["_meta"]
    span = {"name": "prefill_full", "startMs": 0, "durationMs": 18.5}
    token = {"index": 0, "modelMs": 4, "constraintMs": 1, "decodeMs": 0.5}
    trace = {
        "totalMs": 125.25,
        "promptTokens": 70,
        "generatedTokens": 14,
        "cache": {"enabled": True, "hit": False, "prefixTokens": 0},
        "spans": [
            span,
            {**span, "durationMs": 3.5},
            {**span, "name": "PRIVATE-SPAN-NAME", "durationMs": 8},
        ],
        "tokens": [{**token, "index": index, "modelMs": index} for index in range(14)],
        "requestId": "PRIVATE-REQUEST",
        "model": "PRIVATE-MODEL",
        "route": "PRIVATE-ROUTE",
    }
    empty = {**trace, "totalMs": 100, "spans": [], "tokens": [], "generatedTokens": 0}
    invalid = [
        {**trace, "totalMs": float("inf")},
        {**trace, "promptTokens": True},
        {**trace, "tokens": [token, token]},
        {**trace, "tokens": [{**token, "constraintMs": -1}]},
        {**trace, "spans": [span] * 4097},
    ]
    tool = "summarize_inference_trace"
    calls = [
        (tool, {"trace_json": json.dumps(item)}) for item in [trace, empty, *invalid]
    ]
    calls += [
        (tool, {"trace_json": "/private/trace.json"}),
        (tool, {"trace_json": "é" * 256_001}),
        (tool, {"trace_json": "[" * 80 + "]" * 80}),
        (tool, {"trace_json": json.dumps(trace), "path": "/private/trace.json"}),
    ]
    results = [
        response["result"] for response in _call_snapshot_tools(SERVER, meta, calls)
    ]
    summary = results[0]["structuredContent"]["summary"]
    assert summary["budget_ms"] == 100 and summary["over_budget_ms"] == 25.25
    assert summary["cache"] == {"enabled": True, "hit": False, "prefix_tokens": 0}
    assert summary["prompt_tokens"] == 70 and summary["generated_tokens"] == 14
    assert summary["stages"] == [
        {"name": "tokens.model", "duration_ms": 91},
        {"name": "prefill_full", "duration_ms": 22},
        {"name": "tokens.constraint", "duration_ms": 14},
        {"name": "other", "duration_ms": 8},
        {"name": "tokens.decode", "duration_ms": 7},
    ]
    slow = summary["slowest_tokens"]
    assert summary["token_timing_count"] == 14
    assert [token["index"] for token in slow] == list(range(13, 1, -1))
    assert slow[0] == {
        "index": 13,
        "model_ms": 13,
        "constraint_ms": 1,
        "decode_ms": 0.5,
        "total_ms": 14.5,
    }
    assert "PRIVATE-" not in json.dumps(results)
    empty_summary = results[1]["structuredContent"]["summary"]
    assert empty_summary["token_timing_count"] == empty_summary["over_budget_ms"] == 0
    assert empty_summary["stages"] == empty_summary["slowest_tokens"] == []
    assert all(reply.get("isError") is True for reply in results[2:])


def _eval_compare_fixture_cli(cli: Path) -> None:
    cli.write_text(
        f"#!{sys.executable}\n"
        """import json, os, sys
assert set(os.environ) <= {'PATH', 'LANG', 'LC_CTYPE', '__CF_USER_TEXT_ENCODING'}
assert sys.argv[1] == 'eval-compare' and sys.argv[3] == '--by' and len(sys.argv) == 5
assert sys.argv[2].startswith('/dev/fd/')
with open(sys.argv[2]) as supplied:
    assert os.fstat(supplied.fileno()).st_nlink == 0
    rows = [json.loads(line) for line in supplied]
assert 'PRIVATE-' not in json.dumps(rows)
assert all(not row['model_path'] and 'protocol' not in row for row in rows)
assert rows[0]['pass_stats']['n'] == 2
print(sys.argv[4], ' '.join(f"{row['score']:.3f}" for row in rows))
""",
        encoding="utf-8",
    )
    cli.chmod(0o700)


def _check_native_eval_compare() -> None:
    listing = _modern_requests()[1]
    row = {
        "model_name": "Lab",
        "task": "fixture",
        "metric": "accuracy",
        "baseline": True,
        "score": 0.60,
        "n_examples": 20,
        "model_step": 100,
        "model_path": "PRIVATE-MODEL",
        "run_id": "PRIVATE-ID",
        "protocol": {"label": "PRIVATE-PROTOCOL"},
        "pass_stats": {
            "n": 2,
            "trialScores": [0.55, 0.65],
            "mean": 0.60,
            "stdev": 0.07,
            "stderr": 0.05,
            "ci95Low": 0.50,
            "ci95High": 0.70,
        },
    }
    candidate = {**row, "baseline": False, "score": 0.75, "model_step": 200}
    other = {**candidate, "model_name": "Other"}
    primary, second = json.dumps(row), json.dumps(candidate)
    calls = [
        {"jsonl": primary, "second_jsonl": second},
        {"jsonl": primary, "second_jsonl": second, "group_by": "task"},
        {
            "jsonl": f"{primary}\n{second}\n{json.dumps(other)}",
            "group_by": "step",
            "model": "Lab",
        },
        {"jsonl": primary, "second_jsonl": json.dumps(other), "group_by": "step"},
        {"jsonl": primary, "second_jsonl": json.dumps({**row, "metric": "f1"})},
        {"jsonl": primary, "group_by": "arbitrary-command"},
        {"jsonl": primary, "model": "Lab"},
        {"jsonl": "/private/results.jsonl"},
        {"jsonl": primary, "input_path": "/private/results.jsonl"},
        {"jsonl": f"{primary}\n" * 513},
        {"jsonl": primary, "second_jsonl": "é" * 256_000},
        {"jsonl": json.dumps({**row, "score": float("inf")})},
    ]
    requests = [
        {
            "jsonrpc": "2.0",
            "id": index,
            "method": "tools/call",
            "_meta": listing["_meta"],
            "params": {"name": "compare_eval_results", "arguments": args},
        }
        for index, args in enumerate(calls, start=60)
    ]
    assert _run_server([requests[0]])[0]["result"]["isError"] is True
    if not Path("/dev/fd").is_dir():
        return
    with tempfile.TemporaryDirectory(prefix="posttrain-eval-compare-") as directory:
        cli = Path(directory) / "posttrainllm-cli"
        _eval_compare_fixture_cli(cli)
        enabled = _run_server(
            [listing, *requests], SERVER, "--native-model-check-cli", str(cli)
        )
        names = {entry["name"] for entry in enabled[0]["result"]["tools"]}
        assert {
            "check_model_compatibility",
            "compare_eval_results",
            "evaluate_frozen_gate",
        } <= names
        assert len(names) == DEFAULT_TOOL_COUNT + 3
        replies = enabled[1:]
    model, task, step = (reply["result"]["structuredContent"] for reply in replies[:3])
    assert model == {
        "group_by": "model",
        "input_rows": 2,
        "compared_rows": 2,
        "report": "model 0.600 0.750",
    }
    assert task["report"] == "task 0.600 0.750"
    assert step["input_rows"] == 3 and step["compared_rows"] == 2
    assert step["report"] == "step 0.600 0.750"
    assert all(reply["result"].get("isError") for reply in replies[3:])
    assert "PRIVATE-" not in json.dumps(replies)


def _native_eval_gate_cases():
    baseline = {
        "task": "bfcl",
        "metric": "accuracy",
        "score": 0.82,
        "model_path": "PRIVATE-MODEL",
    }
    other = {"task": "tau", "metric": "pass@1", "score": 0.75, "subtask": "slice"}
    baseline_jsonl = "\n".join(map(json.dumps, (baseline, other)))
    spec = {
        "baseline": "/private/original-baseline.jsonl",
        "suites": [
            {"name": "BFCL", "task": "bfcl", "command": ["/private/original-command"]},
            {"name": "tau", "threshold": 3},
        ],
    }
    supplied = {
        "baseline_jsonl": baseline_jsonl,
        "candidate_jsonl": baseline_jsonl,
        "gate_spec_json": json.dumps(spec),
    }
    return [
        supplied,
        {
            **supplied,
            "candidate_jsonl": json.dumps({**baseline, "score": 0.6})
            + "\n"
            + json.dumps(other),
        },
        {**supplied, "candidate_jsonl": json.dumps(baseline)},
        {**supplied, "passes": 3},
        {**supplied, "candidate_jsonl": json.dumps({**baseline, "metric": "f1"})},
        {**supplied, "baseline_jsonl": baseline_jsonl + "\n" + json.dumps(baseline)},
        {
            **supplied,
            "candidate_jsonl": json.dumps({**baseline, "score": float("nan")}),
        },
        {**supplied, "baseline_jsonl": "/private/model.jsonl"},
        {
            **supplied,
            "gate_spec_json": json.dumps(
                {"suites": [{"name": "bfcl", "threshold": -1}]}
            ),
        },
        {**supplied, "candidate_jsonl": "é" * 256_001},
    ]


def _check_native_eval_gate() -> None:
    listing = _modern_requests()[1]
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 200 + i,
            "method": "tools/call",
            "_meta": listing["_meta"],
            "params": {"name": "evaluate_frozen_gate", "arguments": arguments},
        }
        for i, arguments in enumerate(_native_eval_gate_cases())
    ]
    assert _run_server([requests[0]])[0]["result"]["isError"] is True
    with tempfile.TemporaryDirectory(prefix="posttrain-gate-smoke-") as directory:
        cli = Path(directory) / "posttrainllm-cli"
        cli.write_text(
            f"#!{sys.executable}\n"
            """import json, os, sys
from pathlib import Path
assert sys.argv[1:6] == ['eval-gate', '--spec', 'gate.json', '--candidate', 'candidate.jsonl']
assert sys.argv[6] == '--passes'
assert sys.argv[8:] == ['--out', 'gate-result.json']
assert set(os.environ) <= {'PATH', 'LANG', 'LC_CTYPE', '__CF_USER_TEXT_ENCODING'}
assert Path.cwd() != Path(sys.argv[0]).parent
assert all(word not in Path('gate.json').read_text() for word in ('private', 'command'))
assert json.loads(Path('gate.json').read_text())['baseline'] == 'baseline.jsonl'
assert 'PRIVATE-' not in Path('baseline.jsonl').read_text()
assert 'PRIVATE-' not in Path('candidate.jsonl').read_text()
rows = [json.loads(line) for line in Path('candidate.jsonl').read_text().splitlines()]
passed = all(row['score'] >= 0.75 for row in rows)
missing = sum(row['metric'] == 'f1' for row in rows)
Path('gate-result.json').write_text(json.dumps({
    'passed': passed, 'missingCount': missing, 'suites': rows
}))
sys.exit(0 if passed else 1)
""",
            encoding="utf-8",
        )
        cli.chmod(0o700)
        replies = _run_server(requests, SERVER, "--native-model-check-cli", str(cli))
    passed, failed, omitted, trials, mismatch = (
        reply["result"]["structuredContent"] for reply in replies[:5]
    )
    assert passed["outcome"] == "pass" and passed["evidence_complete"]
    assert failed["outcome"] == "fail" and failed["evidence_complete"]
    assert omitted["outcome"] == "incomplete" and omitted["native_report"]["passed"]
    assert omitted["evidence_gaps"]["missing_candidate_slices"] == [
        {"task": "tau", "subtask": "slice", "metric": "pass@1"},
    ]
    assert trials["outcome"] == "incomplete"
    assert len(trials["evidence_gaps"]["insufficient_candidate_trials"]) == 2
    assert mismatch["outcome"] == "incomplete"
    assert mismatch["evidence_gaps"]["missing_baseline_slices"][0]["metric"] == "f1"
    assert len(passed["baseline_sha256"]) == 64
    assert all(reply["result"].get("isError") for reply in replies[5:])
    assert "PRIVATE-" not in json.dumps(replies)


def _seed_gallery_sample_fixture(root: Path) -> tuple[Path, str]:
    server = root / "scripts/mcp/server.py"
    server.parent.mkdir(parents=True)
    for source in SERVER.parent.glob("*.py"):
        target = server.parent / source.name
        target.write_bytes(source.read_bytes())

    gallery = root / "browser/public/gallery"
    gallery.mkdir(parents=True)
    weights = b"committed fixture"
    model = gallery / "fixture.bin"
    model.write_bytes(weights)
    (gallery / "manifest.json").write_text(
        json.dumps(
            {
                "models": [
                    {
                        "id": "fixture",
                        "file": model.name,
                        "fileBytes": len(weights),
                    },
                    {
                        "id": "flagship-huge",
                        "file": "flagship-huge.tinygpt",
                    },
                    {
                        "id": "remote",
                        "file": "remote.bin",
                        "fileBytes": len(weights),
                        "url": "https://example.invalid/remote",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-C", str(root), *args], stderr=subprocess.DEVNULL, text=True
        ).strip()

    git("init")
    git(
        "remote",
        "add",
        "origin",
        "https://github.com/PostTrainLLM/posttrainllm.git",
    )
    git("config", "user.email", "fixture@example.com")
    git("config", "user.name", "Gallery sample fixture")
    git("add", ".")
    git("commit", "-m", "Published gallery fixture")
    revision = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/main", revision)
    model.write_bytes(b"different dirty weights")
    return server, revision


def _write_gallery_sample_fixture_cli(cli: Path) -> None:
    cli.write_text(
        f"#!{sys.executable}\n"
        """import json, os, stat, sys
from pathlib import Path
assert set(os.environ) <= {'PATH', 'LANG', 'LC_CTYPE', '__CF_USER_TEXT_ENCODING'}
assert sys.argv[1] == 'sample' and sys.argv[3:] == ['--json-stdin', '--temperature', '0']
assert stat.S_ISSOCK(os.fstat(0).st_mode)
assert Path(sys.argv[2]).read_bytes() == b'committed fixture'
request = json.load(sys.stdin)
assert request['prompt'] in {'PRIVATE-PROMPT', 'invalid native output'}
assert request['prompt'] not in ' '.join(sys.argv)
assert request['max_tokens'] == 4
if request['prompt'] == 'invalid native output':
    print('PRIVATE-DIAGNOSTIC')
else:
    print(json.dumps({'text': 'test', 'generated_tokens': 4, 'private': request['prompt']}))
""",
        encoding="utf-8",
    )
    cli.chmod(0o700)


def _check_native_gallery_sample() -> None:
    with tempfile.TemporaryDirectory(
        prefix="posttrain-gallery-sample-test-"
    ) as directory:
        root = Path(directory)
        server, revision = _seed_gallery_sample_fixture(root)
        cli = root / "trusted-cli"
        _write_gallery_sample_fixture_cli(cli)

        listing = _modern_requests()[1]
        known = {"model_id": "fixture", "prompt": "PRIVATE-PROMPT", "max_tokens": 4}
        cases = [
            known,
            {**known, "model_id": "../fixture"},
            {**known, "model_id": "remote"},
            {**known, "model_id": "flagship-huge"},
            {**known, "max_tokens": 65},
            {**known, "prompt": "é" * 257},
            {**known, "path": "runs/private"},
            {**known, "prompt": "invalid native output"},
        ]
        calls = [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "_meta": listing["_meta"],
                "params": {"name": "sample_gallery_model", "arguments": arguments},
            }
            for index, arguments in enumerate(cases, start=91)
        ]
        cli_args = ("--native-model-check-cli", str(cli))
        disabled = _run_server([listing, calls[0]], server, *cli_args)
        assert "sample_gallery_model" not in {
            t["name"] for t in disabled[0]["result"]["tools"]
        }
        assert disabled[1]["result"]["isError"] is True
        result = _run_server(
            [listing, *calls], server, *cli_args, "--native-gallery-sampling"
        )
        exposed = [
            t
            for t in result[0]["result"]["tools"]
            if t["name"] == "sample_gallery_model"
        ]
        assert len(exposed) == 1 and exposed[0]["annotations"]["readOnlyHint"] is True
        assert "flagship-huge" in exposed[0]["description"]
        assert not result[1]["result"].get("isError"), result[1]["result"]
        success = result[1]["result"]["structuredContent"]
        assert success == {
            "model_id": "fixture",
            "text": "test",
            "generated_tokens": 4,
            "revision": revision,
            "source": f"https://github.com/PostTrainLLM/posttrainllm/blob/{revision}/browser/public/gallery/fixture.bin",
        }
        assert all(reply["result"]["isError"] for reply in result[2:])
        assert "PRIVATE-" not in json.dumps(result)


def main() -> int:
    _check_modern()
    _check_grouped_calls()
    _check_current_protocol_envelope()
    _check_training_log_tool()
    _check_training_log_comparison()
    _check_inference_trace_tool()
    _check_legacy()
    _check_factory_runs()
    _check_factory_scorecards()
    _check_native_model_compatibility()
    _check_native_eval_compare()
    _check_native_eval_gate()
    _check_native_gallery_sample()
    _check_evidence_snapshot()
    print(
        "MCP stdio smoke passed: catalog reads, public evidence isolation, invalid input rejection, and both protocols"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
