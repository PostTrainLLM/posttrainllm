from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import native_cli

TOOL_NAME = "compare_eval_results"
MAX_INPUT_BYTES = 512_000
MAX_ROWS = 512
MAX_LABEL_LENGTH = 128
GROUPS = ("model", "step", "task")
TOOL = {
    "name": TOOL_NAME,
    "description": (
        "Compare supplied PostTrainLLM E0 evaluation JSONL through the installed Mac "
        "app's Eval Compare command. Return its report grouped by model, checkpoint "
        "step, or task. A second JSONL is optional. Pass model to select one model's "
        "checkpoints when comparing by step. No input file paths or model execution."
    ),
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
    "inputSchema": {
        "type": "object",
        "properties": {
            "jsonl": {"type": "string", "maxLength": MAX_INPUT_BYTES},
            "second_jsonl": {"type": "string", "maxLength": MAX_INPUT_BYTES},
            "group_by": {"type": "string", "enum": list(GROUPS), "default": "model"},
            "model": {"type": "string", "maxLength": MAX_LABEL_LENGTH},
        },
        "required": ["jsonl"],
        "additionalProperties": False,
    },
}


class EvalCompareError(ValueError):
    """A validation error whose text is safe to return to the caller."""


def _label(value: Any) -> str:
    if (
        not isinstance(value, str)
        or len(value) > MAX_LABEL_LENGTH
        or not value.isprintable()
        or not value.strip()
    ):
        raise ValueError
    return value


def _number(value: Any) -> float:
    if type(value) not in (int, float) or not -1e100 <= value <= 1e100:
        raise ValueError
    return float(value)


def _integer(value: Any, maximum: int = 2**63 - 1) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError
    return value


def _pass_stats(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not isinstance(value.get("trialScores"), list):
        raise ValueError
    return {
        "n": _integer(value.get("n")),
        "trialScores": [_number(score) for score in value["trialScores"]],
        **{
            name: _number(value.get(name))
            for name in ("mean", "stdev", "stderr", "ci95Low", "ci95High")
        },
    }


def _report_row(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict) or type(row.get("baseline")) is not bool:
        raise ValueError
    result = {
        "model_name": _label(row.get("model_name")),
        "task": _label(row.get("task")),
        "metric": _label(row.get("metric")),
        "baseline": row["baseline"],
        "score": _number(row.get("score")),
        "n_examples": _integer(row.get("n_examples")),
        # The Swift row decoder requires these; the report never uses them.
        "run_id": "",
        "model_path": "",
        "timestamp": "",
        "wall_seconds": 0,
    }
    if row.get("model_step") is not None:
        result["model_step"] = _integer(row["model_step"], 2**31 - 1)
    if row.get("pass_stats") is not None:
        result["pass_stats"] = _pass_stats(row["pass_stats"])
    return result


def _read_rows(jsonl: tuple[str, str]) -> list[dict[str, Any]]:
    try:
        size = sum(len(payload.encode("utf-8")) for payload in jsonl)
    except UnicodeError:
        raise EvalCompareError("Evaluation results must be UTF-8 JSONL.") from None
    if size > MAX_INPUT_BYTES:
        raise EvalCompareError(
            "Evaluation results exceed 512,000 combined UTF-8 bytes."
        )

    rows = []
    for source, payload in enumerate(jsonl, start=1):
        for line_number, line in enumerate(payload.split("\n"), start=1):
            if not line.strip():
                continue
            if len(rows) == MAX_ROWS:
                raise EvalCompareError("Evaluation results exceed 512 combined rows.")
            try:
                rows.append(_report_row(json.loads(line)))
            except (ValueError, RecursionError):
                raise EvalCompareError(
                    f"Invalid evaluation result in input {source}, line {line_number}."
                ) from None
    if not rows:
        raise EvalCompareError("Supply at least one evaluation result row.")
    return rows


def _select_rows(
    rows: list[dict[str, Any]], group: str, model: str | None
) -> list[dict[str, Any]]:
    if group == "step":
        with_steps = [row for row in rows if "model_step" in row]
        chosen = [
            row for row in with_steps if model is None or row["model_name"] == model
        ]
        if not chosen:
            raise EvalCompareError("Supply checkpoint rows for the selected model.")
        if len({row["model_name"] for row in chosen}) > 1:
            raise EvalCompareError("Select one model to compare its checkpoint steps.")
        rows = chosen
    elif model is not None:
        raise EvalCompareError(
            "The model selector is available for step grouping only."
        )

    task_metrics = {}
    for row in rows:
        metric = task_metrics.setdefault(row["task"], row["metric"])
        if metric != row["metric"]:
            raise EvalCompareError("Use one metric per task within the comparison.")
    return rows


def compare(cli: Path, args: dict[str, Any]) -> dict[str, Any]:
    group = args.get("group_by", "model")
    if group not in GROUPS:
        raise EvalCompareError("Group by model, step, or task.")
    all_rows = _read_rows((args["jsonl"], args.get("second_jsonl", "")))
    rows = _select_rows(all_rows, group, args.get("model"))
    with tempfile.TemporaryFile() as supplied:
        for row in rows:
            supplied.write(json.dumps(row, allow_nan=False).encode("ascii") + b"\n")
        supplied.seek(0)
        fd = supplied.fileno()
        report = (
            native_cli.run(
                [str(cli), "eval-compare", f"/dev/fd/{fd}", "--by", group],
                cli.parent,
                label="Native evaluation comparison",
                timeout_seconds=10,
                max_output_bytes=96_000,
                pass_fds=(fd,),
            )
            .decode("utf-8")
            .strip()
        )
    if not report:
        raise EvalCompareError("The installed CLI returned an empty comparison.")
    return {
        "group_by": group,
        "input_rows": len(all_rows),
        "compared_rows": len(rows),
        "report": report,
    }
