from __future__ import annotations

import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import native_cli

TOOL_NAME = "evaluate_frozen_gate"
MAX_EVAL_BYTES = 512_000
MAX_SPEC_BYTES = 64_000
MAX_ROWS = 512
MAX_SUITES = 32
MAX_PASSES = 16

TOOL = {
    "name": TOOL_NAME,
    "description": (
        "Apply the installed PostTrainLLM frozen regression gate to supplied baseline "
        "and candidate E0 JSONL and an eval-gate spec. Return the native per-suite verdicts, "
        "input fingerprints and missing evidence. Scores must be normalized to 0–1. "
        "This uses existing results. It takes no file paths and runs no models or suite commands."
    ),
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
    "inputSchema": {
        "type": "object",
        "properties": {
            "baseline_jsonl": {"type": "string", "maxLength": MAX_EVAL_BYTES},
            "candidate_jsonl": {"type": "string", "maxLength": MAX_EVAL_BYTES},
            "gate_spec_json": {"type": "string", "maxLength": MAX_SPEC_BYTES},
            "passes": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_PASSES,
                "default": 1,
                "description": "Number of candidate trials expected per evaluation slice.",
            },
        },
        "required": ["baseline_jsonl", "candidate_jsonl", "gate_spec_json"],
        "additionalProperties": False,
    },
}


class GateInputError(ValueError):
    """A fixed diagnostic for an invalid or incomplete native gate invocation."""


def _label(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 128
        or not value.isprintable()
        or "::" in value
    ):
        raise ValueError
    return value


def _number(value: Any, ceiling: int) -> int | float:
    if type(value) not in (int, float) or not 0 <= value <= ceiling:
        raise ValueError
    return value


def _rows(payload: bytes, role: str) -> list[dict[str, Any]]:
    rows = []
    for line_number, line in enumerate(payload.split(b"\n"), start=1):
        if not line.strip():
            continue
        if len(rows) >= MAX_ROWS:
            raise GateInputError(f"Supply at most {MAX_ROWS} combined evaluation rows.")
        try:
            raw = json.loads(line)
            if not isinstance(raw, dict):
                raise ValueError
            count = raw.get("n_examples", 0)
            if count is None:
                count = 0
            if type(count) is not int or not 0 <= count < 2**63:
                raise ValueError
            subtask = raw.get("subtask")
            row = {
                "task": _label(raw.get("task")),
                "subtask": _label(subtask) if subtask not in (None, "") else None,
                "metric": _label(raw.get("metric")),
                "score": _number(raw.get("score"), 1),
                "n_examples": count,
            }
        except (ValueError, RecursionError):
            raise GateInputError(
                f"Invalid {role} evaluation row on line {line_number}."
            ) from None
        rows.append(row)
    if not rows:
        raise GateInputError(f"Supply at least one {role} evaluation row.")
    return rows


def _spec(payload: bytes) -> dict[str, Any]:
    try:
        raw = json.loads(payload)
        if not isinstance(raw, dict) or not set(raw) <= {
            "baseline",
            "default_threshold",
            "suites",
        }:
            raise ValueError
        suites = raw.get("suites")
        if not isinstance(suites, list) or len(suites) > MAX_SUITES:
            raise ValueError
        selected = []
        for suite in suites:
            if not isinstance(suite, dict) or not set(suite) <= {
                "name",
                "task",
                "threshold",
                "command",
            }:
                raise ValueError
            name = _label(suite.get("name"))
            task = suite.get("task")
            threshold = suite.get("threshold")
            selected.append(
                {
                    "name": name,
                    "task": _label(task) if task is not None else name,
                    "threshold": _number(threshold, 100)
                    if threshold is not None
                    else None,
                }
            )
        if len({suite["task"] for suite in selected}) != len(selected):
            raise ValueError
        default = raw.get("default_threshold")
        return {
            "baseline": "baseline.jsonl",
            "default_threshold": _number(default, 100) if default is not None else None,
            "suites": selected,
        }
    except (ValueError, RecursionError):
        raise GateInputError(
            f"Supply an eval-gate spec with up to {MAX_SUITES} distinct suites and valid percentage-point thresholds."
        ) from None


def _keys(rows: list[dict[str, Any]]) -> Counter[tuple[str, str, str]]:
    return Counter((row["task"], row["subtask"] or "", row["metric"]) for row in rows)


def _slices(keys: set[tuple[str, str, str]]) -> list[dict[str, str | None]]:
    return [
        {"task": task, "subtask": subtask or None, "metric": metric}
        for task, subtask, metric in sorted(keys)
    ]


def _missing_evidence(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    spec: dict[str, Any],
    passes: int,
) -> dict[str, Any]:
    baseline_keys = _keys(baseline)
    if any(count != 1 for count in baseline_keys.values()):
        raise GateInputError(
            "The frozen baseline must have one result per task, subtask, and metric."
        )
    candidate_keys = _keys(candidate)
    tasks = {suite["task"] for suite in spec["suites"]}
    base_selected = {key for key in baseline_keys if not tasks or key[0] in tasks}
    candidate_selected = {key for key in candidate_keys if not tasks or key[0] in tasks}
    return {
        "missing_declared_tasks": sorted(
            tasks - {key[0] for key in base_selected | candidate_selected}
        ),
        "missing_baseline_slices": _slices(candidate_selected - base_selected),
        "missing_candidate_slices": _slices(base_selected - candidate_selected),
        "insufficient_candidate_trials": _slices(
            {key for key in candidate_selected if candidate_keys[key] < passes}
        ),
    }


def _write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, allow_nan=False) + "\n")


def evaluate(cli: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    try:
        baseline_bytes = arguments["baseline_jsonl"].encode("utf-8")
        candidate_bytes = arguments["candidate_jsonl"].encode("utf-8")
        spec_bytes = arguments["gate_spec_json"].encode("utf-8")
    except UnicodeError:
        raise GateInputError("Supply UTF-8 evaluation rows and gate spec.") from None
    if (
        len(baseline_bytes) + len(candidate_bytes) > MAX_EVAL_BYTES
        or len(spec_bytes) > MAX_SPEC_BYTES
    ):
        raise GateInputError(
            "Evaluation rows or gate spec exceed their UTF-8 byte limits."
        )
    baseline, candidate = (
        _rows(baseline_bytes, "baseline"),
        _rows(candidate_bytes, "candidate"),
    )
    if len(baseline) + len(candidate) > MAX_ROWS:
        raise GateInputError(f"Supply at most {MAX_ROWS} combined evaluation rows.")
    spec = _spec(spec_bytes)
    passes = arguments.get("passes", 1)
    gaps = _missing_evidence(baseline, candidate, spec, passes)
    spec_file = json.dumps(spec, sort_keys=True, allow_nan=False)
    with tempfile.TemporaryDirectory(prefix="posttrain-frozen-gate-") as scratch:
        working = Path(scratch)
        _write_rows(working / "baseline.jsonl", baseline)
        _write_rows(working / "candidate.jsonl", candidate)
        (working / "gate.json").write_text(spec_file, encoding="utf-8")
        native_cli.run(
            [
                str(cli),
                "eval-gate",
                "--spec",
                "gate.json",
                "--candidate",
                "candidate.jsonl",
                "--passes",
                str(passes),
                "--out",
                "gate-result.json",
            ],
            working,
            label="Native frozen evaluation gate",
            timeout_seconds=10,
            max_output_bytes=256_000,
            expected_exit_codes=(0, 1),
        )
        with (working / "gate-result.json").open("rb") as f:
            report_bytes = f.read(1_024_001)
    if len(report_bytes) > 1_024_000:
        raise GateInputError("The native gate report exceeded its output limit.")
    report = json.loads(report_bytes)
    if (
        not isinstance(report, dict)
        or type(report.get("passed")) is not bool
        or not isinstance(report.get("suites"), list)
        or type(report.get("missingCount")) is not int
    ):
        raise GateInputError("The installed CLI returned an invalid gate report.")
    incomplete = (
        not report["suites"] or report["missingCount"] > 0 or any(gaps.values())
    )
    outcome = "fail" if not report["passed"] else "incomplete" if incomplete else "pass"
    return {
        "outcome": outcome,
        "evidence_complete": not incomplete,
        "baseline_rows": len(baseline),
        "candidate_rows": len(candidate),
        "baseline_sha256": hashlib.sha256(baseline_bytes).hexdigest(),
        "candidate_sha256": hashlib.sha256(candidate_bytes).hexdigest(),
        "gate_spec_sha256": hashlib.sha256(spec_file.encode("utf-8")).hexdigest(),
        "evidence_gaps": gaps,
        "native_report": report,
    }
