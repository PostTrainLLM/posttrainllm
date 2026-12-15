"""Select inspection frames from the published benchmark archives."""

from __future__ import annotations

from typing import Any

FIELDS = {
    "catalog": set(),
    "download": set(),
    "puzzle": {"entry_index", "model_id"},
    "match": {"entry_index", "frame"},
    "episode": {"entry_index", "frame"},
    "game": {"entry_index"},
}
VIEWS = {
    "chess": ("puzzle", "match"),
    "game-2048": ("episode",),
    "arena": ("game",),
}
DOWNLOAD_NAMES = {
    "chess": "chess-prerecorded-evidence.json",
    "game-2048": "game-2048-prerecorded-outputs.json",
    "arena": "character-game-arena-candidate-v1.json",
}


def _at(items: list[Any], index: Any, name: str) -> Any:
    if type(index) is not int or not 0 <= index < len(items):
        raise ValueError(f"Choose a listed {name} index.")
    return items[index]


def _model(model: dict[str, Any]) -> dict[str, Any]:
    return {name: model[name] for name in ("policy_id", "name", "size")}


def _match(game: dict[str, Any], index: int) -> dict[str, Any]:
    return {
        "entry_index": index,
        "opening_id": game["opening_id"],
        "white_policy_id": game["white"]["policy_id"],
        "black_policy_id": game["black"]["policy_id"],
        "outcome": game["outcome"],
        "frame_count": len(game["decisions"]),
        "trace_hash": game["trace_hash"],
    }


def _episodes(report: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return [
        (model, episode) for model in report["models"] for episode in model["episodes"]
    ]


def _episode(
    model: dict[str, Any], episode: dict[str, Any], index: int
) -> dict[str, Any]:
    return {
        "entry_index": index,
        "model": _model(model),
        "seed": episode["seed"],
        "score": episode["score"],
        "moves": episode["moves"],
        "terminal_reason": episode["terminal_reason"],
        "maximum_tile": episode["maximum_tile"],
        "frame_count": len(episode["decisions"]) + 1,
        "trace_hash": episode["trace_hash"],
    }


def _catalog(benchmark_id: str, report: dict[str, Any]) -> dict[str, Any]:
    if benchmark_id == "chess":
        return {
            "puzzle_models": [
                {**_model(model), "puzzle_count": len(model["decisions"])}
                for model in report["models"]
                if model.get("aggregate")
            ],
            "matches": [
                _match(game, index)
                for index, game in enumerate(report["matches"]["games"])
            ],
        }
    if benchmark_id == "game-2048":
        return {
            "episodes": [
                _episode(model, episode, index)
                for index, (model, episode) in enumerate(_episodes(report))
            ]
        }
    return {
        "games": [
            {
                **{key: game[key] for key in ("game_id", "name", "competition_family")},
                "entry_index": index,
            }
            for index, game in enumerate(report["games"])
        ]
    }


def _puzzle(report: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    model = next(
        (
            row
            for row in report["models"]
            if row.get("aggregate") and row["policy_id"] == args.get("model_id")
        ),
        None,
    )
    if model is None:
        raise ValueError("Choose a listed Chess puzzle model.")
    index = args.get("entry_index")
    record = _at(model["decisions"], index, "puzzle")
    puzzle = report["puzzles"][index]
    verdict = "exact" if record["exact"] else "miss" if record["legal"] else "failed"
    return {
        "entry_index": index,
        "position_label": f"Puzzle {index + 1} / {len(model['decisions'])}",
        "model": _model(model),
        "puzzle": {"id": puzzle["id"], "themes": puzzle["themes"]},
        "replay": record,
        "verdict": verdict,
    }


def _match_frame(report: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    index = args.get("entry_index")
    frame = args.get("frame", 0)
    game = _at(report["matches"]["games"], index, "match")
    record = _at(game["decisions"], frame, "match frame")
    return {
        "match": _match(game, index),
        "frame": frame,
        "position_label": f"Ply {frame + 1} / {len(game['decisions'])}",
        "replay": record,
        "verdict": "played" if record["legal"] else "forfeit",
    }


def _episode_frame(report: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    index = args.get("entry_index")
    frame = args.get("frame", 0)
    model, episode = _at(_episodes(report), index, "episode")
    decisions = episode["decisions"]
    terminal = type(frame) is int and frame == len(decisions)
    record = None if terminal else _at(decisions, frame, "episode frame")
    board = record["board"] if record else episode["final_board"]
    return {
        "episode": _episode(model, episode, index),
        "frame": frame,
        "board": board,
        "score": record["score"] if record else episode["score"],
        "move_count": record["move_count"] if record else episode["moves"],
        "board_maximum_tile": max(board),
        "replay": record,
        "verdict": "complete" if terminal else "valid" if record["valid"] else "failed",
    }


def select_replay(
    benchmark_id: str, report: dict[str, Any], args: dict[str, Any]
) -> dict[str, Any]:
    mode = args.get("mode", "catalog")
    if mode not in ("catalog", "download", *VIEWS[benchmark_id]):
        raise ValueError("That replay view is not available for this benchmark.")
    if set(args) - {"benchmark_id", "mode"} - FIELDS[mode]:
        raise ValueError("The selected replay view does not accept those selectors.")
    if mode == "catalog":
        return {"views": VIEWS[benchmark_id], **_catalog(benchmark_id, report)}
    if mode == "puzzle":
        return _puzzle(report, args)
    if mode == "match":
        return _match_frame(report, args)
    if mode == "episode":
        return _episode_frame(report, args)
    if mode == "game":
        return {"game": _at(report["games"], args.get("entry_index"), "Arena game")}
    return {}
