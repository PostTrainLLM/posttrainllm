#!/usr/bin/env python3
"""Bounded end-to-end stdio protocol smoke for the local PostTrainLLM MCP."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "scripts/mcp/server.py"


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
    requests: list[dict[str, object]], server: Path = SERVER
) -> list[dict[str, object]]:
    payload = "".join(json.dumps(request) + "\n" for request in requests)
    proc = subprocess.run(
        [sys.executable, str(server)],
        input=payload,
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
        timeout=5,
    )
    assert not proc.stderr, proc.stderr
    return [json.loads(line) for line in proc.stdout.splitlines()]


def _check_modern() -> None:
    responses = _run_server(_modern_requests())
    assert [r["id"] for r in responses] == list(range(1, 15)), responses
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
        "list_experiments",
        "get_experiment",
        "read_experiment_evidence",
        "browse_studies",
        "browse_learning_artifacts",
        "browse_benchmarks",
        "browse_gallery_leaderboard",
        "summarize_training_log",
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
    assert len(legacy_responses[1]["result"]["tools"]) == 12
    assert (
        legacy_responses[2]["result"]["structuredContent"]["summary"]["status"]
        == "completed"
    )


def _seed_dossier_catalogs(root: Path) -> None:
    for name in (
        "docs/studies/registry.json",
        "docs/learn/artifact-journey.json",
        "browser/public/data/leaderboard.json",
    ):
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((ROOT / name).read_bytes())
    benchmark_data = Path("browser/src/data/benchmarks")
    (root / benchmark_data).mkdir(parents=True)
    for path in (ROOT / benchmark_data).glob("*.json"):
        (root / benchmark_data / path.name).write_bytes(path.read_bytes())


def _check_evidence_snapshot() -> None:
    with tempfile.TemporaryDirectory(prefix="posttrain-mcp-evidence-") as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        server.write_bytes(SERVER.read_bytes())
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
        source.write_text("Unpublished local commit", encoding="utf-8")
        studies = docs / "studies/registry.json"
        studies.write_text('{"studies":[]}', encoding="utf-8")
        git("commit", "-am", "Unpublished replacement")
        git("replace", revision, "HEAD")

        meta = _modern_requests()[0]["_meta"]
        requests = [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "_meta": meta,
                "params": {
                    "name": "read_experiment_evidence",
                    "arguments": {
                        "experiment_id": "fixture",
                        **arguments,
                    },
                },
            }
            for index, arguments in enumerate(
                [
                    {"limit": 6},
                    {"offset": 6},
                    {"source_index": 1},
                    {"source_index": 2},
                    {"source_index": 3},
                    {"source": "../private"},
                ],
                start=1,
            )
        ]
        result = [response["result"] for response in _run_server(requests, server)]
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
        _check_gallery_leaderboard(server, revision, meta)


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


def main() -> int:
    _check_modern()
    _check_training_log_tool()
    _check_legacy()
    _check_evidence_snapshot()
    print(
        "MCP stdio smoke passed: catalog reads, public evidence isolation, invalid input rejection, and both protocols"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
