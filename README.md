# posttrainllm

A **Mac-first LLM factory + runtime + research substrate** — and the
browser playground that started the project. MIT-licensed, runs
entirely locally, zero cloud.

The historical build phase is now organized as a guided, buildable learning
lab: all 76 experiments have final dispositions, 18 retained techniques have
recipe contracts, and nine ordered learning stages produce thirteen concrete
artifacts—from a byte-level model and LoRA adapter to an eval ruler, local
agent, MLX package, browser runtime receipt, and causal probe dossier.

The strongest measured claim: a **4B model distilled locally from ~99
frontier rollouts on one Mac matches DeepSeek-V4-pro at 100% on a
multi-turn agentic tool-calling gate** that Gemma-4-12b-qat scores
83% and the stock 4B 75% on. The full writeup, methodology, and head-to-head table is
[`docs/learn/tool-calling-frontier-parity.md`](docs/learn/tool-calling-frontier-parity.md).

**[Would you ship the 95.5% router?](https://posttrainllm.com/evaluate-local-llm#pace-v8)**
Pace v8 scored 95.5% on its source-matched holdout and 57.1% on 63 fresh
synthetic cases. Which router meets a 90% accuracy target if you have 100 ms?

Open [router-budget.py](browser/public/examples/router-budget.py), choose
**Download raw file**, then run these commands from the download folder.
The script uses Python 3 and the published scores. It runs offline without
a model, extra packages or a repository checkout.

```sh
python3 router-budget.py --accuracy 90 --ms 100
python3 router-budget.py --accuracy 90 --ms 250
```

At 100 ms, Pace misses the accuracy target and Qwen takes too long.
At 250 ms, Qwen passes both requirements. Try your own limits or
[inspect the sealed results](evals/everyday-benchmark/pace-intent-sealed-v1.md).

To verify the saved report against its receipts from a checkout, run

```sh
python3 scripts/research/render_everyday_benchmark_report.py --check
```

**[Live browser playground →](https://posttrainllm.com)**
· [All experiments](https://posttrainllm.com/experiments)
· [Recipe lab](https://posttrainllm.com/recipes)
· [Learning paths](https://posttrainllm.com/learn)
· [Buildable artifact contract](docs/learn/artifact-journey.md)
· [CLI lab reference](docs/cli-reference.md)
· [Mac CLI quickstart](#quickstart-mac)
· [Project closure and fresh-experiment gate](docs/NEXT.md)
· [Frontier-parity result](docs/learn/tool-calling-frontier-parity.md)

![posttrainllm playground](browser/public/og-image.png)

---

## What's actually in here

| Surface                          | What it does                                                                                                                                                             | Where to look                                                                                                                      |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| **Factory CLI** (`posttrainllm`) | Data prep · post-training · eval gates · traces · packaging · serve/agent/runtime utilities. MLX-Swift on Apple Silicon. Retained as the runnable lab; no active target. | [`native-mac/`](native-mac/), [`docs/NEXT.md`](docs/NEXT.md)                                                                       |
| **Factory docs**                 | Retained sequence, run schema, eval protocol, packaging, and report shape.                                                                                               | [`docs/factory/`](docs/factory/)                                                                                                   |
| **Mac app** (SwiftUI)            | GUI shell over the CLI. Parked except for a future minimal Factory Run Center.                                                                                           | [`native-mac/Sources/TinyGPTApp/`](native-mac/Sources/TinyGPTApp/), [`docs/parked/app-polish.md`](docs/parked/app-polish.md)       |
| **Eval moat**                    | E0 shared schema · BFCL · τ-bench · lm-eval (MLX-routed) · HumanEval (sandbox-exec) · eval-gate (CI).                                                                    | [`docs/leaderboard.md`](docs/leaderboard.md), [`docs/research/mac_slm_leaderboard_v0.md`](docs/research/mac_slm_leaderboard_v0.md) |
| **Agent runtime**                | OpenAI + Ollama-compatible local serve · multi-turn loop · FSM-constrained JSON · cloud-escalate · token-preserving `.atraj` trajectories.                               | [`docs/agent_runtime.md`](docs/agent_runtime.md)                                                                                   |
| **Interp**                       | SAE (per-layer + group) · SAELens export · MEMIT · ROME · tuned/logit lens · activation patching.                                                                        | [`docs/techniques/interpretability.md`](docs/techniques/interpretability.md)                                                       |
| **Trained specialists**          | From-scratch classifiers + distilled/fused LLMs. Pace intent router (49.5M, 3ms; 95.5% source-matched synthetic holdout, sealed V1 57.1% → production reject) · file-ops distilled (4B, 100% hard gate) · ReST fused (4B, fresh 12/12 routed depth win; 25/45 breadth reject). | [`specialists/`](specialists/), [`specialists/registry.json`](specialists/registry.json)                                           |
| **Browser site + playground**    | Public experiment archive, recipes, learning paths, evidence artifacts, and the original GPT-2/WebGPU playground.                                                        | [`browser/`](browser/), [experiments](https://posttrainllm.com/experiments), [learn](https://posttrainllm.com/learn)               |
| **ANE M8**                       | Layer-chunked Core ML chain running Qwen3-28-block on the Apple Neural Engine at ~17 tok/s. Parked until a shipped specialist needs runtime optimization.                | [`docs/parked/ane-coreml.md`](docs/parked/ane-coreml.md)                                                                           |

---

## Quickstart (Mac)

```bash
git clone https://github.com/PostTrainLLM/posttrainllm && cd posttrainllm/native-mac

# One-time: Metal toolchain (Xcode 27+).
xcodebuild -downloadComponent MetalToolchain

# Build with the currently selected full Xcode toolchain
DEVELOPER_DIR="$(xcode-select -p)" xcrun swift build -c release
BIN=.build/release/posttrainllm

# Try the CLI
$BIN --help
$BIN commands
$BIN help factory-run

# Train a tiny model from scratch on the bundled corpus (~2 min)
$BIN train --preset tiny --steps 200 \
  --corpus ../data/examples/tiny-corpus.txt --out /tmp/tiny.tinygpt

# Sample from it
$BIN sample /tmp/tiny.tinygpt --prompt "ROMEO:" --tokens 100

# Or LoRA-fine-tune a HuggingFace model on your data
$BIN sft <hf-model-dir-or-id> \
  --data your-corpus.jsonl --out my-adapter.tgla

# Export a distilled model or adapter for Python MLX / MLX-Swift
$BIN export-mlx /tmp/tiny.tinygpt --out /tmp/tiny-mlx
$BIN export-mlx my-adapter.tgla --out ./my-adapter-mlx

# Serve any posttrainllm or HF model on an OpenAI-compatible endpoint
$BIN serve <model> --port 8090
curl http://localhost:8090/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"posttrainllm","messages":[{"role":"user","content":"hi"}]}'
```

**Mac app** — same project, SwiftUI frontend:

```bash
DEVELOPER_DIR="$(xcode-select -p)" xcrun swift build --product TinyGPTApp
.build/debug/TinyGPTApp
```

---

## Quickstart (browser playground)

Open **[posttrainllm.com](https://posttrainllm.com)**.

- _Load pretrained model_ — Shakespeare checkpoint, generate immediately.
- _Train your own from scratch_ — ~15 min on the larger presets,
  WebGPU on Chrome/Edge 113+ and Safari 18+.

To build it locally:

```bash
bash wasm/build_wasm.sh          # needs Emscripten SDK
pnpm install
pnpm --dir browser run dev
```

---

## Headline measured numbers

All on a single Apple M-series laptop (primary: M5 Pro / 48 GB). No
multi-GPU, no cloud, no asterisk.

| What                                              | Number                                                                                                                   | Source                                                                                               |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------- |
| **Multi-turn agentic hard gate, 4B distilled**    | **100%** (vs DeepSeek-V4-pro 100%, Gemma-4-12b-qat 83%, stock 4B+plan 75%)                                               | [`docs/learn/tool-calling-frontier-parity.md`](docs/learn/tool-calling-frontier-parity.md) §8.1–8.2  |
| Distillation budget                               | ~99 frontier rollouts · LoRA SFT · 16 layers · lr 1e-5 · 4 epochs                                                        | same                                                                                                 |
| Decode throughput, flagship-huge-v5 (221M)        | **696 tok/s** sustained                                                                                                  | [`docs/research/mac_decode_baseline_m5pro.md`](docs/research/mac_decode_baseline_m5pro.md)           |
| Decode, mega-pilot (960M)                         | **293 tok/s**                                                                                                            | same                                                                                                 |
| First-token latency (TTFT)                        | **5.8 ms p99**                                                                                                           | same                                                                                                 |
| Training step (Huge, B=8)                         | **42 ms/step**                                                                                                           | same                                                                                                 |
| ANE chain (Qwen3 28-block, layer-chunked Core ML) | **17 tok/s**                                                                                                             | [`docs/PLAN.md`](docs/PLAN.md) §1                                                                    |
| Browser WebGPU end-to-end vs WASM                  | **10.67×** on Large in a paired Apple M5 Pro ABBA run; 4.72% max final-loss drift; other presets remain historical     | [`evals/verified-wins/webgpu-paired-result-v1.json`](evals/verified-wins/webgpu-paired-result-v1.json) |
| Largest browser-path model allocation             | **473M params** via Memory64 (Node; in-browser Memory64 remains ABI-limited)                                            | [`browser/src/pages/devlog.astro`](browser/src/pages/devlog.astro)                                   |
| WebGPU vs WASM correctness                        | Paired Large run passed the frozen <5% final-loss-drift gate with zero runtime errors                                  | [`evals/verified-wins/webgpu-paired-result-v1.json`](evals/verified-wins/webgpu-paired-result-v1.json) |
| First end-to-end Mac LoRA fine-tune               | **−32% held-out PPL**, 788 KB adapter                                                                                    | [`docs/archive/WHILE_YOU_SLEPT.md`](docs/archive/WHILE_YOU_SLEPT.md)                                 |
| **Pace intent router, 49.5M from-scratch**        | **95.5%** (14,324/14,995) on the source-matched synthetic holdout fell to **57.1%** (36/63) on sealed synthetic V1. Rejected for production. Historical baselines used different samples, so we omit head-to-head deltas. | [`specialists/pace-intent-router-v8/model_card.md`](specialists/pace-intent-router-v8/model_card.md) |

---

## Honest scope

**What this is:**

- A single-developer project that ships in public, MIT-licensed.
- Mac-first (Apple Silicon, MLX-Swift). The Linux/CUDA path is not
  built. Browser path stays first-class.
- A factory: target → data → post-training → eval → package → report.

**What this isn't (yet):**

- An enterprise platform. There's no auth, no SSO, no team workspace,
  no SLA. Solo project.
- A frontier-model trainer. Specialists distilled from frontier
  teachers; the floor is wherever the teacher set it.
- A general-purpose agent platform (Vercel Eve / Cursor / Replit
  Agent). Different shape — these run on your hardware on a model
  you trained, not on someone's cloud on someone's model.

**Known limits, named:**

- Specialist track learned a depth tax: out-of-domain breadth
  regressed 60% → 42% on the catastrophic-forgetting gate during the
  v11 → v12 transition. We measure it instead of papering over it.
  See [`docs/learn/tool-calling-frontier-parity.md`](docs/learn/tool-calling-frontier-parity.md) §8.4.
- The Apple on-device foundation model (4096-token ctx) can't ground
  actions — verdict: free routing floor, never a dependency.
  [`docs/learn/apple-on-device-foundation-models.md`](docs/learn/apple-on-device-foundation-models.md).
- Multi-GPU / distributed: a single-Mac data-parallel mlx.distributed
  PoC exists ([`scripts/archive/dist_dp_poc.py`](scripts/archive/dist_dp_poc.py));
  multi-Mac is unblocked but unproven.

---

## Repo layout

```
posttrainllm/
  native-mac/      MLX-Swift CLI + SwiftUI app — the main surface
  browser/         The original WebGPU playground (Astro + WGSL + WASM)
  webgpu/          Hand-written WGSL kernels (forward, backward, AdamW, FA2)
  wasm/            C++ kernels + reference C++ model → WebAssembly
  python_ref/      PyTorch reference: model, train, sample, LoRA, bench
  evals/           Smoke tests + eval fixtures (BFCL, MATH-500, etc.)
  scripts/         BFCL drivers, mlx.distributed PoC, leaderboard builders
  tests/           Correctness tests — finite-diff, overfit, parity
  configs/         Model / training / LoRA / PEFT settings as JSON
  grammars/        Pace system prompts + response JSON schemas
  data/            Dataset builder + example corpora
  specialists/     Trained-specialist registry + model cards
  benchmarks/      Published benchmark landing pages
  docs/            Plan + recipes + research + sessions + per-topic guides
  docs-site/       Blume publisher for docs/ (owns no content of its own)
```

Build, test, and lint entry points are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

The three web packages (`browser/`, `webgpu/`, `wasm/`) are one application:
`browser/` is the Astro shell and picks a backend at runtime, `webgpu/` is the
GPU path and `wasm/` the CPU path. They are wired together by relative imports
and `browser/tsconfig.json`, so they move together.

---

## Docs (curated)

Start here:

- [`PROJECT_STATUS.md`](PROJECT_STATUS.md) — completion truth and public-release boundary.
- [`docs/NEXT.md`](docs/NEXT.md) — closure receipt and fresh-experiment admission rule.
- [`docs/attempt-ledger.md`](docs/attempt-ledger.md) — all 76 final experiment dispositions.
- [`docs/recipes/registry.json`](docs/recipes/registry.json) — all 18 retained recipe contracts.
- [`docs/learn/path-registry.json`](docs/learn/path-registry.json) — nine ready learning paths, labs, and mastery gates.
- [`docs/learn/artifact-journey.json`](docs/learn/artifact-journey.json) — nine stages and thirteen artifacts, each with build, modify, tune, prove, and package actions.
- [`docs/factory/`](docs/factory/) — run schema, eval protocol, packaging,
  and report templates.
- [`docs/parked/`](docs/parked/) — paused lanes retained for an explicitly
  reactivated target.
- [`docs/learn/tool-calling-frontier-parity.md`](docs/learn/tool-calling-frontier-parity.md)
  — the strongest measured result, head-to-head methodology.
- [`docs/agent_runtime.md`](docs/agent_runtime.md) — the agent
  runtime including the B22 token-preserving trajectory format.
- [`docs/recipes/from-traces.md`](docs/recipes/from-traces.md) —
  closed loop: `.atraj` rollouts → SFT JSONL → trained specialist.
- [`docs/research/mac_slm_leaderboard_v0.md`](docs/research/mac_slm_leaderboard_v0.md)
  — the Mac SLM leaderboard.
- [`native-mac/ARCHITECTURE.md`](native-mac/ARCHITECTURE.md) —
  top-down tour of the Mac codebase.
- [`docs/PLAN.md`](docs/PLAN.md) — long historical ledger; not a task queue.

Deeper:

- [`docs/performance/performance.md`](docs/performance/performance.md), [`docs/archive/lessons.md`](docs/archive/lessons.md),
  [`docs/training/index.md`](docs/training/index.md),
  [`docs/techniques/distillation.md`](docs/techniques/distillation.md),
  [`docs/techniques/interpretability.md`](docs/techniques/interpretability.md),
  [`docs/performance/determinism.md`](docs/performance/determinism.md),
  [`docs/CITATIONS.md`](docs/CITATIONS.md).

Sessions + research:

- [`docs/sessions/`](docs/sessions/) — chronological retrospectives.
- [`docs/research/`](docs/research/) — written-up investigations.
- [`docs/learn/`](docs/learn/) — primers + the project's learning map.

## External projects to study

- [oumi-ai/oumi](https://github.com/oumi-ai/oumi) — open-source ML training and evaluation platform
- [google-research/tuning_playbook](https://github.com/google-research/tuning_playbook) — a guide for hyperparameter tuning
- [radixark/miles](https://github.com/radixark/miles) — a personal learning roadmap tool
- [mvakde.github.io/blog/44-on-arc-1](https://mvakde.github.io/blog/44-on-arc-1/) — essay on ARC-AGI approaches

---

## License

MIT — see [`LICENSE`](LICENSE).

Author: **Sarthak Agrawal** ([@sarthakagrawal927](https://github.com/sarthakagrawal927)).

If posttrainllm is useful to your work or you want to chat about
Mac-first ML training: open an issue, or reach out on
[LinkedIn](https://www.linkedin.com/in/sarthakagrawal927/) /
[Twitter](https://twitter.com/sarthakcodes).
