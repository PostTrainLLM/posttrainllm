# Local MCP discovery

PostTrainLLM exposes a small read-only Model Context Protocol server for agent
clients. It uses the [2026-07-28 stateless protocol](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)
with fallback support for the [2025-11-25 initialize handshake](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle).
It reads the tracked recipe registry, learning-path registry, and public
experiment archive in `docs/attempts.json`. It also summarizes numeric metrics
from training-log JSONL supplied in the tool call.

Start it from a local client using the repository's Python 3 interpreter:

```json
{
  "mcpServers": {
    "posttrainllm": {
      "command": "python3",
      "args": ["/absolute/path/to/posttrainllm/scripts/mcp/server.py"]
    }
  }
}
```

The stdio JSON-RPC server advertises six tools by default. Supply one named
option with its own argument object per call. For example,
`{"name":"explore_learning","arguments":{"recipes":{}}}` lists recipes.
Pass the option inside the tool arguments. Older clients can continue calling
individual operations such as `list_recipes` with their original arguments.

| Tool | Options |
| --- | --- |
| `explore_learning` | recipes, recipe, paths, path, sessions, studies, artifacts, inspirations |
| `read_experiments` | search, detail, evidence, reports |
| `explore_evaluations` | benchmarks, replay, scores |
| `browse_releases` | gallery, rankings, artifacts, mac |
| `prepare_playground` | checkpoint, presets, estimate, config, kitchen |
| `analyze_traces` | training, compare, inference, sae |

Experiment search supports keyword, family, status, and pagination. Each
record links to its public dossier. Detail results include the recorded outcome,
evidence, confidence, lessons, and experiment lineage where available.

`read_experiment_evidence` lists the dossier's source links and returns an
excerpt of the selected source. Source 0 is the primary source. The response
pins repository links to the cached public `origin/main` revision and includes
`next_offset` for pagination. External sources are returned as links.

`browse_learning_sessions` lists ready sessions in the Ground-up Foundations
and Inference Systems routes. Pass a `session_id` to read its lessons, exercise,
mastery gate, and recall prompts. Inference sessions also expose their public
starter, checks, and evidence prompts where available. Set
`include_solutions: true` to request the public answer guide after an attempt.
Session progress and learner answers stay in the browser. After editing public
session content, refresh the projection with
`node scripts/mcp/generate-learning-sessions.mjs`.

`browse_studies` and `browse_learning_artifacts` list the public dossiers when
called without an ID. Pass an ID from the list to read the study findings or
the artifact's build and evaluation guidance. Both tools link to the published
dossier and pin the source registry to the cached public revision.

`browse_benchmarks` lists the three public benchmark reports and their reported
status. Pass a benchmark ID to see the protocol, qualification and section names.
Pass a section to read bounded JSON text from the retained report, including
game replays or Chess's candidate model matrix. Follow `next_offset` to read
another page, and use the pinned `source` link to verify the exact evidence.

`inspect_benchmark_replay` opens one position from a public benchmark without
running a model. Pass the benchmark ID alone for its selectors. For Chess,
use `puzzle` with the listed model ID and puzzle index, or `match` with the
match index and frame. Use `episode` for 2048 with an episode index and frame,
including its terminal board, or `game` for one Arena panel. Index and frame
arguments start at zero. Use `download` for a pinned JSON resource with its
byte count and checksum. It is the retained JSON used by the browser. Its
formatting can differ from the browser's generated download.

`browse_saved_evaluations` lists published results from the Mac Eval archive.
Pass a listed slug to page through scores, sample counts, checkpoint steps,
metrics, and baseline markers. Sources pin the public Git revision.

`browse_gallery_catalog` reads the Playground gallery in display order. Pass a
`model_id` for its exact manifest entry with its model, corpus, sample, and
published benchmark fields where available. The response links to the public
manifest and pins the source revision.

Use `inspect_playground_checkpoint` to read the saved model configuration,
final loss, best observed validation point, and loss chart from a tracked
gallery `model_id`. For a checkpoint you saved, instead supply the 12-byte
TGPT prefix followed by its complete JSON header as standard
`header_base64`. The prefix stores the header byte length as a little-endian
uint32 at offset eight. Do not pass the remaining state bytes. The header
limit is 1 MB. Checkpoints without a tracked blob report `not_tracked`
rather than falling back to an unpinned copy.

This is a metadata view. It never opens a caller-selected path or expands
weights. A supplied header cannot prove the rest of the file exists. Corpus
and sample text are omitted, and unknown loss or validation values remain
null. Nothing is trained or generated.

`browse_playground_training_presets` lists the built-in options in the browser
Playground's size picker, or looks up one by `preset_id`. It returns the
preset configuration, parameter estimate, backend, Memory64 requirement, and
a single-threaded WASM SIMD estimate for a 10 ms reference CPU probe. WebGPU
presets omit a time estimate, matching the Playground's sizing display. The
reference estimate does not measure the caller's machine or start a run.
After changing the Playground presets, run
`node scripts/mcp/generate-playground-training-presets.mjs` to refresh the
snapshot from the sizing module.

Use `estimate_playground_training` with `layers`, `model_width`,
`context_length`, `batch_size`, `max_steps`, and `backend` to size a custom
configuration. It returns the Playground's estimated parameter count and
attention heads. For `wasm`, it estimates training duration using the same
10 ms reference probe as the preset catalog. WebGPU duration is unset.
The response pins the public sizing source and is a calculation only.

`prepare_playground_config_link` accepts the same shape as the estimator plus
a numeric `learning_rate`. Supply a curated `dataset_id` or a public
`hf_dataset` with optional `hf_config`, `hf_split`, and `hf_column`. The link
restores those selections in the browser. Opening a link with a dataset uses
the Playground's ordinary dataset loader. The tool itself only constructs the
link and accepts no corpus text.

`prepare_kitchen_data` reads the published Kitchen lesson ingredients and two
tasting choices from the same tracked source as the browser. Pass
`ingredient_ids` for the cleaned UTF-8 batch with duplicate and rejection counts,
token count, and a 64-token preview. Pass `preference` for the lesson's one-row
JSONL illustration. Both exports return the browser's filename and content as
an embedded MCP resource. These are data preparation steps and leave model
weights unchanged.

`browse_gallery_leaderboard` lists benchmark definitions from the downloadable
gallery leaderboard. Pass a benchmark ID for ranked models with exact scores,
parameter counts, and training metadata. The response includes the export
timestamp and a source pinned to the cached public revision.

`browse_report_cards` lists and reads the published fine-tuning report cards,
including the recorded decisions and source links.

`browse_public_artifacts` lists the website's published release and evidence
artifacts. Pass a slug to see the full record, including metric evidence
classes, comparable and directional references, blockers, and the public URL.
Both views cite the pinned registry and the website source. After editing the
website artifact registry, run `node scripts/mcp/generate-public-artifacts.mjs`
to refresh the published MCP projection.

`summarize_training_log` accepts a caller-supplied JSONL string in the existing
`TrainLog` schema. It returns fixed status and provenance, event counts, and
bounded numeric series for loss, learning rate, validation loss, step rate, and
spike steps. It does not read a path, return log text, upload the payload, or
start or control training.

`compare_training_logs` overlays two to eight caller-supplied TrainLog JSONL
payloads. Choose `loss`, `learning_rate`, `validation_loss`, or `step_rate`.
Each row uses the same optimizer step across ordered runs, with `null` for an
unobserved step and the last numeric observation for a repeated step. Loss
comparisons include the run numbers that recorded a spike at that step.
Use `next_offset` for later steps. Inputs may total up to 256,000 UTF-8 bytes.

`summarize_inference_trace` takes the JSON text of one native
`InferenceTraceRecord` in `trace_json`. It returns the Mac Trace view's
100 ms budget, token counts, cache metadata, aggregated stage timings, and
up to twelve slowest token timings. The tool accepts up to 512,000 UTF-8
bytes and 4,096 combined stage and token rows. Unknown stage names appear
as `other`. Request IDs, model names, route text, and unrecognized fields
are omitted. The server reads only the supplied JSON and runs no model.

`summarize_sae_timeline` reads JSONL supplied by the caller from the
experimental `sae --timeline-out` command. It returns the browser viewer's
checkpoint numbers, reconstruction MSE, active features per sample, and
active-feature fractions across all layer groups. Pick an exact `layer_group`
to filter, and follow `next_offset` for longer timelines. The result includes a
latest-checkpoint summary for the returned scope and omits checkpoint paths and
SAE sidecar paths.

To use the Runs hub lifecycle view, add `--local-factory-status` to the local
client's arguments after the server path. This enables `read_factory` with
`runs` and `run` options, backed by `list_factory_runs` and `get_factory_run` for the fixed `runs/` directory of that checkout. They read only bounded
`run-status.json` metadata and return phase, revision, timestamp, stale status,
and a machine-readable failure code when present. Free-text failure summaries
are withheld. They never read run configs,
logs, evaluation data, prompts, outputs, checkpoints, or advisory pointers, and
they cannot mutate or resume a run. `list_factory_runs` accepts an optional
`filter` (`all`, `active`, `terminal`, `failed`, `imported`, or `stale`) and a
limit up to 25. It refuses to return partial results when the run directory
contains more than 500 entries.

Add `--local-factory-scorecards` to enable `get_factory_run_scorecard` for an
exact local run ID. It exposes numeric scores, pass flags, latency, peak memory,
throughput and the recorded decision when available. The score difference is
reported only when both receipts declare the same suite. The tool leaves
training inputs, commands, logs, notes and evidence paths private.

To use the Mac app's model compatibility check through the existing
connection, add `--native-model-check-cli` followed by the absolute path to the
trusted PostTrainLLM CLI. In an installed Mac bundle this is
`/Applications/posttrainllm.app/Contents/MacOS/posttrainllm-cli`.

`check_model_compatibility` takes an `owner/repository` ID or an HTTPS
Hugging Face model, revision, or file URL. It reports the separate operation
verdicts and execution stages from the native checker. By default it checks
the host Mac. Pass `chip`, `ram_gb`, `disk_gb`, or `macos` to check a manual
configuration. The connector uses public metadata and bounded header reads,
keeps tokens out of the child environment, and omits raw verification receipts.

Add `--native-gallery-sampling` with a trusted CLI that supports
`sample --json-stdin` to enable `sample_gallery_model`. Choose a bundled `.bin` ID
from `browse_gallery_catalog` with no remote URL and a declared size up to
24,000,000 bytes. The catalog-only `flagship-huge` has no bundled weights.
Pass the model ID, a prompt up to 512 UTF-8 bytes and optionally
`max_tokens` from 1 to 64. The server reads the model from the cached public
Git revision and gives the native sampler the prompt through a local socket.
The reply includes the continuation, emitted token count and pinned model
source. The sampler runs on this Mac with greedy decoding.

The same native CLI opt-in enables `compare_eval_results` when
`/dev/fd` is available. Supply E0 evaluation rows in `jsonl` and optionally
`second_jsonl`. Use `group_by` to choose `model`, `step`, or `task`.
Step grouping requires a single model with checkpoints. Pass `model` to
select one when the input contains several. Each task must use one metric
within the comparison. The tool rejects invalid rows and limits the combined
input to 512,000 UTF-8 bytes and 512 rows.

The reply contains the native Eval Compare report and the input and compared
row counts. Only the fields needed for the report reach the CLI through an
anonymous file descriptor. The tool accepts JSONL text and runs no model,
opens no caller-selected paths, and makes no changes to factory runs.

The native CLI opt-in also enables `evaluate_frozen_gate`. Supply the frozen
baseline and candidate as `baseline_jsonl` and `candidate_jsonl`, and the gate
spec as `gate_spec_json`. The existing [gate fixture](../evals/eval-gate-fixtures/eval-gate.json)
shows the suite and percentage-point threshold format. The tool uses normalized
scores from 0 to 1 and accepts up to 512 combined rows. Pass `passes` when the
gate requires repeated candidate trials.

The reply includes the native structured report, SHA-256 fingerprints of the
two supplied inputs and the effective spec, and an `outcome` of `pass`, `fail`,
or `incomplete`. A native pass can be incomplete if a declared task, baseline
slice, candidate slice or expected trial is absent. A regression remains a
failure even with additional evidence gaps. Use `outcome` for the overall
result and `native_report` for the Mac gate's per-slice verdicts and statistics.

The connector supplies the data files itself in a private temporary directory.
Any baseline path and suite commands in the supplied spec are discarded. The
gate does not launch a model, update a baseline, or write factory-run evidence.

Run `python3 scripts/mcp/smoke.py` and
`node --test scripts/mcp/stdio-client.test.mjs` to verify both protocol versions,
synthetic log summaries, and evidence from the public revision.

To inspect an already running Serve process, append `--local-serve-port 8080`
to the existing server arguments, replacing 8080 with the trusted local port.
The optional `get_local_serve_status` tool takes no arguments. It checks
`127.0.0.1` and reports readiness and OpenAI and Ollama generation attempts
since startup, including invalid requests. It never starts a model. A missing
or incompatible runtime returns an error. Omit the flag to disable the tool.
