---
description: Learn how to distill an LLM with checked teacher examples and LoRA. Compare Qwen3-4B on file tasks and unfamiliar tools, then verify the score change.
---

# LLM distillation: how to train and test a student model

LLM distillation teaches a student model to imitate a teacher’s predictions
or answers. To distill an LLM for a specific job, collect teacher examples,
check each result, fine-tune the student, then compare it with the original
model on both the target job and unfamiliar tasks.

## Worked example: should a file specialist replace the planner?

1. **Collect and check.** DeepSeek-V4-pro attempted 100 file-operation tasks.
   A checker accepted 99 sequences of tool calls and results.
2. **Train.** The training script formatted the accepted sequences using
   Qwen3-4B’s chat template. Four epochs of LoRA fine-tuning taught the
   student to imitate the responses without the teacher’s token probabilities.
3. **Test both skills.** Compare file operations with 52 separate trading,
   vehicle and travel tasks. The last column shows the change from the
   original model in percentage points.

| Qwen3-4B | File tasks | Other tasks |
|---|---:|---:|
| Original | 58% | Baseline |
| File specialist | 100% | −17.3 points |
| Multi-backend variant | 100% | −28.8 points |

Only the relative regressions are established for the other tasks. The best
achievable score is unknown. The [June 2026 comparison](https://github.com/PostTrainLLM/posttrainllm/blob/922aa848de7a6ab4dc8769a08048c0e6fe32402e/docs/learn/tool-calling-frontier-parity.md#L354-L364)
reports 52 cases for all three models. Raw predictions for the multi-backend
variant are missing.

**Use the [specialist](https://posttrainllm.com/report-cards/qwen3-4b-file-ops-distilled)
only for file operations.** Its perfect score covered just 12 hard file
tasks. [Check the drop with Python, no GPU required](#retained-example-a-file-ops-gain-with-a-breadth-cost).

**Reject the [multi-backend variant](https://posttrainllm.com/artifacts/qwen3-4b-multibackend-distilled).**
Training on reference calls from more domains left it further behind.
In one
[recorded example](https://github.com/PostTrainLLM/posttrainllm/blob/922aa848de7a6ab4dc8769a08048c0e6fe32402e/docs/learn/tool-calling-frontier-parity.md#L354-L371),
a distance calculation needed two ZIP codes. The training example supplied
both values before the model saw either lookup result.

For your own run, keep the lookup, its returned value and the next call in
order. Reserve examples from both groups before training. If the student must
replace the original model everywhere, require it to preserve performance on
unfamiliar tasks too. A file-only test would have accepted both variants.

## Choose the method from the teacher access you have

| Method | What you need | What the student learns from |
|---|---|---|
| Soft or logits distillation | Teacher logits on the same token positions and vocabulary | A probability distribution over next tokens |
| Response imitation | Teacher-generated answers or checked tool trajectories | The tokens in accepted responses, usually through supervised fine-tuning (SFT) |
| Gold-label SFT | Verified target answers or executable reference trajectories | Correct examples without needing a teacher model |

Use logits distillation when a compatible teacher can run locally and its
distribution is useful for the task. A text-only teacher API does not provide
the full vocabulary distribution this implementation needs. Response imitation
fits that access pattern: collect outputs, check them, then train in the
student's own tokenizer and chat format. It does not require a shared teacher
tokenizer because teacher token probabilities are not being compared.

If you already have reliable gold answers, compare against gold-label SFT
before paying to generate teacher responses. In every case, first check
whether the unchanged student with a suitable prompt already meets the task.

### Reasoning distillation is not automatically a logits loss

The [DeepSeek-R1 paper, section 2.4](https://arxiv.org/html/2501.12948v1#S2.SS4),
describes fine-tuning smaller models on curated responses using SFT. That is
response imitation. Adding step-by-step text to a corpus does not by itself
turn training into soft distillation, or demonstrate that a tiny student has
acquired general reasoning ability. Test the required behavior on held-out
tasks, including cases where an imitated answer would be wrong.

## What the local logits command computes

For each next-token position, let `p_t = softmax(teacher_logits / T)` and
`p_s = softmax(student_logits / T)`. The executable loss in
[`Distill.swift`](https://github.com/PostTrainLLM/posttrainllm/blob/main/native-mac/Sources/TinyGPT/Distill.swift)
is:

```text
L = alpha * T^2 * KL(p_t || p_s)
  + (1 - alpha) * NLL(student_logits, next_token)

KL(p_t || p_s) = sum_vocab p_t * (log(p_t) - log(p_s))
```

The direction is **teacher to student**. The teacher's probabilities weight
the discrepancy; the student is the trainable model. The hard-target NLL is
ordinary next-token cross-entropy on the corpus. If the corpus is generated
text, those targets are generated tokens, not independently verified truth.

[Hinton, Vinyals, and Dean (2015), section 2](https://arxiv.org/html/1503.02531v1#S2),
explains softened targets: increasing temperature spreads probability across
alternatives, and the `T^2` factor compensates for temperature's gradient
scaling. This motivates the loss; it does not predict a universal perplexity
gain for an LLM or validate this repository's implementation.

The current command defaults are `--mode soft`, `--temperature 4`,
`--alpha 0.7`, `--lr 3e-4`, and `--steps 1000`. They are implementation
defaults, not proven best settings. Alpha may range from 0 to 1; both terms
are not mandatory. Temperature must be positive. Changing either is a recipe
change whose task and regression effects need measurement.

## Local command and prerequisites

The trainable student must be a from-scratch `TinyGPTModel` checkpoint loaded
from `.tinygpt`; an HF-architecture student is rejected by this command. The
teacher loader accepts a supported `.tinygpt` checkpoint or HF model
directory. This is separate from the MLX LoRA response-imitation pipeline
used by the file-ops specialist.

Before running soft distillation:

1. Use an existing valid student checkpoint and compatible local teacher.
   Record their identities and the student's prior training; do not hide an
   initialization run outside the student budget.
2. Confirm the **same tokenizer vocabulary and token IDs** for both models.
   Equal vocabulary size is insufficient: token ID 42 must mean the same
   thing for each. Preserve tokenizer files and hashes. The runner checks
   vocabulary size only; it does not verify tokenizer identity or remap IDs.
3. Supply a UTF-8 text corpus. `--corpus` is not a JSONL chat-data importer:
   JSONL passed here is tokenized as literal text. Keep evaluation examples
   outside this corpus and any teacher-data generation.
4. Fit both models, logits, student gradients, and optimizer state within the
   memory budget. The teacher adds a forward pass per step. The overhead is
   model- and batch-dependent; there is no fixed 2× memory guarantee.

Illustrative command shape with placeholder paths, **not a completed run**:

```sh
posttrainllm distill ./student-init.tinygpt \
  --teacher ./teacher-model \
  --corpus ./train.txt \
  --tokenizer ./shared-tokenizer \
  --mode soft --temperature 4 --alpha 0.7 \
  --steps 1000 --batch 1 \
  --out ./student-distilled.tinygpt
```

For hard next-token training on already prepared teacher text, the command
also supports the following shape. `--mode hard` defaults alpha to zero and
does not load a teacher unless a positive alpha is explicitly supplied:

```sh
posttrainllm distill ./student-init.tinygpt \
  --corpus ./checked-teacher-text.txt \
  --tokenizer ./student-tokenizer \
  --mode hard --alpha 0 --steps 1000 --batch 1 \
  --out ./student-imitation.tinygpt
```

This hard mode uses NLL over the entire text. It does not add assistant-only
masking, generate responses, or verify their correctness. For chat/tool
trajectories, inspect the [specialist distillation recipe](https://posttrainllm.com/recipes/distillation)
and its retained data-format and evaluation evidence instead. Saving a
checkpoint is not a quality or runtime qualification.

## Curate response-imitation data before training

A teacher response is a proposal. Keep the original record and its review
outcome so rejected generations do not disappear from the experiment history.
For a synthetic formatting task, one candidate record could look like this:

```json
{"id":"teacher-1","prompt":"Return the label for a request to list files.","response":"file-listing","source":"synthetic-fixture-v1","teacher_revision":"fixture-no-model-called","license_reviewed":true,"private_data_reviewed":true,"verified":true,"split":"train"}
```

The revision is explicitly a fixture identity, not a real teacher model. For
actual generations, record the teacher/model revision, generation configuration,
source identity and reviewer or executable check that justified acceptance.
`verified: true` records that decision; setting a boolean does not perform a
review. Keep evaluator evidence separately. Do not let a teacher or reviewer see
the sealed test set while making training examples.

Download [curate-teacher-records.py](https://posttrainllm.com/examples/curate-teacher-records.py),
save candidate records as `teacher-records.jsonl`, then run with Python 3:

```sh
python3 curate-teacher-records.py teacher-records.jsonl > review-decisions.jsonl
```

This dependency-free offline example emits one acceptance decision per ID. It
does not call a teacher, load a student, write training examples or train a model.
It fails on malformed JSON, empty input and duplicate/missing IDs. It rejects
records with absent prompt/response/provenance, missing affirmative license,
privacy or verification review, rows outside the training split, and exact
prompt/response duplicates of an already accepted example.

| Candidate | Review output | What to do next |
|---|---|---|
| Complete, reviewed record above | `accepted: true` | Inspect the associated check evidence before export |
| Same answer with `verified: false` | `needs_verified` | Run the task-specific judge or review; do not turn the flag on to pass |
| A second ID with the same accepted prompt and response | `duplicate_accepted_example` | Keep the rejection and deduplicate before sampling |
| A row marked `split: "test"` | `outside_training_split` | Keep the holdout outside teacher-data generation and training |

The example was exercised on valid and adversarial synthetic fixtures, including
false/string review flags, missing provenance, duplicate content, duplicate IDs
and holdout rows. It checks explicit review bookkeeping and exact duplicates;
it cannot detect private data, establish licensing, judge answer quality or find
paraphrases. Group-related sources and task templates before splitting, using
the [trajectory dataset preflight](https://posttrainllm.com/agent-trajectory-dataset)
when episodes are the unit.

Only after acceptance should you convert the response into the student's
training format. For the pinned [MLX LM chat format](https://github.com/ml-explore/mlx-lm/blob/56230fa02b8ff8330daf26dc95c28480423ed5fe/mlx_lm/LORA.md#local-datasets),
map prompt and response to user and assistant messages and apply the student's
chat template; provenance stays in a sidecar manifest. Prompt masking is a
separate training choice in that source version, not something this filter
adds. Measure the unchanged student and the adapted student on the untouched
target and regression gates. An accepted corpus is input evidence, not a model
quality result.

## A comparison you can interpret

Start with the [factory evaluation protocol](../factory/eval-protocol.md).
Write the question before choosing the budget: are you testing whether
teacher information helps the **same student**, or whether a smaller student
can replace a larger teacher within a resource limit?

- **Freeze data and scoring.** Record train/validation/test identities,
  overlap checks, task scorer, prompts, decoding settings, and regression
  slices before tuning. Teacher generation must not see the sealed test set.
  Benchmark grades here require a qualified frontier ceiling; an unqualified
  set may still expose relative regressions but cannot establish parity.
- **Control initialization.** For a logits-versus-NLL ablation, branch both
  candidates from the exact same student checkpoint. Hold training corpus,
  tokenizer, batch, context, optimizer, and sampling policy fixed where
  possible; record seeds and differences. Keep the unchanged student and
  teacher as evaluation anchors.
- **Name the budget.** Equal student steps can control token exposure when
  batches and context match. They are not matched compute: soft distillation
  also runs a teacher forward pass. For a fixed-time or fixed-compute
  comparison, measure that budget and record the different steps/tokens
  completed. Do not describe one protocol as the other.
- **Separate costs.** Record teacher pretraining or acquisition separately
  from teacher response/logit generation, student adaptation, and evaluation.
  State which costs are shared, sunk, unavailable, or included. Measure
  student serving on the same hardware, runtime, precision, prompt lengths,
  and output limits; parameter count alone does not establish latency or RAM.
- **Decide from behavior.** Inspect target scores, error cases, safety and
  breadth. Lower perplexity on the same held-out corpus/tokenizer may support
  a language-modeling result; it does not substitute for tool-use or reasoning
  accuracy. Route a narrow winner only when the router and regression policy
  support that decision; otherwise retry or reject.

Keep this small result worksheet with the artifact. Use **not measured** for
missing evidence rather than an expected number:

| Record | Required comparison |
|---|---|
| Model and recipe identity | Baseline/student/teacher revisions; tokenizer; seed; changed variables |
| Quality and regressions | Same frozen task and slices; denominators; scores; failures; decision |
| Training cost | Student steps/tokens/time/peak RAM; teacher work and data cost separately |
| Serving cost | Paired latency, peak RAM, tok/s, hardware/runtime/precision; or not measured |
| Scope | What the evidence supports, missing checks, and stop/routing conditions |

## Retained example: a file-ops gain with a breadth cost

These June 2026 scores come from the [training notes](https://github.com/PostTrainLLM/posttrainllm/blob/922aa848de7a6ab4dc8769a08048c0e6fe32402e/docs/learn/tool-calling-frontier-parity.md#L222-L248)
and [breadth comparison](https://github.com/PostTrainLLM/posttrainllm/blob/922aa848de7a6ab4dc8769a08048c0e6fe32402e/docs/learn/tool-calling-frontier-parity.md#L327-L371).
The [artifact ledger](https://github.com/PostTrainLLM/posttrainllm/blob/922aa848de7a6ab4dc8769a08048c0e6fe32402e/docs/factory/public-artifacts.md#L289-L309)
rounds the rejected variant’s 30.8% to 31% and has no package evaluation
report for it. The table above uses the more precise figure from the notes,
so the change from 59.6% is −28.8 percentage points.

You can check the file specialist’s regression without a model or GPU.
From the [repository](https://github.com/PostTrainLLM/posttrainllm) root,
read the [retained scores](https://github.com/PostTrainLLM/posttrainllm/blob/922aa848de7a6ab4dc8769a08048c0e6fe32402e/specialists/qwen3-4b-file-ops-distilled/eval_report.json)
with Python 3.

```bash
python3 - <<'PY'
import json
from pathlib import Path

root = Path("specialists/qwen3-4b-file-ops-distilled")
report = json.loads((root / "eval_report.json").read_text())
row = next(r for r in report["scores"] if r["suite"] == "out_of_domain_breadth")
delta = row["distilled_4b"] - row["stock_4b"]
print(f"{row['n']} tasks, {delta * 100:+.1f} percentage points")
PY
```

Expected output is `52 tasks, -17.3 percentage points`. This checks the
arithmetic on published scores. It does not rerun the tasks. The original model and
file specialist used the same prompt for those 52 cases.

Read the [dated method and failure analysis](../learn/tool-calling-frontier-parity.md)
for trajectory filtering, chat-template formatting, and stop-signal handling.
This response-imitation result does **not** measure soft KL against NLL,
student-versus-scratch perplexity, smaller-student compression, or matched
compute. Paired serving RAM, latency, and tok/s are **not recorded in that
evaluation report**. No numerical gain for this guide's logits command is
established by that artifact.

Next: [inspect the specialist recipe](https://posttrainllm.com/recipes/distillation), then
[read the report card and its caveats](https://posttrainllm.com/report-cards/qwen3-4b-file-ops-distilled).
Use the checklist above to identify what an existing result does and does
not demonstrate before starting a new experiment.

For a separate test of generalization, [compare two intent routers on fresh
phrasing](https://posttrainllm.com/evaluate-local-llm#pace-v8). That specialist
was trained from scratch.
