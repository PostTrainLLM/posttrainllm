# `posttrainllm quickstart` — plan your first specialist on a Mac

Try three chat examples from the repository. You’ll see which base model
the CLI selects, how it would train an adapter, and a preview of the project
file. The dry run downloads no model weights and starts no training.

## Build the CLI

These steps were tested on Apple silicon with Xcode 26.6. Select the full
Xcode installation under Settings → Locations → Command Line Tools.
The Xcode build fetches package dependencies and compiles the Metal shaders.
If Xcode needs the Metal toolchain, run `xcodebuild -downloadComponent MetalToolchain` first.

```bash
git clone https://github.com/PostTrainLLM/posttrainllm.git
cd posttrainllm/native-mac
xcodebuild -scheme posttrainllm -destination 'platform=macOS,arch=arm64' \
  -configuration Debug -derivedDataPath .xcode-build build
cd ..
```

## Preview a recipe

Run this from the repository root. The sample gallery contains model
descriptions only.

```bash
native-mac/.xcode-build/Build/Products/Debug/posttrainllm quickstart \
  evals/quickstart-fixtures/sample-chat.jsonl \
  --gallery evals/quickstart-fixtures/gallery.json --dry-run
```

Look for **3 rows, shape=chat**, the base **qwen3-0.6b-it**, and a LoRA
recipe with rank 8 and 300 steps. The small dataset warning is expected.
Three rows test the setup. They can’t show whether training improves a model.

Try replacing `sample-chat.jsonl` with `sample-toolcalls.jsonl`. Which
settings change? Check the base model and the maximum sequence length.
The tool-call plan allows 2,048 tokens instead of 1,024.

## One command

To train on your own data, replace both paths below with your JSONL file
and a compatible local model directory. The CLI prints a sample of your
data in the terminal. Check the plan, then answer **y** to start or press
**Return** to cancel. Add `--dry-run` to preview without the prompt.

```bash
native-mac/.xcode-build/Build/Products/Debug/posttrainllm quickstart mydata.jsonl \
  --base /path/to/local/model
```

After training, compare the adapter and base on the same held-out examples.
Use the generated samples for a quick inspection.

## What it accepts

`quickstart` detects the data shape from the first lines:

| Your data looks like | Detected shape | What it does |
|---|---|---|
| `{"messages":[{role,content},…]}` | `chat` | LoRA fine-tune, chatml template |
| messages with `tool_calls` / a `"tools"` key | `toolCall` | LoRA fine-tune, longer `--max-seq` |
| `{"instruction","output"}` or `{"prompt","completion"}` | `instruction` | LoRA fine-tune |
| not JSON (a plain-text corpus) | `rawText` | from-scratch pretrain (use `posttrainllm train`) |

If it can't classify the data it tells you the expected formats and exits
non-zero rather than guessing silently.

## What it picks

- **Base** — the smallest gallery model whose tags match the data shape
  (e.g. a `tool`/`agent`-tagged base for tool-call data), preferring smaller
  models so it fits a laptop. Override with `--base <gallery-id | path | hf-id>`.
- **Recipe** — LoRA rank and step budget scale with dataset size
  (`<500` rows → r8/300 steps, `<5000` → r16/800, else r32/1500); `α = 2·rank`,
  `lr 2e-4`, sequence packing on, NEFTune on. The resolved recipe is printed
  before any training so you can eyeball it.

See the [recipe selection rules](https://github.com/PostTrainLLM/posttrainllm/blob/main/native-mac/Sources/TinyGPTModel/RecipeResolver.swift) for the full mapping.

## Output

- `adapter.lora` — the trained adapter (`--out` to change).
- `posttrainllm.project.json` — base + adapter pins so the result is reproducible
  and shippable (the B31 project-pin format; passes `posttrainllm validate`).

## Flags

| Flag | Meaning |
|---|---|
| `--dry-run` | preview the plan and project file without training |
| `--base <id\|path\|hf-id>` | override the auto-picked base |
| `--gallery <path>` | try this file first, then `gallery/manifest.json` and `browser/public/gallery/manifest.json` |
| `--out <path>` | adapter output (default `adapter.lora`) |
| `--samples <N>` | demo samples after training (default 3) |
| `--yes`, `-y` | skip the train confirmation |

## Verify (no GPU)

```bash
bash evals/quickstart-smoke.sh
```

Asserts the `--dry-run` plan contract against fixture data: chat data picks
the chat base, tool-call data picks the tool base with `max-seq=2048`, the
project preview carries an adapter pin, and a missing file exits non-zero.

## Limits (V1)

- **From-scratch (raw-text) training** isn't wired into `quickstart` yet —
  it prints the plan but routes you to `posttrainllm train`.
- **Auto-pull of a bare gallery id** isn't wired: if the auto-picked base is
  a gallery id with no local weights, pass `--base <local-path-or-hf-id>`
  to point to a local directory or a Hugging Face model ID.
- **Single SFT pass** — no SFT→DPO→quantize chains yet (the recipe resolver
  can grow stages later). See the [quickstart design](https://github.com/PostTrainLLM/posttrainllm/blob/main/docs/prds/B33-laptop-finetune-onboarding.md).
