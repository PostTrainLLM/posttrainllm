#!/usr/bin/env python3
"""Local, read-only MCP discovery for PostTrainLLM's tracked catalogs.

Run with: python3 scripts/mcp/server.py
Uses tracked recipes, learning paths, experiment evidence, and public catalogs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, urlencode

import checkpoint_header

ROOT = Path(__file__).resolve().parents[2]
RECIPE_REGISTRY = ROOT / "docs/recipes/registry.json"
PATH_REGISTRY = ROOT / "docs/learn/path-registry.json"
EXPERIMENT_ARCHIVE = ROOT / "docs/attempts.json"
EXPERIMENTS_URL = "https://posttrainllm.com/experiments"
STUDY_REGISTRY = "docs/studies/registry.json"
LEARNING_ARTIFACT_REGISTRY = "docs/learn/artifact-journey.json"
LEARNING_SESSION_REGISTRY = "scripts/mcp/learning-sessions.json"
LEARNING_SESSION_WORKSPACE = "https://posttrainllm.com/learn/session"
PUBLIC_ARTIFACT_REGISTRY = "scripts/mcp/public-artifacts.json"
PUBLIC_ARTIFACT_SOURCE = "browser/src/artifacts.ts"
PUBLIC_ARTIFACT_URL = "https://posttrainllm.com/artifacts"
INSPIRATION_REGISTRY = "browser/src/data/inspiration-registry.json"
INSPIRATION_URL = "https://posttrainllm.com/inspiration"
MAC_RELEASE_RECORD = "browser/src/data/mac-release-record.json"
MAC_RELEASE_URL = "https://posttrainllm.com/releases/mac.json"
MAC_RELEASE_CHECKS = (
    "developerIdSigned",
    "hardenedRuntime",
    "notarized",
    "stapled",
    "gatekeeperAccepted",
    "checksumVerified",
)
BENCHMARKS_URL = "https://posttrainllm.com/benchmarks"
BENCHMARK_DATA = "browser/src/data/benchmarks"
BENCHMARK_REPORTS = {
    "arena": ("Cross-game Arena", f"{BENCHMARK_DATA}/game-arena-candidate-v1.json"),
    "chess": ("Character Chess", f"{BENCHMARK_DATA}/chess-development-v1.json"),
    "game-2048": ("Character 2048", f"{BENCHMARK_DATA}/game-2048-pilot-v1.json"),
}
CHESS_CANDIDATE_MATRIX = f"{BENCHMARK_DATA}/chess-candidate-model-matrix-v1.json"
GALLERY_MANIFEST = "browser/public/gallery/manifest.json"
GALLERY_MANIFEST_URL = "https://posttrainllm.com/gallery/manifest.json"
GALLERY_PLAYGROUND_URL = "https://posttrainllm.com/playground"
KITCHEN_LESSON = "configs/llm-kitchen-lesson.json"
KITCHEN_URL = "https://posttrainllm.com/articles/how-to-cook-an-llm"
PLAYGROUND_TRAINING_PRESETS = "scripts/mcp/playground-training-presets.json"
PLAYGROUND_TRAINING_SOURCE = "browser/src/sizing.ts"
PLAYGROUND_SHARE_SOURCE = "browser/src/playground-share.ts"
PLAYGROUND_TRAINING_CONFIG = {
    "layers": {"type": "integer", "minimum": 1, "maximum": 24},
    "model_width": {"type": "integer", "minimum": 48, "maximum": 1280},
    "context_length": {"type": "integer", "minimum": 16, "maximum": 512},
    "batch_size": {"type": "integer", "minimum": 1, "maximum": 64},
    "max_steps": {"type": "integer", "minimum": 50, "maximum": 20000},
    "backend": {"type": "string", "enum": ["wasm", "webgpu"]},
}
PLAYGROUND_CUSTOM_DATASET_FIELDS = ("hf_dataset", "hf_config", "hf_split", "hf_column")
HF_DATASET_ID = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]*(?:/[A-Za-z0-9][A-Za-z0-9._-]*)?"
)
GALLERY_LEADERBOARD = "browser/public/data/leaderboard.json"
GALLERY_LEADERBOARD_URL = "https://posttrainllm.com/leaderboard"
REPORT_CARD_DIRECTORY = "browser/public/report-cards"
REPORT_CARD_URL = "https://posttrainllm.com/report-cards"
PUBLIC_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
PUBLIC_RECORD_PAGING = {
    "slug": {"type": "string", "maxLength": 100},
    "offset": {"type": "integer", "minimum": 0, "maximum": 500, "default": 0},
    "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
}
PUBLIC_REPO = "https://github.com/PostTrainLLM/posttrainllm"
PUBLIC_REF = "refs/remotes/origin/main"
PUBLIC_EVALUATION_DIR = "docs/artifacts"
MAX_EVIDENCE_BYTES = 1_000_000
MAX_TRAIN_LOG_BYTES = 256_000
MAX_TRAIN_LOG_LINES = 4096
MAX_TRAIN_LOG_EVENTS = 1000
MAX_TRAIN_LOG_COMPARISON_RUNS = 8
TRAIN_LOG_COMPARISON_METRICS = {
    "loss": "loss_series",
    "learning_rate": "learning_rate_series",
    "validation_loss": "validation_loss_series",
    "step_rate": "step_rate_series",
}
MAX_INFERENCE_TRACE_BYTES = 512_000
MAX_INFERENCE_TRACE_ROWS = 4096
TRACE_BUDGET_MS = 100
TRACE_SPAN_NAMES = frozenset(
    {
        "json_parse",
        "render_prompt",
        "render_cache_prefix",
        "response_write",
        "prefill_full",
        "prompt_cache_load",
        "prefill_tail",
        "prefill_prefix",
        "prompt_cache_save",
        "tokenize_prompt",
        "constraint_init",
        "tokenizer_decode_final",
    }
)
TRACE_TOKEN_TIMINGS = {
    "modelMs": "model",
    "constraintMs": "constraint",
    "decodeMs": "decode",
}
MAX_SAE_TIMELINE_BYTES = 256_000
MAX_SAE_TIMELINE_LINES = 4096
MAX_LAYER_GROUPS = 128
MAX_LAYERS_PER_GROUP = 64
MAX_SAE_SAFE_COUNT = 2**53 - 1
SAE_TIMELINE_URL = "https://posttrainllm.com/sae-timeline"
SAE_REQUIRED_FIELDS = frozenset(
    {
        "step",
        "d_model",
        "d_features",
        "mse",
        "l0_per_sample",
        "l0_frac",
        "sae_path",
        "ckpt_path",
    }
)

SAE_TIMELINE_TOOL = {
    "name": "summarize_sae_timeline",
    "description": (
        "Read caller-supplied PostTrainLLM SAE timeline JSONL and return the browser "
        "viewer's checkpoint reconstruction error and sparse-feature activity, grouped "
        "by layer. Omit layer_group for all groups. Use next_offset for more rows. "
        "Returns numeric results without sidecar or checkpoint paths."
    ),
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
    "inputSchema": {
        "type": "object",
        "properties": {
            "jsonl": {
                "type": "string",
                "maxLength": MAX_SAE_TIMELINE_BYTES,
                "description": "Caller-supplied UTF-8 JSONL from posttrainllm experimental sae --timeline-out.",
            },
            "layer_group": {
                "type": "string",
                "maxLength": MAX_LAYERS_PER_GROUP * 17,
                "description": "Exact comma-separated group ID returned by this tool, in artifact order.",
            },
            "offset": {
                "type": "integer",
                "minimum": 0,
                "maximum": MAX_SAE_TIMELINE_LINES,
                "default": 0,
            },
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50},
        },
        "required": ["jsonl"],
        "additionalProperties": False,
    },
}

MAX_FACTORY_RUNS = 25
MAX_FACTORY_DIRECTORY_ENTRIES = 500
MAX_FACTORY_JSON_BYTES = 16_384
MAX_FACTORY_JSON_DEPTH = 64
FACTORY_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
EVIDENCE_PAGE = {
    "offset": {
        "type": "integer",
        "minimum": 0,
        "maximum": MAX_EVIDENCE_BYTES,
        "default": 0,
    },
    "limit": {
        "type": "integer",
        "minimum": 1,
        "maximum": 8000,
        "default": 4000,
    },
}
PROTOCOL_VERSION = "2026-07-28"
LEGACY_PROTOCOL_VERSION = "2025-11-25"
PRIVATE_CACHE_HINTS = {"ttlMs": 0, "cacheScope": "private"}
legacy_session = False
local_factory_status = False
local_factory_scorecards = False
FACTORY_TOOLS = frozenset({"list_factory_runs", "get_factory_run"})
FACTORY_RUN_INPUT_SCHEMA = {
    "type": "object",
    "properties": {"run_id": {"type": "string", "maxLength": 100}},
    "required": ["run_id"],
    "additionalProperties": False,
}
SERVER_INFO = {"name": "posttrainllm-local", "version": "1.16.0"}
INSTRUCTIONS = (
    "Read tracked recipes, learning paths, experiment summaries, public studies, "
    "learning and release artifacts, saved evaluation scores, benchmark replays, gallery rankings, "
    "Playground training presets, Kitchen lesson data, and published fine-tune report cards. "
    "Summarize training logs, SAE timelines, and inference traces from caller-supplied payloads. "
    "Dossiers and evidence use the cached public origin/main revision."
)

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
                    "description": "An ID from the recipes option of explore_learning.",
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
                    "description": "An ID from the paths option of explore_learning.",
                }
            },
            "required": ["path_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_learning_sessions",
        "description": (
            "List the ready sessions in PostTrainLLM’s public learning workspace. "
            "Pass a session ID for the lesson, exercise, mastery gate, and recall "
            "prompts. Set include_solutions to true only when the learner wants "
            "the public answer guide. The tool works with public lesson content."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "route_id": {
                    "type": "string",
                    "enum": ["ground-up", "inference-systems-13w"],
                },
                "session_id": {"type": "string"},
                "include_solutions": {"type": "boolean", "default": False},
            },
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
    {
        "name": "read_experiment_evidence",
        "description": "Read a bounded excerpt of a source listed in a public experiment dossier. Source 0 is the primary source. Use next_offset to continue.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "experiment_id": {"type": "string", "maxLength": 100},
                "source_index": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 100,
                    "default": 0,
                },
                **EVIDENCE_PAGE,
            },
            "required": ["experiment_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_studies",
        "description": "List published research studies, or read the findings and adoption decision for one study by ID.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"study_id": {"type": "string", "maxLength": 100}},
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_learning_artifacts",
        "description": "List buildable learning artifacts, or read the build, modify, tune, evaluate, and packaging guidance for one artifact by ID.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"artifact_id": {"type": "string", "maxLength": 100}},
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_benchmarks",
        "description": (
            "List the published benchmark archive or inspect one benchmark's status, "
            "protocol, and available report sections. Set section to page through "
            "the retained JSON evidence, including replays and negative results."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "benchmark_id": {"type": "string", "maxLength": 100},
                "section": {"type": "string", "maxLength": 100},
                **EVIDENCE_PAGE,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_benchmark_replay",
        "description": (
            "List the published Chess, 2048, or Arena replay selectors, then "
            "inspect one exact puzzle, match ply, 2048 frame, or Arena game. "
            "Indices and frames start at zero. Use download for the pinned JSON. "
            "This reads prerecorded evidence and does not run a model or game."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "benchmark_id": {
                    "type": "string",
                    "enum": ["chess", "game-2048", "arena"],
                },
                "mode": {
                    "type": "string",
                    "enum": [
                        "catalog",
                        "puzzle",
                        "match",
                        "episode",
                        "game",
                        "download",
                    ],
                },
                "model_id": {"type": "string", "maxLength": 100},
                "entry_index": {"type": "integer", "minimum": 0, "maximum": 10000},
                "frame": {"type": "integer", "minimum": 0, "maximum": 10000},
            },
            "required": ["benchmark_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "prepare_kitchen_data",
        "description": (
            "List the Kitchen lesson's public ingredients and tasting choices, or prepare its exact "
            "UTF-8 training batch or illustrative preference file. Omit both inputs to list. "
            "This does not run or control a model."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "ingredient_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 7,
                    "description": "Select the published ingredients by ID for a training batch.",
                },
                "preference": {
                    "type": "string",
                    "enum": ["a", "b"],
                    "maxLength": 1,
                    "description": "Export an illustrative preference pair from one tasting choice.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_saved_evaluations",
        "description": (
            "List the published result files shown in the Mac Eval archive, or open one by slug. "
            "Returns paginated scores, task and metric names, checkpoint steps, sample sizes, "
            "and baseline markers with pinned provenance."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": PUBLIC_RECORD_PAGING,
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_gallery_catalog",
        "description": (
            "Browse the published Playground model gallery in display order or "
            "inspect an exact model by model_id. Returns the displayed model metadata, "
            "published training and benchmark fields where available, and the pinned "
            "manifest. Artifact filenames are manifest metadata."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_id": {"type": "string", "minLength": 1, "maxLength": 100}
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_playground_training_presets",
        "description": (
            "Compare the browser Playground's built-in training presets or inspect one by "
            "preset_id. Returns model size, training dimensions, recommended backend, "
            "Memory64 needs, and a reference WASM time where the Playground estimates it. "
            "Uses a 10 ms reference CPU probe and never starts training."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset_id": {"type": "string", "minLength": 1, "maxLength": 40},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "estimate_playground_training",
        "description": (
            "Size a custom browser Playground configuration. Returns estimated parameters, "
            "attention heads, and a reference duration for single-threaded WASM at a 10 ms "
            "CPU probe. WebGPU duration is unset. This does not start training."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": PLAYGROUND_TRAINING_CONFIG,
            "required": list(PLAYGROUND_TRAINING_CONFIG),
            "additionalProperties": False,
        },
    },
    {
        "name": "prepare_playground_config_link",
        "description": (
            "Prepare a PostTrainLLM Playground link with the selected hyperparameters and an "
            "optional public Hugging Face dataset reference. Accepts either a curated dataset_id "
            "or hf_dataset with optional config, split and column. The tool does not fetch the "
            "dataset, include corpus text, or start training."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                **PLAYGROUND_TRAINING_CONFIG,
                "learning_rate": {"type": "number", "minimum": 0.0001, "maximum": 0.02},
                "dataset_id": {"type": "string", "maxLength": 80},
                **{
                    name: {"type": "string", "maxLength": 128}
                    for name in PLAYGROUND_CUSTOM_DATASET_FIELDS
                },
            },
            "required": [*PLAYGROUND_TRAINING_CONFIG, "learning_rate"],
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_playground_checkpoint",
        "description": (
            "Read the Playground configuration and loss history from a tracked gallery "
            "model or the base64 prefix plus JSON header of your saved TGPT file. "
            "Provide exactly one source. This never reads caller paths, returns corpus "
            "or sample text, validates weights, or runs the model."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model_id": {"type": "string", "maxLength": 100},
                "header_base64": {
                    "type": "string",
                    "maxLength": checkpoint_header.MAX_PREFIX_BASE64,
                },
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "browse_gallery_leaderboard",
        "description": (
            "List the benchmarks in the published browser-trained model leaderboard export. "
            "Set benchmark_id to read its ranked models, exact scores, and training metadata. "
            "Returns the export timestamp and pinned source."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"benchmark_id": {"type": "string", "maxLength": 100}},
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_public_artifacts",
        "description": (
            "List published model releases and evidence case studies, or open one exact public artifact. "
            "Preserves release status, metric evidence, comparability, blockers and source links."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                **PUBLIC_RECORD_PAGING,
                "limit": {**PUBLIC_RECORD_PAGING["limit"], "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_inspirations",
        "description": (
            "Browse the published projects that shaped PostTrainLLM, or open one "
            "inspiration by slug with primary links, related study evidence, "
            "local lessons, and limits on what was tried."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": PUBLIC_RECORD_PAGING,
            "additionalProperties": False,
        },
    },
    {
        "name": "get_mac_release",
        "description": (
            "Read the published PostTrainLLM Mac release version, requirements, "
            "and verification status. The DMG link and SHA-256 appear only when "
            "the published release record passes all checks."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "browse_report_cards",
        "description": (
            "List published fine-tune report cards or retrieve a complete card by its public slug. "
            "Preserves measured, historical, and missing evidence, the published decision and caveats, "
            "the canonical page URL, and the exact committed JSON source."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": PUBLIC_RECORD_PAGING,
            "additionalProperties": False,
        },
    },
    {
        "name": "summarize_training_log",
        "description": (
            "Summarize a caller-supplied posttrainllm train JSONL payload. "
            "Returns only fixed status/provenance and bounded numeric series; "
            "does not read paths, expose log text, upload data, or run training."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "jsonl": {
                    "type": "string",
                    "maxLength": MAX_TRAIN_LOG_BYTES,
                    "description": "Caller-supplied UTF-8 JSONL from TrainLog.",
                }
            },
            "required": ["jsonl"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_training_logs",
        "description": (
            "Overlay two to eight caller-supplied PostTrainLLM TrainLog JSONL runs by "
            "step for loss, learning rate, validation loss, or step rate. Returns "
            "ordered numeric values, missing samples as null, and loss-spike markers. "
            "Uses the last numeric observation for each metric and step. "
            "Use next_offset for more steps."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "logs": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": MAX_TRAIN_LOG_BYTES},
                    "minItems": 2,
                    "maxItems": MAX_TRAIN_LOG_COMPARISON_RUNS,
                    "description": "Run JSONL in comparison order; up to 256,000 UTF-8 bytes combined.",
                },
                "metric": {
                    "type": "string",
                    "enum": list(TRAIN_LOG_COMPARISON_METRICS),
                    "default": "loss",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": MAX_TRAIN_LOG_EVENTS * MAX_TRAIN_LOG_COMPARISON_RUNS,
                    "default": 0,
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 50,
                },
            },
            "required": ["logs"],
            "additionalProperties": False,
        },
    },
    {
        "name": "summarize_inference_trace",
        "description": (
            "Summarize a caller-supplied PostTrainLLM InferenceTraceRecord JSON. "
            "Returns the 100 ms budget, cache metadata, grouped stage timings, "
            "and the slowest token timings from the Mac Trace view. "
            "No file access, server startup, or model execution."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_json": {"type": "string", "maxLength": MAX_INFERENCE_TRACE_BYTES}
            },
            "required": ["trace_json"],
            "additionalProperties": False,
        },
    },
    SAE_TIMELINE_TOOL,
    {
        "name": "list_factory_runs",
        "description": (
            "List lifecycle-managed runs from the fixed local runs/ directory. "
            "Reads only bounded run-status.json metadata; it never starts or resumes work."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "filter": {"type": "string", "maxLength": 16},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_FACTORY_RUNS,
                    "default": 10,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_factory_run",
        "description": "Read sanitized lifecycle status for one run ID returned by the runs option.",
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": FACTORY_RUN_INPUT_SCHEMA,
    },
    {
        "name": "get_factory_run_scorecard",
        "description": (
            "Read numeric baseline and candidate evaluation receipts plus the recorded decision "
            "for one local factory run. A score difference is reported when both receipts "
            "declare the same evaluation suite."
        ),
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
        "inputSchema": FACTORY_RUN_INPUT_SCHEMA,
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


def _tool_success(
    result: dict[str, Any], *, embed_download: bool = False, link_download: bool = False
) -> dict[str, Any]:
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    content: list[dict[str, Any]] = [{"type": "text", "text": encoded}]
    if embed_download and (download := result.get("download")):
        content.append(
            {
                "type": "resource",
                "resource": {
                    "uri": f"urn:posttrainllm:kitchen:{download['filename']}",
                    "mimeType": download["mime_type"],
                    "text": download["text"],
                },
            }
        )
    if link_download and (download := result.get("download")):
        content.append(
            {
                "type": "resource_link",
                "uri": download["url"],
                "name": download["filename"],
                "mimeType": download["mime_type"],
                "size": download["bytes"],
            }
        )
    return {
        "resultType": "complete",
        "content": content,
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
    "varied_from",
    "varied",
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


def _git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(ROOT), *args],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        capture_output=True,
        check=True,
        timeout=5,
    ).stdout


def _public_revision() -> str:
    origin = (
        _git("remote", "get-url", "origin")
        .decode()
        .strip()
        .lower()
        .removesuffix(".git")
    )
    if origin not in {PUBLIC_REPO.lower(), "git@github.com:posttrainllm/posttrainllm"}:
        raise ValueError("Public origin is not configured")
    return _git("rev-parse", "--verify", PUBLIC_REF + "^{commit}").decode().strip()


def _tracked_blob(revision: str, name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or str(path) != name:
        raise ValueError("Evidence path is not repository relative")
    entries = _git("--literal-pathspecs", "ls-tree", "-z", revision, "--", name).split(
        b"\0"
    )
    header, _, recorded_name = entries[0].partition(b"\t")
    fields = header.split()
    if len(entries) != 2 or recorded_name != name.encode() or len(fields) != 3:
        raise ValueError("Published source does not resolve to a file")
    mode, kind, object_id = fields
    if mode not in {b"100644", b"100755"} or kind != b"blob":
        raise ValueError("Published source is not a regular file")
    return object_id.decode("ascii")


def _read_tracked_blob(revision: str, name: str, max_bytes: int) -> bytes:
    blob = _tracked_blob(revision, name)
    if int(_git("cat-file", "-s", blob)) > max_bytes:
        raise ValueError("Published source exceeds the evidence size limit")
    return _git("cat-file", "blob", blob)


def _tracked_text(revision: str, name: str) -> str:
    return _read_tracked_blob(revision, name, MAX_EVIDENCE_BYTES).decode("utf-8")


def _source_link(revision: str, entry: str) -> str:
    return (
        entry
        if entry.startswith("https://")
        else f"{PUBLIC_REPO}/blob/{revision}/{quote(entry, safe='/#')}"
    )


def _browse_studies(args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    studies = json.loads(_tracked_text(revision, STUDY_REGISTRY))["studies"]
    source = _source_link(revision, STUDY_REGISTRY)
    if "study_id" in args:
        study = _find(studies, args["study_id"])
        if study is None:
            return _tool_error("Study not found.")
        return {
            "study": {
                **study,
                "public_url": f"https://posttrainllm.com/studies/{study['id']}",
            },
            "source": source,
        }
    return {
        "studies": [
            {field: study[field] for field in ("id", "title", "kind", "status")}
            for study in studies
        ],
        "source": source,
    }


def _browse_learning_artifacts(args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    stages = json.loads(_tracked_text(revision, LEARNING_ARTIFACT_REGISTRY))["stages"]
    source = _source_link(revision, LEARNING_ARTIFACT_REGISTRY)
    artifacts = [
        {**artifact, "stage_id": stage["id"], "path_id": stage["path_id"]}
        for stage in stages
        for artifact in stage["artifacts"]
    ]
    if "artifact_id" in args:
        artifact = _find(artifacts, args["artifact_id"])
        if artifact is None:
            return _tool_error("Learning artifact not found.")
        return {
            "artifact": {
                **artifact,
                "public_url": f"https://posttrainllm.com/learn/artifacts/{artifact['id']}",
            },
            "source": source,
        }
    return {
        "artifacts": [
            {
                field: artifact[field]
                for field in ("id", "title", "kind", "readiness", "stage_id")
            }
            for artifact in artifacts
        ],
        "source": source,
    }


def _benchmark_summary(
    revision: str, benchmark_id: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    title, path = BENCHMARK_REPORTS[benchmark_id]
    report = json.loads(_tracked_text(revision, path))
    status = report.get("benchmark", report)["status"]
    summary = {
        "id": benchmark_id,
        "title": title,
        "status": status,
        "public_url": f"{BENCHMARKS_URL}/{benchmark_id}",
        "source": _source_link(revision, path),
    }
    return summary, report


def _browse_benchmarks(args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    benchmark_id = args.get("benchmark_id")
    if benchmark_id is None and "section" not in args:
        return {
            "benchmarks": [
                _benchmark_summary(revision, benchmark_id)[0]
                for benchmark_id in BENCHMARK_REPORTS
            ],
            "revision": revision,
        }
    if benchmark_id not in BENCHMARK_REPORTS:
        return _tool_error("Benchmark not found.")
    summary, report = _benchmark_summary(revision, benchmark_id)
    sections = list(report)
    if benchmark_id == "chess":
        sections.append("candidate_matrix")
    if "section" not in args:
        return {
            "benchmark": {
                **summary,
                "protocol": report.get("reproduce", report.get("config")),
                "qualification": report.get("benchmark", report.get("claims")),
                "sections": sections,
            },
            "revision": revision,
        }
    section = args["section"]
    if section not in sections:
        return _tool_error("Benchmark section not found.")
    source = summary["source"]
    if section == "candidate_matrix":
        value = json.loads(_tracked_text(revision, CHESS_CANDIDATE_MATRIX))
        source = _source_link(revision, CHESS_CANDIDATE_MATRIX)
    else:
        value = report[section]
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return {
        "benchmark_id": benchmark_id,
        "section": section,
        "source": source,
        "revision": revision,
        **_excerpt(text, args),
    }


def _inspect_benchmark_replay(args: dict[str, Any]) -> dict[str, Any]:
    import benchmark_replay

    benchmark_id = args["benchmark_id"]
    if benchmark_id not in BENCHMARK_REPORTS:
        return _tool_error("Benchmark not found.")
    revision = _public_revision()
    title, path = BENCHMARK_REPORTS[benchmark_id]
    raw = _tracked_text(revision, path).encode("utf-8")
    report = json.loads(raw)
    try:
        selection = benchmark_replay.select_replay(benchmark_id, report, args)
    except ValueError as error:
        return _tool_error(str(error))
    mode = args.get("mode", "catalog")
    return {
        "benchmark_id": benchmark_id,
        "title": title,
        "status": report.get("benchmark", report)["status"],
        "mode": mode,
        "public_url": f"{BENCHMARKS_URL}/{benchmark_id}",
        "source": _source_link(revision, path),
        "revision": revision,
        "download": {
            "filename": benchmark_replay.DOWNLOAD_NAMES[benchmark_id],
            "mime_type": "application/json",
            "url": f"https://raw.githubusercontent.com/PostTrainLLM/posttrainllm/{revision}/{path}",
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
        **selection,
    }


def _browse_learning_sessions(args: dict[str, Any]) -> dict[str, Any]:
    route_id = args.get("route_id")
    session_id = args.get("session_id")
    include_solutions = args.get("include_solutions", False)
    if type(include_solutions) is not bool:
        return _tool_error("Invalid value for include_solutions.")
    if route_id not in (None, "ground-up", "inference-systems-13w"):
        return _tool_error("Unknown learning route.")
    if session_id is None and include_solutions:
        return _tool_error("Select a session before requesting its answer guide.")
    revision = _public_revision()
    registry = json.loads(_tracked_text(revision, LEARNING_SESSION_REGISTRY))
    summaries = []
    for route in registry["routes"]:
        if route_id is not None and route["id"] != route_id:
            continue
        workspace_url = f"{LEARNING_SESSION_WORKSPACE}?route={route['id']}"
        source = _source_link(revision, route["source"])
        sessions = route["sessions"]
        if session_id is None:
            summaries.append(
                {
                    "route_id": route["id"],
                    "workspace_url": workspace_url,
                    "source": source,
                    "sessions": [
                        {
                            key: session[key]
                            for key in ("id", "number", "title", "summary")
                        }
                        for session in sessions
                    ],
                }
            )
            continue
        for session in sessions:
            if session["id"] != session_id:
                continue
            lesson = dict(session)
            if not include_solutions:
                lesson.pop("answerGuide", None)
                lesson.pop("diagnosticRepair", None)
            return {
                "route_id": route["id"],
                "workspace_url": workspace_url,
                "source": source,
                "revision": revision,
                "session": lesson,
            }
    if session_id is not None:
        return _tool_error("Learning session not found in the requested route.")
    return {"revision": revision, "routes": summaries}


def _playground_training_provenance(revision: str, cpu_probe_ms: int) -> dict[str, Any]:
    return {
        "revision": revision,
        "source": _source_link(revision, PLAYGROUND_TRAINING_SOURCE),
        "playground_url": GALLERY_PLAYGROUND_URL,
        "wasm_reference_cpu_probe_ms": cpu_probe_ms,
    }


def _browse_playground_training_presets(args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    registry = json.loads(_tracked_text(revision, PLAYGROUND_TRAINING_PRESETS))
    provenance = _playground_training_provenance(revision, registry["cpu_probe_ms"])
    preset_id = args.get("preset_id")
    if preset_id is None:
        return {"presets": registry["presets"], **provenance}
    for preset in registry["presets"]:
        if preset["id"] == preset_id:
            return {"preset": preset, **provenance}
    return _tool_error("Playground training preset not found.")


def _estimate_playground_training(args: dict[str, Any]) -> dict[str, Any]:
    if args["backend"] not in ("wasm", "webgpu"):
        return _tool_error("Choose the Playground wasm or webgpu backend.")
    revision = _public_revision()
    registry = json.loads(_tracked_text(revision, PLAYGROUND_TRAINING_PRESETS))
    calibration = registry.get("custom_estimate")
    if calibration is None:
        return _tool_error("The cached public revision has no custom sizing data.")
    width = args["model_width"]
    heads = calibration["attention_heads_by_width"].get(str(width))
    if heads is None:
        return _tool_error("Choose a model width available in the browser Playground.")
    context = args["context_length"]
    params = (calibration["byte_vocabulary"] + context) * width + (
        args["layers"] * calibration["parameters_per_layer_width_squared"] * width**2
    )
    cpu_probe_ms = registry["cpu_probe_ms"]
    seconds = None
    if args["backend"] == "wasm":
        throughput = calibration["wasm_calibration"] / (cpu_probe_ms * params)
        seconds = args["max_steps"] * args["batch_size"] * context / max(throughput, 1)
    return {
        "configuration": args,
        "attention_heads": heads,
        "estimated_parameters": params,
        "wasm_reference_seconds": seconds,
        **_playground_training_provenance(revision, cpu_probe_ms),
    }


def _prepare_playground_config_link(args: dict[str, Any]) -> dict[str, Any]:
    learning_rate = args["learning_rate"]
    if type(learning_rate) not in (int, float) or not 0.0001 <= learning_rate <= 0.02:
        return _tool_error("Choose a learning rate between 0.0001 and 0.02.")
    if args["backend"] not in ("wasm", "webgpu"):
        return _tool_error("Choose the Playground wasm or webgpu backend.")
    revision = _public_revision()
    registry = json.loads(_tracked_text(revision, PLAYGROUND_TRAINING_PRESETS))
    share = registry.get("share")
    if share is None:
        return _tool_error("The cached public revision has no Playground share data.")
    if (
        str(args["model_width"])
        not in registry["custom_estimate"]["attention_heads_by_width"]
    ):
        return _tool_error("Choose a model width available in the browser Playground.")
    query = {url_key: args[name] for name, url_key in share["query_fields"].items()}
    custom_inputs = args.keys() & PLAYGROUND_CUSTOM_DATASET_FIELDS
    if "dataset_id" in args:
        if custom_inputs or args["dataset_id"] not in share["curated_dataset_ids"]:
            return _tool_error(
                "Choose one curated dataset or provide a custom public dataset."
            )
        query["hf"] = args["dataset_id"]
    elif custom_inputs:
        dataset = args.get("hf_dataset", "").strip()
        if not HF_DATASET_ID.fullmatch(dataset):
            return _tool_error("A valid public Hugging Face dataset ID is required.")
        query.update(
            hf="custom",
            hfDataset=dataset,
            hfConfig=args.get("hf_config", "").strip() or "default",
            hfSplit=args.get("hf_split", "").strip() or "train",
            hfColumn=args.get("hf_column", "").strip() or "text",
        )
    return {
        "url": f"{GALLERY_PLAYGROUND_URL}?{urlencode(query)}",
        "revision": revision,
        "source": _source_link(revision, PLAYGROUND_SHARE_SOURCE),
    }


def _prepare_kitchen_data(args: dict[str, Any]) -> dict[str, Any]:
    if "ingredient_ids" in args and "preference" in args:
        return _tool_error("Select ingredients or choose a preference in one call.")
    revision = _public_revision()
    lesson = json.loads(_tracked_text(revision, KITCHEN_LESSON))
    ingredients = lesson["ingredients"]
    result = {
        "revision": revision,
        "source": _source_link(revision, KITCHEN_LESSON),
        "lesson_url": KITCHEN_URL,
    }
    if "preference" in args:
        choice = args["preference"]
        if choice not in ("a", "b"):
            return _tool_error("Choose preference a or b from the Kitchen lesson.")
        responses = lesson["tasteResponses"]
        pair = {
            "prompt": lesson["dinnerPrompt"],
            "chosen": responses[choice],
            "rejected": responses["b" if choice == "a" else "a"],
        }
        return {
            **result,
            "illustration": True,
            "download": {
                "filename": "llm-kitchen-preference.jsonl",
                "mime_type": "application/x-ndjson",
                "text": json.dumps(pair, ensure_ascii=False, separators=(",", ":"))
                + "\n",
            },
        }
    if "ingredient_ids" not in args:
        return {
            **result,
            "ingredients": ingredients,
            "prompt": lesson["dinnerPrompt"],
            "taste_choices": lesson["tasteResponses"],
        }

    ids = args["ingredient_ids"]
    known = {sample["id"] for sample in ingredients}
    if (
        not isinstance(ids, list)
        or len(ids) > 7
        or any(not isinstance(item, str) or item not in known for item in ids)
    ):
        return _tool_error("Use up to seven published Kitchen ingredient IDs.")

    batch = _prepare_ingredient_batch(ids, ingredients)
    return batch if batch.get("isError") else {**result, **batch}


def _prepare_ingredient_batch(
    ids: list[str], ingredients: list[dict[str, Any]]
) -> dict[str, Any]:
    selected = [sample for sample in ingredients if sample["id"] in ids]
    kept: dict[str, None] = {}
    rejected = []
    duplicates = 0
    for sample in selected:
        text = sample["text"].strip()
        if not text or "\0" in text or "\ufffd" in text:
            rejected.append(sample["title"])
        elif text in kept:
            duplicates += 1
        else:
            kept[text] = None
    text = "\n\n".join(kept)
    tokens = text.encode("utf-8")
    if len(tokens) > 32_768:
        return _tool_error(
            "The prepared Kitchen batch exceeds the 32 KB handoff limit."
        )
    return {
        "selected": len(selected),
        "kept": len(kept),
        "duplicates": duplicates,
        "rejected": rejected,
        "token_count": len(tokens),
        "token_preview": list(tokens[:64]),
        "download": (
            {
                "filename": "llm-kitchen-batch.txt",
                "mime_type": "text/plain;charset=utf-8",
                "text": text,
            }
            if text
            else None
        ),
    }


def _saved_evaluation_files(revision: str) -> dict[str, str]:
    entries = _git("ls-tree", "-r", "-z", revision, "--", PUBLIC_EVALUATION_DIR)
    files = {}
    for entry in entries.decode("utf-8", errors="replace").split("\0"):
        header, _, name = entry.partition("\t")
        mode = header.split(" ", 1)[0]
        path = PurePosixPath(name)
        if (
            mode in {"100644", "100755"}
            and str(path.parent) == PUBLIC_EVALUATION_DIR
            and path.suffix == ".jsonl"
            and PUBLIC_SLUG.fullmatch(path.stem)
        ):
            files[path.stem] = name
    return files


def _saved_evaluation_row(line: str) -> dict[str, Any] | None:
    try:
        row = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(row, dict):
        return None
    required_strings = ("model_name", "task", "metric")
    if not all(isinstance(row.get(key), str) and row[key] for key in required_strings):
        return None
    n_examples = row.get("n_examples")
    if not all(
        (
            _finite_number(row.get("score")),
            type(n_examples) is int and n_examples >= 0,
            type(row.get("baseline")) is bool,
        )
    ):
        return None

    result = {
        key: row[key] for key in (*required_strings, "score", "n_examples", "baseline")
    }
    for key in ("run_id", "subtask", "timestamp", "harness_version"):
        if isinstance(row.get(key), str):
            result[key] = row[key]
    if type(row.get("model_step")) is int and row["model_step"] >= 0:
        result["model_step"] = row["model_step"]
    if _finite_number(row.get("wall_seconds")) and row["wall_seconds"] >= 0:
        result["wall_seconds"] = row["wall_seconds"]
    return result


def _browse_saved_evaluations(args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    files = _saved_evaluation_files(revision)
    offset = args.get("offset", 0)
    end = offset + args.get("limit", 10)
    slug = args.get("slug")
    if slug is None:
        slugs = sorted(files, reverse=True)
        return {
            "revision": revision,
            "artifacts": [
                {"slug": key, "source": _source_link(revision, files[key])}
                for key in slugs[offset:end]
            ],
            "total": len(slugs),
            "next_offset": end if end < len(slugs) else None,
        }
    if slug not in files:
        return _tool_error("Published evaluation artifact not found.")

    name = files[slug]
    lines = [line for line in _tracked_text(revision, name).split("\n") if line.strip()]
    rows = [row for line in lines if (row := _saved_evaluation_row(line)) is not None]
    return {
        "revision": revision,
        "slug": slug,
        "source": _source_link(revision, name),
        "rows": rows[offset:end],
        "total": len(rows),
        "invalid_row_count": len(lines) - len(rows),
        "next_offset": end if end < len(rows) else None,
    }


def _browse_gallery_catalog(args: dict[str, Any]) -> dict[str, Any]:
    model_id = args.get("model_id")
    if model_id is not None and not PUBLIC_SLUG.fullmatch(model_id):
        return _tool_error("Invalid gallery model ID.")
    revision = _public_revision()
    manifest = json.loads(_tracked_text(revision, GALLERY_MANIFEST))
    models = manifest["models"]
    result = {
        "manifest_version": manifest["version"],
        "manifest_url": GALLERY_MANIFEST_URL,
        "playground_url": GALLERY_PLAYGROUND_URL,
        "revision": revision,
        "source": _source_link(revision, GALLERY_MANIFEST),
    }
    if model_id is None:
        return {**result, "note": manifest.get("note"), "models": models}
    model = _find(models, model_id)
    if model is None:
        return _tool_error("Gallery model not found.")
    return {**result, "model": model}


def _gallery_checkpoint(model_id: str) -> dict[str, Any]:
    if not PUBLIC_SLUG.fullmatch(model_id):
        raise ValueError("Invalid gallery model ID.")
    revision = _public_revision()
    manifest = json.loads(_tracked_text(revision, GALLERY_MANIFEST))
    model = _find(manifest["models"], model_id)
    if model is None:
        raise ValueError("Gallery model not found.")
    result = {
        "source_kind": "tracked_gallery",
        "model_id": model_id,
        "revision": revision,
    }
    filename = model.get("file")
    if not isinstance(filename, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9._-]{0,98}\.(?:bin|tinygpt)", filename
    ):
        return {**result, "availability": "not_tracked"}
    path = f"browser/public/gallery/{filename}"
    try:
        blob = _tracked_blob(revision, path)
    except ValueError:
        return {**result, "availability": "not_tracked"}
    size = int(_git("cat-file", "-s", blob))
    prefix = checkpoint_header.tracked_prefix(ROOT, blob, size)
    return {
        **result,
        "availability": "available",
        "file_bytes": size,
        "artifact": f"https://posttrainllm.com/gallery/{filename}",
        "source": _source_link(revision, path),
        **checkpoint_header.inspect_prefix(prefix, file_bytes=size),
    }


def _inspect_playground_checkpoint(args: dict[str, Any]) -> dict[str, Any]:
    if len(args) != 1:
        return _tool_error("Provide exactly one gallery model ID or checkpoint header.")
    if "model_id" in args:
        try:
            return _gallery_checkpoint(args["model_id"])
        except ValueError as error:
            return _tool_error(str(error))
        except (OSError, subprocess.SubprocessError, RecursionError):
            return _tool_error("Could not read the tracked checkpoint header.")
    try:
        prefix = checkpoint_header.decode_prefix_base64(args["header_base64"])
        return {
            "source_kind": "supplied_header",
            **checkpoint_header.inspect_prefix(prefix),
        }
    except ValueError as error:
        return _tool_error(str(error))


def _browse_gallery_leaderboard(args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    report = json.loads(_tracked_text(revision, GALLERY_LEADERBOARD))
    benchmarks = report["benchmarks"]
    result = {
        "generated_at": report["generated_at"],
        "public_url": GALLERY_LEADERBOARD_URL,
        "source": _source_link(revision, GALLERY_LEADERBOARD),
    }
    benchmark_id = args.get("benchmark_id")
    if benchmark_id is None:
        return {**result, "benchmarks": benchmarks}
    benchmark = _find(benchmarks, benchmark_id)
    if benchmark is None:
        return _tool_error("Gallery benchmark not found.")
    rows = [
        {**entry, **entry["scores"][benchmark_id]}
        for entry in report["entries"]
        if benchmark_id in entry["scores"]
    ]
    return {
        **result,
        "benchmark": benchmark,
        "entries": sorted(rows, key=lambda row: row["rank"]),
    }


def _browse_public_artifacts(args: dict[str, Any]) -> dict[str, Any]:
    slug = args.get("slug")
    if slug is not None and not PUBLIC_SLUG.fullmatch(slug):
        return _tool_error("Invalid public artifact slug.")
    revision = _public_revision()
    registry = json.loads(_tracked_text(revision, PUBLIC_ARTIFACT_REGISTRY))
    if registry["schema_version"] != 1:
        return _tool_error("Published artifact registry schema is unavailable.")
    artifacts = registry["artifacts"]
    evidence = {
        "revision": revision,
        "source": _source_link(revision, PUBLIC_ARTIFACT_SOURCE),
        "registry": _source_link(revision, PUBLIC_ARTIFACT_REGISTRY),
    }
    if slug is not None:
        artifact = next((item for item in artifacts if item["slug"] == slug), None)
        if artifact is None:
            return _tool_error("Public artifact not found.")
        return {
            **evidence,
            "artifact": {**artifact, "public_url": f"{PUBLIC_ARTIFACT_URL}/{slug}"},
        }
    offset = args.get("offset", 0)
    end = offset + args.get("limit", 20)
    return {
        **evidence,
        "artifacts": [_public_artifact_summary(item) for item in artifacts[offset:end]],
        "total": len(artifacts),
        "next_offset": end if end < len(artifacts) else None,
        "public_url": PUBLIC_ARTIFACT_URL,
    }


def _public_artifact_summary(artifact: dict[str, Any]) -> dict[str, Any]:
    public_url = f"{PUBLIC_ARTIFACT_URL}/{artifact['slug']}"
    fields = ("slug", "title", "state", "date", "kind", "summary", "modelRepoId")
    summary = {field: artifact[field] for field in fields if field in artifact}
    return {**summary, "public_url": public_url}


def _browse_inspirations(args: dict[str, Any]) -> dict[str, Any]:
    slug = args.get("slug")
    if slug is not None and not PUBLIC_SLUG.fullmatch(slug):
        return _tool_error("Invalid inspiration slug.")
    revision = _public_revision()
    registry = json.loads(_tracked_text(revision, INSPIRATION_REGISTRY))
    if registry["schema_version"] != 1:
        return _tool_error("Published inspiration registry schema is unavailable.")
    entries = registry["entries"]
    evidence = {
        "revision": revision,
        "source": _source_link(revision, INSPIRATION_REGISTRY),
    }
    if slug is not None:
        entry = next((record for record in entries if record["slug"] == slug), None)
        if entry is None:
            return _tool_error("Inspiration not found.")
        studies = json.loads(_tracked_text(revision, STUDY_REGISTRY))["studies"]
        studies_by_id = {study["id"]: study for study in studies}
        related = [
            {
                **studies_by_id[study_id],
                "public_url": f"https://posttrainllm.com/studies/{study_id}",
            }
            for study_id in entry["studyIds"]
        ]
        return {
            **evidence,
            "inspiration": {**entry, "public_url": f"{INSPIRATION_URL}/{slug}"},
            "related_studies": related,
            "study_source": _source_link(revision, STUDY_REGISTRY),
        }
    offset = args.get("offset", 0)
    end = offset + args.get("limit", 10)
    return {
        **evidence,
        "inspirations": [
            {
                **{key: entry[key] for key in ("slug", "name", "thread", "opening")},
                "public_url": f"{INSPIRATION_URL}/{entry['slug']}",
            }
            for entry in entries[offset:end]
        ],
        "total": len(entries),
        "next_offset": end if end < len(entries) else None,
        "public_url": INSPIRATION_URL,
    }


def _approved_mac_artifact(value: Any) -> bool:
    return isinstance(value, str) and (
        re.fullmatch(
            r"https://github\.com/PostTrainLLM/posttrainllm/releases/download/"
            r"[0-9A-Za-z][0-9A-Za-z._+-]*/[0-9A-Za-z][0-9A-Za-z._+-]*\.[dD][mM][gG]",
            value,
        )
        is not None
    )


def _mac_release_identity(record: dict[str, Any]) -> tuple[dict[str, str], bool]:
    expected = {
        "product": "PostTrainLLM",
        "platform": "macOS",
        "architecture": "Apple Silicon",
    }
    patterns = {
        "version": r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?",
        "build": r"[0-9]+",
        "minimumMacOS": r"[0-9]+(?:\.[0-9]+){0,2}",
        "recordUpdated": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
    }
    identity = dict.fromkeys(patterns, "unknown")
    for key in patterns:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            identity[key] = value
    valid = all(record.get(key) == value for key, value in expected.items()) and all(
        re.fullmatch(pattern, identity[key]) for key, pattern in patterns.items()
    )
    try:
        dt.date.fromisoformat(identity["recordUpdated"])
    except ValueError:
        valid = False
    return {**expected, **identity}, valid


def _mac_release_projection(record: dict[str, Any]) -> dict[str, Any]:
    identity, valid = _mac_release_identity(record)
    checks = record.get("verification")
    if not isinstance(checks, dict):
        checks = {}
    verification = {key: checks.get(key) is True for key in MAC_RELEASE_CHECKS}
    artifact = record.get("artifactURL")
    checksum = record.get("sha256")
    downloadable = (
        valid
        and record.get("state") == "available"
        and all(verification.values())
        and _approved_mac_artifact(artifact)
        and isinstance(checksum, str)
        and re.fullmatch(r"[0-9a-fA-F]{64}", checksum) is not None
    )
    return {
        **identity,
        "state": "available" if downloadable else "pending-notarization",
        "downloadable": downloadable,
        "artifactURL": artifact if downloadable else None,
        "sha256": checksum.lower() if downloadable else None,
        "verification": verification,
    }


def _get_mac_release(_args: dict[str, Any]) -> dict[str, Any]:
    revision = _public_revision()
    record = json.loads(_tracked_text(revision, MAC_RELEASE_RECORD))
    if not isinstance(record, dict):
        return _tool_error("Published Mac release record is unavailable.")
    return {
        "release": _mac_release_projection(record),
        "revision": revision,
        "source": _source_link(revision, MAC_RELEASE_RECORD),
        "published_manifest": MAC_RELEASE_URL,
    }


def _browse_report_cards(args: dict[str, Any]) -> dict[str, Any]:
    slug = args.get("slug")
    if slug is not None and not PUBLIC_SLUG.fullmatch(slug):
        return _tool_error("Invalid report card slug.")
    revision = _public_revision()
    entries = set(
        _git("ls-tree", "-z", "--name-only", f"{revision}:{REPORT_CARD_DIRECTORY}")
        .decode("utf-8")
        .split("\0")
    )
    slugs = sorted(
        name[:-5]
        for name in entries
        if name.endswith(".json")
        and PUBLIC_SLUG.fullmatch(name[:-5])
        and f"{name[:-5]}.html" in entries
    )
    if slug is not None and slug not in slugs:
        return _tool_error("Published report card not found.")
    offset = args.get("offset", 0)
    end = offset + args.get("limit", 10)
    selected = [slug] if slug is not None else slugs[offset:end]
    cards = []
    for published_slug in selected:
        path = f"{REPORT_CARD_DIRECTORY}/{published_slug}.json"
        report = json.loads(_tracked_text(revision, path))
        if report["schema_version"] != 1:
            return _tool_error("Published report card schema is unavailable.")
        decision = report["decision"]
        card = {
            "slug": published_slug,
            "report_card_id": report["report_card_id"],
            "title": report["title"],
            "outcome_label": decision["outcome_label"],
            "verified": decision["verified"],
            "public_url": f"{REPORT_CARD_URL}/{published_slug}",
            "source": _source_link(revision, path),
        }
        if slug is not None:
            return {"revision": revision, "card": {**card, "report": report}}
        cards.append(card)
    return {
        "revision": revision,
        "cards": cards,
        "total": len(slugs),
        "next_offset": end if end < len(slugs) else None,
    }


def _field(value: dict[str, Any], snake: str, camel: str | None = None) -> Any:
    return value.get(snake, value.get(camel or snake))


def _has_excessive_json_depth(raw: bytes) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for byte in raw:
        if in_string:
            if escaped:
                escaped = False
            elif byte == ord("\\"):
                escaped = True
            elif byte == ord('"'):
                in_string = False
        elif byte == ord('"'):
            in_string = True
        elif byte in (ord("{"), ord("[")):
            depth += 1
            if depth > MAX_FACTORY_JSON_DEPTH:
                return True
        elif byte in (ord("}"), ord("]")):
            depth -= 1
    return False


def _read_factory_receipt(run_dir: Path, filename: str) -> dict[str, Any]:
    root = ROOT / "runs"
    if run_dir.parent != root or not FACTORY_RUN_ID.fullmatch(run_dir.name):
        raise ValueError("Run directory is unavailable")
    directory_flags = (
        os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    )
    root_fd = os.open(root, directory_flags)
    try:
        run_fd = os.open(run_dir.name, directory_flags, dir_fd=root_fd)
        try:
            fd = os.open(
                filename,
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_NONBLOCK", 0),
                dir_fd=run_fd,
            )
            try:
                metadata = os.fstat(fd)
                if (
                    not stat.S_ISREG(metadata.st_mode)
                    or metadata.st_size > MAX_FACTORY_JSON_BYTES
                ):
                    raise ValueError("Local run receipt is unavailable")
                chunks = []
                remaining = MAX_FACTORY_JSON_BYTES + 1
                while remaining:
                    chunk = os.read(fd, min(remaining, 4096))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)
                raw = b"".join(chunks)
                if len(raw) > MAX_FACTORY_JSON_BYTES:
                    raise ValueError("Local run receipt is unavailable")
                if _has_excessive_json_depth(raw):
                    raise ValueError("Local run receipt is unavailable")
                try:
                    source = json.loads(raw)
                except RecursionError as exc:
                    raise ValueError("Local run receipt is unavailable") from exc
            finally:
                os.close(fd)
        finally:
            os.close(run_fd)
    finally:
        os.close(root_fd)
    if not isinstance(source, dict):
        raise ValueError("Local run receipt is unavailable")
    return source


FACTORY_PHASES = {
    "created",
    "data-ready",
    "training",
    "trained",
    "evaluating",
    "evaluated",
    "packaging",
    "packaged",
    "reporting",
    "decided",
    "failed",
}


def _factory_status_fields(
    expected_run_id: str, source: dict[str, Any]
) -> tuple[int, str, str]:
    run_id = _field(source, "run_id", "runId")
    revision = _field(source, "revision")
    phase = _field(source, "phase")
    updated_at = _field(source, "updated_at", "updatedAt")
    schema = _field(source, "schema_version", "schemaVersion")
    if (
        type(schema) is not int
        or schema != 1
        or run_id != expected_run_id
        or not isinstance(run_id, str)
        or not FACTORY_RUN_ID.fullmatch(run_id)
        or type(revision) is not int
        or revision < 1
        or not isinstance(phase, str)
        or phase not in FACTORY_PHASES
        or not isinstance(updated_at, str)
        or len(updated_at) > 40
    ):
        raise ValueError("Local run receipt is unavailable")
    return revision, phase, updated_at


def _factory_status_is_stale(phase: str, updated_at: str) -> bool:
    try:
        parsed = dt.datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError
        updated_utc = parsed.astimezone(dt.timezone.utc)
    except (OverflowError, ValueError) as exc:
        raise ValueError("Local run receipt is unavailable") from exc
    age = dt.datetime.now(dt.timezone.utc) - updated_utc
    return phase not in {"decided", "failed"} and age.total_seconds() > 24 * 60 * 60


def _factory_failure(source: dict[str, Any], phase: str) -> dict[str, str] | None:
    if phase != "failed":
        return None
    failure = _field(source, "failure")
    code = _field(failure, "code") if isinstance(failure, dict) else None
    if not isinstance(code, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9._-]{0,63}", code
    ):
        raise ValueError("Local run receipt is unavailable")
    return {"code": code}


def _factory_status(run_dir: Path) -> dict[str, Any]:
    """Read and project only bounded lifecycle metadata; do not touch other run files."""
    source = _read_factory_receipt(run_dir, "run-status.json")
    revision, phase, updated_at = _factory_status_fields(run_dir.name, source)
    result: dict[str, Any] = {
        "run_id": run_dir.name,
        "revision": revision,
        "phase": phase,
        "updated_at": updated_at,
        "stale": _factory_status_is_stale(phase, updated_at),
        "imported": _field(source, "imported") is True,
    }
    failure = _factory_failure(source, phase)
    if failure is not None:
        result["failure"] = failure
    return result


def _factory_run_directories(root: Path) -> list[Path] | None:
    candidates = []
    with os.scandir(root) as entries:
        for index, entry in enumerate(entries, start=1):
            if index > MAX_FACTORY_DIRECTORY_ENTRIES:
                return None
            if entry.is_dir(follow_symlinks=False) and FACTORY_RUN_ID.fullmatch(
                entry.name
            ):
                candidates.append(root / entry.name)
    return sorted(candidates, key=lambda path: path.name)


def _factory_run_matches(status: dict[str, Any], wanted: str) -> bool:
    phase = status["phase"]
    return (
        wanted == "all"
        or (wanted == "active" and phase not in {"decided", "failed"})
        or (wanted == "terminal" and phase in {"decided", "failed"})
        or (wanted == "failed" and phase == "failed")
        or (wanted == "imported" and status["imported"])
        or (wanted == "stale" and status["stale"])
    )


def _factory_filter_error(wanted: Any) -> str | None:
    if wanted in ("all", "active", "terminal", "failed", "imported", "stale"):
        return None
    return "Invalid filter. Use all, active, terminal, failed, imported, or stale."


def _factory_limit_error(limit: Any) -> str | None:
    if type(limit) is int and 1 <= limit <= MAX_FACTORY_RUNS:
        return None
    return f"Invalid limit. Use an integer from 1 to {MAX_FACTORY_RUNS}."


def _list_factory_runs(args: dict[str, Any]) -> dict[str, Any]:
    root = ROOT / "runs"
    wanted = args.get("filter", "all")
    error = _factory_filter_error(wanted)
    if error:
        return _tool_error(error)
    limit = args.get("limit", 10)
    error = _factory_limit_error(limit)
    if error:
        return _tool_error(error)
    if root.is_symlink():
        return _tool_error("Local run directory is unavailable.")
    if not root.exists():
        return {"runs": [], "truncated": False}
    if not root.is_dir():
        return _tool_error("Local run directory is unavailable.")
    try:
        candidates = _factory_run_directories(root)
        if candidates is None:
            return _tool_error(
                "Run directory exceeds the safe listing limit; refusing partial results."
            )
        statuses = []
        for run_dir in candidates:
            try:
                statuses.append(_factory_status(run_dir))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
        statuses.sort(
            key=lambda status: (
                dt.datetime.fromisoformat(
                    status["updated_at"].replace("Z", "+00:00")
                ).astimezone(dt.timezone.utc),
                status["run_id"],
            ),
            reverse=True,
        )
        selected = [
            status for status in statuses if _factory_run_matches(status, wanted)
        ]
        return {"runs": selected[:limit], "truncated": len(selected) > limit}
    except OSError:
        return _tool_error("Local run status is unavailable.")


def _get_factory_run(args: dict[str, Any]) -> dict[str, Any]:
    run_id = args.get("run_id")
    if not isinstance(run_id, str) or not FACTORY_RUN_ID.fullmatch(run_id):
        return _tool_error("Invalid run_id.")
    try:
        return {"run": _factory_status(ROOT / "runs" / run_id)}
    except (OSError, ValueError, json.JSONDecodeError):
        return _tool_error("Run status not found or invalid.")


def _factory_scores(receipt: dict[str, Any]) -> dict[str, Any]:
    score = receipt.get("score")
    if not _finite_number(score):
        raise ValueError("Evaluation score is unavailable")
    result = {"score": score}
    for field, label in (
        ("latencyMs", "latency_ms"),
        ("peakRssMb", "peak_rss_mb"),
        ("tokensPerSecond", "tokens_per_second"),
    ):
        value = receipt.get(field)
        if _finite_number(value) and value >= 0:
            result[label] = value
    if type(receipt.get("passed")) is bool:
        result["passed"] = receipt["passed"]
    return result


def _factory_decision(run_dir: Path) -> str | None:
    try:
        decision = _read_factory_receipt(run_dir, "decision.json").get("decision")
    except FileNotFoundError:
        return None
    if decision in (
        "ship",
        "reject",
        "retry-data",
        "retry-training",
        "retry-eval",
        "park",
    ):
        return decision
    return None


def _get_factory_run_scorecard(args: dict[str, Any]) -> dict[str, Any]:
    run_id = args.get("run_id")
    if not isinstance(run_id, str) or not FACTORY_RUN_ID.fullmatch(run_id):
        return _tool_error("Invalid run_id.")
    directory = ROOT / "runs" / run_id
    try:
        baseline = _read_factory_receipt(directory, "eval-baseline.json")
        candidate = _read_factory_receipt(directory, "eval-candidate.json")
        first, second = _factory_scores(baseline), _factory_scores(candidate)
        suite = baseline.get("suite")
        same_suite = (
            isinstance(suite, str)
            and bool(suite.strip())
            and suite == candidate.get("suite")
        )
        delta = second["score"] - first["score"] if same_suite else None
        return {
            "run_id": run_id,
            "baseline": first,
            "candidate": second,
            "same_declared_suite": same_suite,
            "score_delta": delta if _finite_number(delta) else None,
            "decision": _factory_decision(directory),
        }
    except (OSError, ValueError, json.JSONDecodeError):
        return _tool_error("Local evaluation receipts are unavailable or invalid.")


def _excerpt(text: str, args: dict[str, Any]) -> dict[str, Any]:
    offset = args.get("offset", 0)
    end = min(len(text), offset + args.get("limit", 4000))
    return {
        "text": text[offset:end],
        "next_offset": end if end < len(text) else None,
    }


def _read_experiment_evidence(args: dict[str, Any]) -> dict[str, Any]:
    try:
        revision = _public_revision()
        archive = json.loads(_tracked_text(revision, "docs/attempts.json"))
        attempt = _find(archive["attempts"], args["experiment_id"])
        if attempt is None:
            return _tool_error("Experiment not found in the public snapshot.")
        entries = list(dict.fromkeys([attempt["source"], *attempt["evidence_sources"]]))
        index = args.get("source_index", 0)
        if index >= len(entries):
            return _tool_error("Source index not found for that experiment.")
        selected = entries[index]
        sources = [_source_link(revision, entry) for entry in entries]
        result = {
            "experiment_id": attempt["id"],
            "public_url": f"{EXPERIMENTS_URL}/{attempt['id']}",
            "revision": revision,
            "sources": sources,
            "source_index": index,
            "source_url": sources[index],
        }
        if selected.startswith("https://"):
            return {"evidence": {**result, "availability": "external_link"}}
        text = _tracked_text(revision, selected.partition("#")[0])
        return {
            "evidence": {
                **result,
                "availability": "excerpt",
                **_excerpt(text, args),
            }
        }
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError):
        return _tool_error("The public evidence snapshot or source is unavailable.")


def _finite_number(value: Any) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _training_log_error() -> dict[str, Any]:
    return _tool_error("Invalid or oversized training log payload.")


def _numeric_point(
    item: dict[str, Any], field: str, step: int
) -> dict[str, int | float] | None:
    value = item.get(field)
    return {"step": step, "value": value} if _finite_number(value) else None


def _append_training_event(item: dict[str, Any], result: dict[str, Any]) -> int:
    counts = result["event_counts"]
    kind = item.get("type")
    if kind == "meta":
        counts["meta"] += 1
        return 0
    if kind not in ("step", "val", "done"):
        return 0

    step = item.get("step")
    if type(step) is not int or step < 0:
        return 1
    if kind == "step":
        counts["steps"] += 1
        for key, field in (
            ("loss_series", "loss"),
            ("learning_rate_series", "lr"),
            ("step_rate_series", "step_per_s"),
        ):
            point = _numeric_point(item, field, step)
            if point is not None:
                result[key].append(point)
        if item.get("spike") is True:
            result["spike_steps"].append(step)
    elif kind == "val":
        point = _numeric_point(item, "val_loss", step)
        if point is not None:
            result["validation_loss_series"].append(point)
            counts["validations"] += 1
    else:
        counts["completed"] += 1
    return 1


def _summarize_training_log(args: dict[str, Any]) -> dict[str, Any]:
    text = args["jsonl"]
    try:
        if len(text.encode("utf-8")) > MAX_TRAIN_LOG_BYTES:
            return _training_log_error()
    except UnicodeEncodeError:
        return _training_log_error()

    summary: dict[str, Any] = {
        "event_counts": {"steps": 0, "validations": 0, "completed": 0, "meta": 0},
        "loss_series": [],
        "learning_rate_series": [],
        "validation_loss_series": [],
        "step_rate_series": [],
        "spike_steps": [],
    }
    nonempty_lines = 0
    event_count = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        nonempty_lines += 1
        if nonempty_lines > MAX_TRAIN_LOG_LINES:
            return _training_log_error()
        try:
            item = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(item, dict):
            event_count += _append_training_event(item, summary)
            if event_count > MAX_TRAIN_LOG_EVENTS:
                return _training_log_error()

    counts = summary["event_counts"]
    summary["status"] = (
        "completed"
        if counts["completed"]
        else "in_progress"
        if counts["steps"] or counts["validations"]
        else "no_events"
    )
    summary["provenance"] = {
        "source": "caller_supplied_payload",
        "format": "posttrainllm_train_jsonl",
        "schema_version": 1,
    }
    return {"summary": summary}


def _comparison_training_runs(logs: Any) -> list[dict[str, Any]]:
    if (
        not isinstance(logs, list)
        or not 2 <= len(logs) <= MAX_TRAIN_LOG_COMPARISON_RUNS
        or any(not isinstance(log, str) for log in logs)
    ):
        raise ValueError
    if sum(len(log.encode("utf-8")) for log in logs) > MAX_TRAIN_LOG_BYTES:
        raise ValueError
    results = []
    for log in logs:
        parsed = _summarize_training_log({"jsonl": log})
        if "summary" not in parsed:
            raise ValueError
        results.append(parsed["summary"])
    return results


def _compare_training_logs(args: dict[str, Any]) -> dict[str, Any]:
    metric = args.get("metric", "loss")
    if metric not in TRAIN_LOG_COMPARISON_METRICS:
        return _tool_error("Unknown training log metric.")
    try:
        runs = _comparison_training_runs(args["logs"])
    except ValueError:
        return _training_log_error()

    field = TRAIN_LOG_COMPARISON_METRICS[metric]
    series = [{point["step"]: point["value"] for point in run[field]} for run in runs]
    spikes = [set(run["spike_steps"]) for run in runs] if metric == "loss" else []
    step_sets = [set(points) for points in series]
    steps = sorted(set.union(*step_sets))
    offset = args.get("offset", 0)
    end = min(len(steps), offset + args.get("limit", 50))
    return {
        "metric": metric,
        "runs": [
            {
                "run": index,
                "status": run["status"],
                "event_counts": run["event_counts"],
                "observed_steps": len(points),
            }
            for index, (run, points) in enumerate(zip(runs, series), start=1)
        ],
        "rows": [
            {
                "step": step,
                "values": [points.get(step) for points in series],
                "spike_runs": [
                    index
                    for index, marked in enumerate(spikes, start=1)
                    if step in marked
                ],
            }
            for step in steps[offset:end]
        ],
        "total_steps": len(steps),
        "shared_steps": len(set.intersection(*step_sets)),
        "next_offset": end if end < len(steps) else None,
        "provenance": runs[0]["provenance"],
    }


def _trace_count(value: Any) -> int:
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ValueError
    return value


def _trace_milliseconds(value: Any) -> float:
    if not _finite_number(value) or not 0 <= value <= 1_000_000_000:
        raise ValueError
    return float(value)


def _trace_stages(spans: list[dict[str, Any]]) -> dict[str, float]:
    stages: dict[str, float] = {}
    for span in spans:
        if not isinstance(span, dict) or not isinstance(span.get("name"), str):
            raise ValueError
        name = span["name"]
        key = name if name in TRACE_SPAN_NAMES else "other"
        stages[key] = stages.get(key, 0.0) + _trace_milliseconds(span.get("durationMs"))
    return stages


def _trace_tokens(tokens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    timings = []
    indexes = set()
    for token in tokens:
        if not isinstance(token, dict):
            raise ValueError
        index = _trace_count(token.get("index"))
        if index in indexes:
            raise ValueError
        indexes.add(index)
        parts = {
            f"{name}_ms": _trace_milliseconds(token.get(field))
            for field, name in TRACE_TOKEN_TIMINGS.items()
        }
        timings.append({"index": index, **parts, "total_ms": sum(parts.values())})
    return timings


def _trace_summary(trace: Any) -> dict[str, Any]:
    if not isinstance(trace, dict):
        raise ValueError
    cache, spans, tokens = (trace.get(key) for key in ("cache", "spans", "tokens"))
    if (
        not isinstance(cache, dict)
        or type(cache.get("enabled")) is not bool
        or type(cache.get("hit")) is not bool
        or not isinstance(spans, list)
        or not isinstance(tokens, list)
        or len(spans) + len(tokens) > MAX_INFERENCE_TRACE_ROWS
    ):
        raise ValueError
    total_ms = _trace_milliseconds(trace.get("totalMs"))
    stages = _trace_stages(spans)
    timings = _trace_tokens(tokens)
    for name in TRACE_TOKEN_TIMINGS.values():
        duration_ms = sum(token[f"{name}_ms"] for token in timings)
        if duration_ms > 0:
            stages[f"tokens.{name}"] = duration_ms
    stage_order = sorted(stages.items(), key=lambda stage: (-stage[1], stage[0]))
    token_order = sorted(
        timings, key=lambda token: (-token["total_ms"], token["index"])
    )
    return {
        "total_ms": total_ms,
        "prompt_tokens": _trace_count(trace.get("promptTokens")),
        "generated_tokens": _trace_count(trace.get("generatedTokens")),
        "cache": {
            "enabled": cache["enabled"],
            "hit": cache["hit"],
            "prefix_tokens": _trace_count(cache.get("prefixTokens")),
        },
        "budget_ms": TRACE_BUDGET_MS,
        "over_budget_ms": max(0.0, total_ms - TRACE_BUDGET_MS),
        "stages": [
            {"name": name, "duration_ms": duration_ms}
            for name, duration_ms in stage_order
        ],
        "token_timing_count": len(timings),
        "slowest_tokens": token_order[:12],
    }


def _summarize_inference_trace(args: dict[str, Any]) -> dict[str, Any]:
    error = "Invalid or oversized PostTrainLLM inference trace."
    try:
        raw = args["trace_json"].encode("utf-8")
        if len(raw) > MAX_INFERENCE_TRACE_BYTES or _has_excessive_json_depth(raw):
            return _tool_error(error)
        summary = _trace_summary(json.loads(raw))
    except ValueError:
        return _tool_error(error)
    return {"summary": summary}


def _sae_number(value: Any) -> float:
    if type(value) not in (int, float, str):
        raise ValueError
    try:
        result = float(value)
    except OverflowError as error:
        raise ValueError from error
    if not math.isfinite(result):
        raise ValueError
    return result


def _sae_count(value: Any) -> int:
    result = _sae_number(value)
    if not result.is_integer() or not 0 <= result <= MAX_SAE_SAFE_COUNT:
        raise ValueError
    return int(result)


def _sae_metric_row(line: str) -> dict[str, Any]:
    value = json.loads(line)
    if not isinstance(value, dict) or not SAE_REQUIRED_FIELDS <= value.keys():
        raise ValueError
    raw_layers = value.get("layers") or [value.get("layer", 0)]
    if not isinstance(raw_layers, list) or len(raw_layers) > MAX_LAYERS_PER_GROUP:
        raise ValueError
    return {
        "step": _sae_count(value["step"]),
        "layers": [_sae_count(layer) for layer in raw_layers],
        "d_model": _sae_count(value["d_model"]),
        "d_features": _sae_count(value["d_features"]),
        "mse": _sae_number(value["mse"]),
        "l0_per_sample": _sae_number(value["l0_per_sample"]),
        "l0_frac": _sae_number(value["l0_frac"]),
    }


def _sae_timeline_summary(
    jsonl: str, group_id: str | None, offset: int, limit: int
) -> dict[str, Any]:
    lines = jsonl.split("\n")
    if len(lines) > MAX_SAE_TIMELINE_LINES:
        raise ValueError("The SAE timeline has too many lines.")
    timeline: list[dict[str, Any]] = []
    skipped = 0
    for line in lines:
        if not line.strip():
            continue
        try:
            row = _sae_metric_row(line)
        except (ValueError, RecursionError):
            skipped += 1
            continue
        timeline.append(row)
    timeline.sort(key=lambda row: row["step"])

    groups: dict[tuple[int, ...], list[dict[str, Any]]] = {}
    for row in timeline:
        layers = tuple(row["layers"])
        groups.setdefault(layers, []).append(row)
        if len(groups) > MAX_LAYER_GROUPS:
            raise ValueError("The SAE timeline has too many layer groups.")

    ordered = {",".join(map(str, layers)): groups[layers] for layers in sorted(groups)}
    if group_id is not None and group_id not in ordered:
        raise ValueError("That SAE layer group is absent from the supplied timeline.")
    rows = timeline if group_id is None else ordered[group_id]
    end = offset + limit
    return {
        "source": SAE_TIMELINE_URL,
        "row_count": len(timeline),
        "skipped_rows": skipped,
        "groups": [
            {
                "id": group,
                "row_count": len(items),
                "first_step": items[0]["step"],
                "last_step": items[-1]["step"],
            }
            for group, items in ordered.items()
        ],
        "selected_group": group_id,
        "latest": rows[-1] if rows else None,
        "rows": rows[offset:end],
        "next_offset": end if end < len(rows) else None,
    }


def _summarize_sae_timeline(args: dict[str, Any]) -> dict[str, Any]:
    try:
        raw = args["jsonl"].encode("utf-8")
    except UnicodeError:
        return _tool_error("Provide a UTF-8 SAE timeline.")
    if len(raw) > MAX_SAE_TIMELINE_BYTES or _has_excessive_json_depth(raw):
        return _tool_error("The SAE timeline exceeds the input limit.")
    try:
        return _sae_timeline_summary(
            args["jsonl"],
            args.get("layer_group"),
            args.get("offset", 0),
            args.get("limit", 50),
        )
    except ValueError as error:
        return _tool_error(str(error))


TOOL_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in TOOLS}
TOOL_HANDLERS = {
    "list_recipes": _list_recipes,
    "get_recipe": _get_recipe,
    "list_learning_paths": _list_learning_paths,
    "get_learning_path": _get_learning_path,
    "browse_learning_sessions": _browse_learning_sessions,
    "list_experiments": _list_experiments,
    "get_experiment": _get_experiment,
    "read_experiment_evidence": _read_experiment_evidence,
    "browse_studies": _browse_studies,
    "browse_learning_artifacts": _browse_learning_artifacts,
    "browse_benchmarks": _browse_benchmarks,
    "inspect_benchmark_replay": _inspect_benchmark_replay,
    "browse_saved_evaluations": _browse_saved_evaluations,
    "browse_gallery_catalog": _browse_gallery_catalog,
    "inspect_playground_checkpoint": _inspect_playground_checkpoint,
    "browse_playground_training_presets": _browse_playground_training_presets,
    "estimate_playground_training": _estimate_playground_training,
    "prepare_playground_config_link": _prepare_playground_config_link,
    "prepare_kitchen_data": _prepare_kitchen_data,
    "browse_gallery_leaderboard": _browse_gallery_leaderboard,
    "browse_public_artifacts": _browse_public_artifacts,
    "browse_inspirations": _browse_inspirations,
    "get_mac_release": _get_mac_release,
    "browse_report_cards": _browse_report_cards,
    "summarize_training_log": _summarize_training_log,
    "compare_training_logs": _compare_training_logs,
    "summarize_inference_trace": _summarize_inference_trace,
    "summarize_sae_timeline": _summarize_sae_timeline,
    "list_factory_runs": _list_factory_runs,
    "get_factory_run": _get_factory_run,
    "get_factory_run_scorecard": _get_factory_run_scorecard,
}


def _tool_is_available(name: str) -> bool:
    if name == "get_factory_run_scorecard":
        return local_factory_scorecards
    return local_factory_status or name not in FACTORY_TOOLS


def _tool_call(name: Any, arguments: Any) -> dict[str, Any]:
    if (
        not isinstance(name, str)
        or name not in TOOL_SCHEMAS
        or not _tool_is_available(name)
    ):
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
    return (
        result
        if result.get("isError")
        else _tool_success(
            result,
            embed_download=name == "prepare_kitchen_data",
            link_download=name == "inspect_benchmark_replay"
            and arguments.get("mode") == "download",
        )
    )


def _sample_gallery_model(cli: Path, args: dict[str, Any]) -> dict[str, Any]:
    import native_gallery_sample

    model_id, request = native_gallery_sample.parse_request(args)
    revision = _public_revision()
    manifest = json.loads(_tracked_text(revision, GALLERY_MANIFEST))
    model = _find(manifest["models"], model_id)
    filename = model_id + ".bin"
    if (
        model is None
        or model.get("file") != filename
        or model.get("url")
        or type(model.get("fileBytes")) is not int
        or not 0 < model["fileBytes"] <= native_gallery_sample.MAX_MODEL_BYTES
    ):
        raise native_gallery_sample.SampleError(
            "No bundled gallery model matches that ID."
        )
    model_path = f"browser/public/gallery/{filename}"
    model_bytes = _read_tracked_blob(revision, model_path, model["fileBytes"])
    if len(model_bytes) != model["fileBytes"]:
        raise native_gallery_sample.SampleError(
            "The bundled model does not match its gallery entry."
        )
    return {
        **native_gallery_sample.sample(cli, filename, model_bytes, request),
        "model_id": model_id,
        "revision": revision,
        "source": _source_link(revision, model_path),
    }


def _enable_native_cli_tools(cli: Path, *, gallery_sampling: bool = False) -> None:
    import native_cli
    import native_eval_compare
    import native_eval_gate
    import native_model_check

    def register(tool, execute, error_type, failure):
        def call(arguments: dict[str, Any]) -> dict[str, Any]:
            try:
                return execute(cli, arguments)
            except (error_type, native_cli.NativeCLIError) as exc:
                return _tool_error(str(exc))
            except (ValueError, OSError, subprocess.SubprocessError):
                return _tool_error(failure)

        name = tool["name"]
        TOOLS.append(tool)
        TOOL_SCHEMAS[name] = tool["inputSchema"]
        TOOL_HANDLERS[name] = call

    register(
        native_model_check.TOOL,
        native_model_check.check,
        native_model_check.CheckError,
        "Native model compatibility check failed.",
    )
    register(
        native_eval_gate.TOOL,
        native_eval_gate.evaluate,
        native_eval_gate.GateInputError,
        "Native frozen evaluation gate failed.",
    )
    if Path("/dev/fd").is_dir():
        register(
            native_eval_compare.TOOL,
            native_eval_compare.compare,
            native_eval_compare.EvalCompareError,
            "Native evaluation comparison failed.",
        )
    if gallery_sampling:
        import native_gallery_sample

        register(
            native_gallery_sample.TOOL,
            _sample_gallery_model,
            native_gallery_sample.SampleError,
            "Native gallery sampling failed.",
        )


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
        "instructions": INSTRUCTIONS,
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


def _discover(request_id: Any, params_metadata: bool) -> dict[str, Any]:
    result = {
        "capabilities": {"tools": {}},
        "instructions": INSTRUCTIONS,
    }
    response = {"jsonrpc": "2.0", "id": request_id, "result": result}
    server_metadata = {"io.modelcontextprotocol/serverInfo": SERVER_INFO}
    if params_metadata:
        result.update(
            resultType="complete",
            supportedVersions=[PROTOCOL_VERSION],
            _meta=server_metadata,
            **PRIVATE_CACHE_HINTS,
        )
    else:
        result["protocolVersions"] = [PROTOCOL_VERSION]
        response["_meta"] = server_metadata
    return response


# Only catalogued reads share a view. Optional native, HTTP status and
# scorecard tools keep their separate contracts and opt-in checks.
TOOL_VIEWS = {
    "explore_learning": (
        "Find recipes, learning paths and study materials",
        {
            "recipes": "list_recipes",
            "recipe": "get_recipe",
            "paths": "list_learning_paths",
            "path": "get_learning_path",
            "sessions": "browse_learning_sessions",
            "studies": "browse_studies",
            "artifacts": "browse_learning_artifacts",
            "inspirations": "browse_inspirations",
        },
    ),
    "read_experiments": (
        "Find experiments, outcomes and pinned evidence",
        {
            "search": "list_experiments",
            "detail": "get_experiment",
            "evidence": "read_experiment_evidence",
            "reports": "browse_report_cards",
        },
    ),
    "explore_evaluations": (
        "Read benchmarks, replays and saved evaluation scores",
        {
            "benchmarks": "browse_benchmarks",
            "replay": "inspect_benchmark_replay",
            "scores": "browse_saved_evaluations",
        },
    ),
    "browse_releases": (
        "Browse gallery models, rankings, artifacts and Mac releases",
        {
            "gallery": "browse_gallery_catalog",
            "rankings": "browse_gallery_leaderboard",
            "artifacts": "browse_public_artifacts",
            "mac": "get_mac_release",
        },
    ),
    "prepare_playground": (
        "Inspect a checkpoint or prepare training inputs without starting a run",
        {
            "checkpoint": "inspect_playground_checkpoint",
            "presets": "browse_playground_training_presets",
            "estimate": "estimate_playground_training",
            "config": "prepare_playground_config_link",
            "kitchen": "prepare_kitchen_data",
        },
    ),
    "analyze_traces": (
        "Summarize supplied training logs, inference traces or SAE timelines",
        {
            "training": "summarize_training_log",
            "compare": "compare_training_logs",
            "inference": "summarize_inference_trace",
            "sae": "summarize_sae_timeline",
        },
    ),
    "read_factory": (
        "Read local factory run status",
        {
            "runs": "list_factory_runs",
            "run": "get_factory_run",
        },
    ),
}


def _visible_tools() -> list[dict[str, Any]]:
    available = {t["name"]: t for t in TOOLS if _tool_is_available(t["name"])}
    visible = []
    for name, (description, choices) in TOOL_VIEWS.items():
        properties = {}
        for key, operation in choices.items():
            if tool := available.pop(operation, None):
                properties[key] = {
                    **tool["inputSchema"],
                    "description": tool["description"],
                }
        if properties:
            visible.append(
                {
                    "name": name,
                    "description": description
                    + ". Supply exactly one named option with its arguments.",
                    "annotations": {"readOnlyHint": True, "openWorldHint": False},
                    "inputSchema": {
                        "type": "object",
                        "properties": properties,
                        "additionalProperties": False,
                        "minProperties": 1,
                        "maxProperties": 1,
                    },
                }
            )
    return [*visible, *available.values()]


def _tool_list(_: Any) -> dict[str, Any]:
    return {
        "resultType": "complete",
        "tools": _visible_tools(),
    }


def _tool_dispatch(params: Any) -> dict[str, Any]:
    params = params if isinstance(params, dict) else {}
    name = params.get("name")
    arguments = params.get("arguments", {})
    if isinstance(name, str) and name in TOOL_VIEWS:
        choices = TOOL_VIEWS[name][1]
        if not any(_tool_is_available(operation) for operation in choices.values()):
            return _tool_error("Unknown tool.")
        if not isinstance(arguments, dict) or len(arguments) != 1:
            return _tool_error("Supply exactly one named option.")
        key, arguments = next(iter(arguments.items()))
        if key not in choices:
            return _tool_error("Unknown option.")
        name = choices[key]
    return _tool_call(name, arguments)


def _ping(_: Any) -> dict[str, Any]:
    return {}


METHOD_HANDLERS = {
    "ping": _ping,
    "tools/list": _tool_list,
    "tools/call": _tool_dispatch,
}


def _method_result(
    request_id: Any, method: str, params: Any, params_metadata: bool
) -> dict[str, Any]:
    if method == "server/discover":
        return _discover(request_id, params_metadata)
    handler = METHOD_HANDLERS.get(method)
    if handler is None:
        return _error_response(request_id, -32601, "Method not found")
    response = {"jsonrpc": "2.0", "id": request_id, "result": handler(params)}
    if not legacy_session:
        envelope = response["result"] if params_metadata else response
        envelope["_meta"] = {"io.modelcontextprotocol/serverInfo": SERVER_INFO}
        if params_metadata and method == "tools/list":
            envelope.update(PRIVATE_CACHE_HINTS)
    return response


def _handle(message: Any) -> dict[str, Any] | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return None
    method = message.get("method")
    request_id = message.get("id")
    if method is None or request_id is None:
        return None
    params = message.get("params")
    if method == "initialize":
        return _initialize(request_id, params)
    params_metadata = isinstance(params, dict) and "_meta" in params
    if not legacy_session:
        metadata = params["_meta"] if params_metadata else message.get("_meta")
        error = _modern_metadata_error(request_id, metadata)
        if error is not None:
            return error
    return _method_result(request_id, method, params, params_metadata)


def main() -> int:
    global local_factory_scorecards, local_factory_status
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local-factory-status",
        action="store_true",
        help="Expose bounded lifecycle status from this checkout's runs/ directory.",
    )
    parser.add_argument(
        "--local-factory-scorecards",
        action="store_true",
        help="Expose the numeric evaluation receipts and recorded decisions in local run directories.",
    )
    parser.add_argument(
        "--native-model-check-cli",
        type=Path,
        metavar="ABSOLUTE_PATH",
        help="Expose read-only native tools through a trusted installed PostTrainLLM CLI.",
    )
    parser.add_argument(
        "--native-gallery-sampling",
        action="store_true",
        help="Enable local gallery generation with a CLI that supports sample --json-stdin.",
    )
    parser.add_argument(
        "--local-serve-port",
        type=int,
        help="Read Serve counters on this loopback port.",
    )
    options = parser.parse_args()
    if options.native_gallery_sampling and options.native_model_check_cli is None:
        parser.error("--native-gallery-sampling requires --native-model-check-cli")
    if options.local_serve_port is not None:
        if not 1024 <= options.local_serve_port <= 65535:
            parser.error("--local-serve-port requires a port between 1024 and 65535")
        import serve_status

        def status(_: dict[str, Any]) -> dict[str, Any]:
            try:
                return serve_status.read(options.local_serve_port)
            except ValueError:
                return _tool_error("Local Serve status unavailable.")

        tool = serve_status.TOOL
        TOOLS.append(tool)
        TOOL_SCHEMAS[tool["name"]] = tool["inputSchema"]
        TOOL_HANDLERS[tool["name"]] = status
    local_factory_status = options.local_factory_status
    local_factory_scorecards = options.local_factory_scorecards
    if options.native_model_check_cli is not None:
        cli = options.native_model_check_cli.expanduser()
        if not cli.is_absolute() or not cli.is_file() or not os.access(cli, os.X_OK):
            parser.error(
                "--native-model-check-cli requires an absolute executable path"
            )
        _enable_native_cli_tools(
            cli.resolve(), gallery_sampling=options.native_gallery_sampling
        )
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
