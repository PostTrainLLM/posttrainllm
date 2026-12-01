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
        "list_factory_runs",
        "get_factory_run",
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
    ]
    legacy_responses = _run_server(requests)
    assert legacy_responses[0]["result"]["protocolVersion"] == "2025-11-25"
    assert len(legacy_responses[1]["result"]["tools"]) == 13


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


def _check_factory_runs() -> None:
    with tempfile.TemporaryDirectory(prefix="posttrain-mcp-runs-") as directory:
        root = Path(directory)
        server = root / "scripts/mcp/server.py"
        server.parent.mkdir(parents=True)
        server.write_bytes(SERVER.read_bytes())
        runs = root / "runs"
        runs.mkdir()
        active = runs / "fixture-active"
        active.mkdir()
        (active / "config.json").write_text(
            '{"secret":"config must never be read or returned"}', encoding="utf-8"
        )
        (active / "run-status.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "runId": "fixture-active",
                    "revision": 2,
                    "phase": "training",
                    "updatedAt": "2099-01-01T00:00:00Z",
                    "lastTransition": {"source": "test", "command": "private command"},
                    "failure": None,
                    "imported": False,
                }
            ),
            encoding="utf-8",
        )
        failed = runs / "fixture-failed"
        failed.mkdir()
        (failed / "run-status.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "run_id": "fixture-failed",
                    "revision": 1,
                    "phase": "failed",
                    "updated_at": "2099-01-02T00:00:00Z",
                    "last_transition": {"source": "test", "command": "private command"},
                    "failure": {
                        "code": "evaluation-failed",
                        "summary": "Evaluation gate failed.",
                    },
                    "imported": True,
                }
            ),
            encoding="utf-8",
        )
        stale = runs / "fixture-stale-imported"
        stale.mkdir()
        (stale / "run-status.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "run_id": "fixture-stale-imported",
                    "revision": 1,
                    "phase": "training",
                    "updated_at": "2000-01-01T00:00:00Z",
                    "failure": None,
                    "imported": True,
                }
            ),
            encoding="utf-8",
        )
        escaped = root / "outside"
        escaped.mkdir()
        (escaped / "run-status.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "runId": "fixture-link",
                    "revision": 1,
                    "phase": "training",
                    "updatedAt": "2099-01-04T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )
        (escaped / "status-link.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "runId": "fixture-status-link",
                    "revision": 1,
                    "phase": "training",
                    "updatedAt": "2099-01-05T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )
        (runs / "fixture-link").symlink_to(escaped, target_is_directory=True)
        (active / "other.json").write_text("PRIVATE FILE", encoding="utf-8")
        unsafe = runs / "fixture-unsafe-summary"
        unsafe.mkdir()
        (unsafe / "run-status.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "run_id": "fixture-unsafe-summary",
                    "revision": 1,
                    "phase": "failed",
                    "updated_at": "2099-01-03T00:00:00Z",
                    "failure": {"code": "failed", "summary": "token leaked"},
                }
            ),
            encoding="utf-8",
        )
        (runs / "fixture-status-link").mkdir()
        (runs / "fixture-status-link" / "run-status.json").symlink_to(
            escaped / "status-link.json"
        )
        malformed = runs / "fixture-malformed-phase"
        malformed.mkdir()
        (malformed / "run-status.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "run_id": "fixture-malformed-phase",
                    "revision": 1,
                    "phase": [],
                    "updated_at": "2099-01-06T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )
        boolean_schema = runs / "fixture-boolean-schema"
        boolean_schema.mkdir()
        (boolean_schema / "run-status.json").write_text(
            json.dumps(
                {
                    "schemaVersion": True,
                    "runId": "fixture-boolean-schema",
                    "revision": 1,
                    "phase": "training",
                    "updatedAt": "2099-01-08T00:00:00Z",
                }
            ),
            encoding="utf-8",
        )
        boundary_time = runs / "fixture-boundary-time"
        boundary_time.mkdir()
        (boundary_time / "run-status.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "run_id": "fixture-boundary-time",
                    "revision": 1,
                    "phase": "failed",
                    "updated_at": "9999-12-31T23:59:59-01:00",
                    "failure": {"code": "timestamp-invalid", "summary": "private text"},
                }
            ),
            encoding="utf-8",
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

        meta = _modern_requests()[0]["_meta"]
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
            ("list_factory_runs", {"filter": "../../"}),
            ("get_factory_run", {"run_id": "fixture-link"}),
            ("get_factory_run", {"run_id": "fixture-status-link"}),
            ("get_factory_run", {"run_id": "fixture-malformed-phase"}),
            ("get_factory_run", {"run_id": "fixture-boolean-schema"}),
            ("get_factory_run", {"run_id": "fixture-boundary-time"}),
            ("list_factory_runs", {"filter": "invalid"}),
            ("get_factory_run", {"run_id": "fixture-unsafe-summary"}),
        ]
        requests = [
            {
                "jsonrpc": "2.0",
                "id": index,
                "method": "tools/call",
                "_meta": meta,
                "params": {"name": name, "arguments": arguments},
            }
            for index, (name, arguments) in enumerate(calls, start=1)
        ]
        responses = _run_server(requests, server)
        listed = responses[0]["result"]["structuredContent"]
        assert [item["run_id"] for item in listed["runs"]] == [
            "fixture-unsafe-summary",
            "fixture-failed",
            "fixture-active",
            "fixture-stale-imported",
        ]
        assert listed["runs"][0]["failure"] == {"code": "failed"}
        assert listed["runs"][1]["failure"] == {"code": "evaluation-failed"}
        assert all("summary" not in item.get("failure", {}) for item in listed["runs"])
        assert all(
            "config" not in json.dumps(item)
            and "private command" not in json.dumps(item)
            and "token leaked" not in json.dumps(item)
            for item in listed["runs"]
        )
        assert (
            responses[1]["result"]["structuredContent"]["runs"][0]["run_id"]
            == "fixture-unsafe-summary"
        )
        assert [
            item["run_id"]
            for item in responses[2]["result"]["structuredContent"]["runs"]
        ] == [
            "fixture-active",
            "fixture-stale-imported",
        ]
        assert [
            item["run_id"]
            for item in responses[3]["result"]["structuredContent"]["runs"]
        ] == [
            "fixture-unsafe-summary",
            "fixture-failed",
        ]
        assert [
            item["run_id"]
            for item in responses[4]["result"]["structuredContent"]["runs"]
        ] == ["fixture-failed", "fixture-stale-imported"]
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

        with tempfile.TemporaryDirectory(
            prefix="posttrain-mcp-too-many-runs-"
        ) as overflow:
            overflow_root = Path(overflow)
            overflow_server = overflow_root / "scripts/mcp/server.py"
            overflow_server.parent.mkdir(parents=True)
            overflow_server.write_bytes(SERVER.read_bytes())
            overflow_runs = overflow_root / "runs"
            overflow_runs.mkdir()
            for index in range(501):
                (overflow_runs / f"empty-{index:03d}").mkdir()
            too_many = _run_server(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "_meta": meta,
                        "params": {"name": "list_factory_runs", "arguments": {}},
                    }
                ],
                overflow_server,
            )[0]
            assert too_many["result"]["isError"] is True

        with tempfile.TemporaryDirectory(prefix="posttrain-mcp-no-runs-") as missing:
            missing_root = Path(missing)
            missing_server = missing_root / "scripts/mcp/server.py"
            missing_server.parent.mkdir(parents=True)
            missing_server.write_bytes(SERVER.read_bytes())
            missing_runs = _run_server(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "_meta": meta,
                        "params": {
                            "name": "list_factory_runs",
                            "arguments": {"filter": "all"},
                        },
                    }
                ],
                missing_server,
            )[0]
            assert missing_runs["result"]["structuredContent"] == {
                "runs": [],
                "truncated": False,
            }
            invalid_filter = _run_server(
                [
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "_meta": meta,
                        "params": {
                            "name": "list_factory_runs",
                            "arguments": {"filter": "invalid"},
                        },
                    }
                ],
                missing_server,
            )[0]
            assert invalid_filter["result"]["isError"] is True


def main() -> int:
    _check_modern()
    _check_legacy()
    _check_factory_runs()
    _check_evidence_snapshot()
    print(
        "MCP stdio smoke passed: catalog reads, public evidence isolation, invalid input rejection, and both protocols"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
