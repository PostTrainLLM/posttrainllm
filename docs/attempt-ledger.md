# Attempt Ledger

This ledger records meaningful posttrainllm attempts with a final disposition:
worked, worked with caveats, failed, regressed, inconclusive, superseded, or
rejected. It is the human-readable companion to run folders and factory
reports. Historical `not-tried` entries are not treated as unfinished project
work: each has been closed with an evidence-backed disposition.

The point is not to look successful. The point is to preserve the experimental
state so the next recipe is better than the last one.

Structured index: [`docs/attempts.json`](attempts.json). Check sync with:

```bash
bash evals/attempt-ledger-smoke.sh
```

## Read It By Shape, Not By Scrolling

This page is written one attempt at a time but read one *question* at a time,
and the question is almost always "has anything shaped like this been tried?"
Do not scroll — query:

```bash
python3 scripts/docs-checks/query_attempts.py --method dpo --objective output-format
python3 scripts/docs-checks/query_attempts.py --base flan-t5-small --failures-only
python3 scripts/docs-checks/query_attempts.py --lineage sql-hygiene-dpo-higher-pressure
python3 scripts/docs-checks/query_attempts.py --streaks
python3 scripts/docs-checks/query_attempts.py --coverage
```

Every model attempt carries `kind`, `methods`, `bases`, `objective`,
`data_rows`, and `varied_from`. `--lineage` walks the `varied_from` chain so a
series of retries reads as one story instead of scattered entries. `--streaks`
reports objectives whose chain **ends** in consecutive failures -- the signal to
change axis rather than apply more pressure. A chain that failed three times and
then found something that worked does not warn; only trailing failures count.

Coverage is honest rather than complete: shape is filled in only where it is
derivable from an attempt's own recorded evidence. `--coverage` reports the
gaps. Do not backfill shape by guessing — see
[Historical Coverage Limits](#historical-coverage-limits).

The lookup is wired into recipe validation, so a recipe with a `shape` block
surfaces its precedents automatically. The workflow around it lives in
[`techniques/method-vs-recipe.md`](techniques/method-vs-recipe.md).

## Evidence Standard

`docs/attempts.json` is the machine-readable source for this ledger. Every
attempt has evidence sources and a failure-reason confidence label.

| Confidence | Meaning |
|---|---|
| `exact` | Direct run report, decision file, artifact metadata, or current source doc contains the stated result and reason. |
| `inferred` | Reason is reconstructed from prose or artifact notes, but no canonical run folder proves the full claim. |
| `missing-evidence` | Attempt is known, but available docs do not preserve enough evidence to state a real reason. |
| `not-applicable` | No failure reason is expected for this status. |

Do not upgrade an old attempt from `inferred` to `exact` without linking the
run report, decision file, artifact metadata, or source doc that proves it.

## Status Vocabulary

| Status | Meaning |
|---|---|
| `worked` | Passed the intended gate for that attempt |
| `worked-with-caveat` | Improved the target but exposed a blocker/regression |
| `failed` | Did not pass the intended gate |
| `regressed` | Improved one slice but damaged a required gate |
| `inconclusive` | Evidence too weak or eval not credible enough |
| `superseded` | A later measured lineage answered or replaced the original question |
| `rejected` | The proposed run or ruler was invalid, prerequisite-free, or no longer justified |
| `blocked` | An external prerequisite prevents a conclusive run; the unblock condition must be explicit |

## SQL Specialist Attempts

SQL is the current factory POC and the best-documented attempt family.

### Toy SQL SFT

- Recipe: Qwen3-0.6B + rank-4 DoRA/LoRA on 12 rows.
- Evidence: execution `0.167 -> 0.833` on 6-row fixture.
- Status: `worked-with-caveat`.
- Failure reason: Train/eval overlap made the apparent improvement non-shippable.
- Lesson: The SFT loop mechanics work, but eval splits must be frozen before claiming quality.
- Next action: Use only as a loop sanity check; rely on heldout SQL evals for real claims.

### Expanded synthetic SQL SFT

- Recipe: 108 train rows, 50 heldout rows, five SQLite domains.
- Evidence: execution `0.160 -> 0.860`, exact `0.140 -> 0.840`.
- Status: `worked`.
- Lesson: Current synthetic SQL adapter; joins remain weaker than single-table rows.
- Next action: Keep as the synthetic incumbent until a candidate beats it on the same heldout gate.

### Public b-mc2 v1

- Recipe: 512 public-style SFT rows, rank 8, 300 steps.
- Evidence: exact `0.344` vs T5-small `0.484`.
- Status: `failed`.
- Failure reason: The public-style dataset was too small to beat the T5-small baseline.
- Lesson: Public benchmark adaptation needs more coverage before tuning knobs matter.
- Next action: Scale public-style rows and re-evaluate against the same exact gate.

### Public b-mc2 v2

- Recipe: 2048 rows, rank 16, 1200 steps.
- Evidence: exact `0.031`.
- Status: `failed`.
- Failure reason: Increasing rows, rank, and steps together made the recipe worse and confounded the cause.
- Lesson: Do not change data volume, rank, and training length in one uncontrolled jump.
- Next action: Use smaller controlled deltas with fixed eval and comparable training settings.

### Public b-mc2 v3

- Recipe: 2048 rows, rank 8, lower LR, 600 steps.
- Evidence: exact `0.422`.
- Status: `failed`.
- Failure reason: Lower LR and fewer steps recovered quality but still missed the public baseline.
- Lesson: The public recipe was directionally better, but not enough for a win.
- Next action: Try targeted data weighting instead of only global hyperparameter changes.

### Public b-mc2 v4

- Recipe: Join/group weighted public rows, rank 8, 700 steps.
- Evidence: exact `0.531` vs T5-small `0.484`.
- Status: `worked-with-caveat`.
- Failure reason: The public win did not preserve synthetic SQL execution behavior.
- Lesson: A narrow public exact-match win can still damage the incumbent specialist behavior.
- Next action: Route or compose specialists instead of forcing one adapter to satisfy both gates.

### Public v4 synthetic regression check

- Recipe: v4 scored on synthetic execution fixture.
- Evidence: synthetic execution `0.240` vs incumbent `0.860`.
- Status: `regressed`.
- Failure reason: Public-style training overfit schema-linking patterns that did not transfer to synthetic SQLite domains.
- Lesson: Every public benchmark gain needs a breadth/regression gate before packaging.
- Next action: Keep public and synthetic adapters separate unless a candidate passes both gates.

### Blended public+synthetic SFT

- Recipe: Public rows + synthetic rows mixed into one adapter.
- Evidence: public `0.297`, synthetic execution `0.560`.
- Status: `failed`.
- Failure reason: Naive mixture training caused interference and output-format collapse.
- Lesson: Mixing domains is not automatically regularization; it can reduce both capabilities.
- Next action: Use routing, data-mix search, or explicit slice gates before another blended adapter.

### Static multi-LoRA composition

- Recipe: Public + synthetic adapters composed with fixed weights.
- Evidence: best public-pass setting still synthetic-failed.
- Status: `failed`.
- Failure reason: Fixed adapter weights produced a smooth tradeoff but no setting passed both gates.
- Lesson: Static composition cannot solve domain conflict when the right behavior depends on input type.
- Next action: Prefer input-aware routing over global composition weights.

### Routed public + synthetic adapters

- Recipe: Route public schemas to public adapter; synthetic DB rows to synthetic adapter.
- Evidence: public exact `0.531`, synthetic execution `0.860`.
- Status: `worked-with-caveat`.
- Failure reason: The routed artifact lacks public execution benchmarking and perf/package gates.
- Lesson: Routing preserves both measured slices, but artifact status still depends on public execution and performance evidence.
- Next action: Add public execution gate, latency/RAM/tok-s measurement, and a package decision.

### Hygiene SimPO/DPO

- Recipe: Ref-free SimPO on 108 SQL-only preference pairs.
- Evidence: execution `0.860 -> 0.080`, clean-SQL `0.000 -> 0.000`.
- Status: `failed`.
- Failure reason: Ref-free SimPO update collapsed the policy and produced degenerate fenced/prose outputs.
- Lesson: Preference tuning needs reference anchoring, smaller updates, and composed-eval checks.
- Next action: ~~Retry with reference-anchored DPO or much lower LR/step count on the same frozen pairs.~~ Done 2026-07-11 (see next entry).

### Hygiene DPO reference-anchored retry (2026-07-11)

- Recipe: Reference-anchored DPO (`posttrainllm dpo --loss-type dpo --beta 0.1`,
  LoRA r4 q/v, 50 steps, lr 5e-6) on the same 108 frozen pairs, composed at
  inference with the SFT DoRA adapter; evaluated on the frozen 50-row dev set.
- Evidence: composed execution `0.860 -> 0.900` (+0.040, exact `0.840 -> 0.860`),
  clean-SQL `0.000 -> 0.000`; DPO-adapter-alone execution `0.120` (healthy, not
  the SimPO retry's 0.000 fence-spam); DPO step-1 loss `0.6931 ≈ log 2` (correct
  reference-anchored sanity check). Run: `runs/2026-07-11-sql-hygiene-dpo-refanchored-qwen06/`.
- Status: `regressed`? No — `retry-training` (execution bar passes, hygiene bar fails).
- Failure reason: DPO pressure too low to change output FORMAT — 41/50 raw
  outputs changed but all keep the `Answer:`/`Explanation:` prose wrapper, so
  clean-SQL stays 0.000 (< 0.80 bar).
- Lesson: Reference-anchored DPO is the correct fix for the SimPO collapse
  (validated: no collapse, execution preserved/improved, adapter-alone healthy).
  Output-format hygiene needs stronger preference pressure (more steps / higher
  beta/lr, still ref-anchored) or an SFT-level format fix. Binary provenance
  matters: reproduced the 0.860 baseline exactly with a fresh swift-build DEBUG
  binary before scoring.
- Next action: ~~Higher-pressure reference-anchored DPO...~~ Done 2026-07-11 (next entry).

### Hygiene DPO higher-pressure retry (2026-07-11)

- Recipe: Reference-anchored DPO at higher pressure (`--beta 0.3`, 200 steps,
  lr 1e-5) on the same 108 frozen pairs; composed eval + DPO-alone.
- Evidence: DPO loss `0.6931 -> 0.0073` (strong preference separation). Composed
  execution `0.860 -> 0.920` (+0.060, exact 0.880); clean-SQL still `0.000`.
  Composed output keeps `Answer:`; DPO-alone (exec 0.300) outputs `The answer
  is:`. Run: `runs/2026-07-11-sql-hygiene-dpo-refanchored-b03-s200-qwen06/`.
- Status: `failed` (for hygiene); decision `retry-data`.
- Failure reason: Output format is SFT/base-controlled and not reachable by a
  composed rank-4 q/v preference adapter — DPO perfectly separates the pairs
  without changing greedy generation's opening tokens.
- Lesson: **Composed DPO cannot fix output-format hygiene here — proven across
  two pressure regimes (gentle 50-step and aggressive 200-step both leave clean
  at 0.000 while execution only rises 0.860 → 0.900 → 0.920).** Preference
  tuning is the wrong tool for format. Positive side effect: execution improved
  every time.
- Diagnosis correction (2026-07-11): the SFT training data is **already clean** —
  108/108 `evals/sql-poc-expanded/train.jsonl` targets start with a bare SELECT,
  no wrapper. So the `Answer:`/`The answer is:` lead-in is the **base model's
  (Qwen3-0.6B) prose prior**, which the rank-4 DoRA SFT (108 examples) and the
  rank-4 DPO both fail to suppress. A data rebuild would be a no-op.
- Next action: fix the format at generation strength, not data content —
  candidates: (a) stronger SFT (higher rank / more epochs / more bare-SELECT
  examples) to overpower the base prior; (b) inference-time steering (few-shot
  bare-SELECT exemplars, a stop sequence, or a constrained-generation SELECT
  prefix). The scorer already extracts the inner SELECT (exec 0.92), so a
  cheap deterministic output post-process is also a legitimate hygiene fix.

### SQL candidate selection

- Recipe: Choose best SQL among candidates before open generation.
- Evidence: tooling and smoke exist, but no frozen candidate-selection dataset, baseline, or model run was approved before project closure.
- Status: `rejected`.
- Failure reason: The proposed run never acquired a frozen target/eval contract, and running it retrospectively would start a new experiment rather than complete an existing measured claim.
- Lesson: Candidate selection remains a plausible future method, but an unfrozen recipe is not unfinished evidence for this project.
- Next action: Closed for this project. Reopen only as a fresh owner-led experiment after the learning phase with new data and a frozen gate.
- Confidence: `exact`.

### Offline rollout / OAPL-style SQL update

- Recipe: Batch rollouts, score offline, one adapter update.
- Evidence: plan renderer exists, but the required candidate-selection reward surface was never validated and no model run was authorized.
- Status: `rejected`.
- Failure reason: The experiment's explicit prerequisite did not exist, so an OAPL-style update would not have had a trustworthy reward and could not answer its intended question.
- Lesson: Offline policy updates are downstream of reward validation; skipping the prerequisite is not a useful experiment.
- Next action: Closed for this project. A future fresh experiment must validate its reward surface first.
- Confidence: `exact`.

### Controlled SQL LoRA rank sweep

- Recipe: Same data, ranks `{1,2,4,8}`, fixed seed/steps/LR.
- Evidence: no controlled sweep was run because no next target/eval was frozen after the confounded historical comparisons.
- Status: `rejected`.
- Failure reason: Without one active frozen recipe, a rank sweep would measure a new arbitrary setup rather than resolve the historical confound.
- Lesson: Hyperparameter sweeps are valid only inside one frozen experiment contract; they are not project-completion chores.
- Next action: Closed for this project. Any future rank study begins as a new experiment with fixed data, seed, steps, learning rate, and eval.
- Confidence: `exact`.

## Non-SQL Model / Artifact Attempts

### Character Chess 44.53M masked 10k pilot (2026-08-05)

- Recipe: owned 44,527,616-parameter byte model, 10,000 CC0 Lichess-eval general-position rows, completion-only move loss, batch 16, learning rate 3e-4, 2,000 MPS steps.
- Evidence: validation exact `6.16% random -> 10.54%` (+4.38 points), test `6.23% -> 10.33%` (+4.10); raw and guarded policies each won 0/6 games against random legal play. `evals/chess/character-chess-44m-pilot-10k-v1.json`.
- Status: `failed`.
- Failure reason: Completion-only SFT learned a small held-out move preference but missed the frozen +10-point promotion gate and produced no full-game win advantage over random legal play; eight guard interventions converted no wins.
- Lesson: Legal constrained decoding and lower move-prediction loss are not game intelligence; require full-game transfer before scaling a tiny specialist.
- Next action: Do not run the 100k, 1M, or 2M stages under this recipe. Preserve the failed artifact and select a different bounded specialist target.
- Confidence: `exact`.

### Autocorrect FLAN-T5-small tiny-overfit gate (2026-07-25)

- Recipe: `adapter-recipe-v1`, FLAN-T5-small + LoRA r8 on q/v across all three attention sites, 8 rows / 3,321 bytes, batch 4.
- Evidence: exact match `1.0` at step 50 of 200; loss `1.585 -> 0.030`; 0.28 min; 1,135 MiB peak RSS. `evals/autocorrect/tiny-overfit-result-v1.json`.
- Status: `worked-with-caveat`.
- Failure reason: The fixture has one unique target, so exact match 1.0 is reachable by memorizing a single sentence; it measures capacity and wiring, not correction.
- Lesson: A memorization gate needs more than one distinct target, or "memorized the data" and "emitted a constant" are the same behaviour. A separate probe on unseen input was needed to tell them apart.
- Next action: Keep as a precondition check only; never quote as a quality result.
- Confidence: `exact`.

### Autocorrect FLAN-T5-small ordinary-loss pilot (2026-07-25)

- Recipe: same recipe, 12 train-split rows (4 development rows monitored, not trained on), scored on the unchanged frozen `eval-v1.jsonl`.
- Evidence: error reduction `+0.0625 -> -0.8125` (delta `-0.875`); unnecessary edit rate `0.839` against a `0.005` bar; protected spans `0.867 -> 0.800`; exact match `0.389 -> 0.444`. `evals/autocorrect/pilot-result-v1.json`.
- Status: `regressed`.
- Failure reason: The model became a paraphraser rather than a repairer -- `remeber` -> `remind you`, `teh team` -> `your team`, `tomorroww` -> `tomorrow morning` -- while leaving `repourt` unfixed. Negative error reduction means output moved further from the clean reference than the noisy input was. Structural slices (casing, name, number, url) stayed clean at 1.0.
- Lesson: Minimum-edit repair is a narrow band between copying everything and rewriting everything, and plain sequence loss on 12 rows crossed it entirely in 50 steps. Separately, the run stopped at step 50 of 300 on a stop rule the *base model already violates* (clean preservation bar 0.995 vs base 0.667) -- a ship bar reused as a training guard, which makes the pilot untrainable past its first eval by construction.
- Next action: No further training under `adapter-recipe-v1`. A v2 must separate training stop rules from ship bars, add data, and add a meaning-change guard. The edit-aware objective (5.6-5.7) is explicitly **rejected** by this evidence: it up-weights edit positions, which pushes toward the wall this model already hit.
- Confidence: `exact` for the measured numbers; the run is truncated evidence (50 of 300 steps) and is not a fair test of the full recipe.


### Qwen3-4B file-ops distilled specialist

- Evidence: file-ops hard gate `0.58 -> 1.00`; breadth `0.596 -> 0.423`.
- Status: `worked-with-caveat`.
- Failure reason: The specialist improved the narrow file-ops gate but regressed out-of-domain breadth.
- Lesson: The artifact is useful only with routed-only positioning; it should not be sold as a general planner.
- Next action: Keep routed-only warnings prominent and add loader/pull smoke before wiring consumers.
- Confidence: `exact`.

### Qwen3-4B ReST fused breadth recovery variant

- Evidence: fresh frozen run: depth `9/12 stock -> 12/12 ReST` (+25 points), breadth `30/45 stock -> 25/45 ReST` (-11.1 points), 10 fewer schema/side-effect events, and 2.42x faster depth wall time.
- Status: `worked-with-caveat`.
- Failure reason: The unchanged public weights reproduce a strong routed file-operations win but regress held-out breadth by five net paired cases, so they fail the general-successor gate.
- Lesson: ReST produced a real depth-and-safety specialist, not breadth recovery; routing is the win and general replacement is the failed hypothesis.
- Next action: Retain the package only behind the file-operations route; any broader successor needs breadth-preserving data or optimization on the same frozen ruler.
- Confidence: `exact`; see `evals/verified-wins/rest-requalification-result-v1.json`.

### Qwen3-4B multibackend distilled variant

- Evidence: depth `100%`, breadth `31%`.
- Status: `regressed`.
- Failure reason: Negative transfer damaged breadth even though depth remained high.
- Lesson: Multi-backend distillation can over-specialize and needs breadth gates by default.
- Next action: Keep as failed comparison evidence; do not promote without a new breadth-preserving recipe.
- Confidence: `exact`.

### Frozen gate held-out readback

- Evidence: ReST `4/4 fileops, 4/4 vehicle`; multibackend `4/4 fileops, 4/4 vehicle`; frontier `8/8`; both emit the same 19 requested calls. Both runner counters report zero schema failures and zero listed unexpected side effects; actuator coverage is incomplete.
- Status: inconclusive
- Failure reason: The eight-task slice does not distinguish the historically retained and rejected candidates, so it cannot validate the comparative selection boundary or overturn the broader rejection.
- Lesson: A frontier ceiling is necessary but does not make a simple smoke discriminating; a zero fixed-list side-effect counter also does not prove complete safety.
- Next action: Preserve the ReST file-operations route and multibackend general-use rejection. Before future acceptance, freeze primary/regression slices representing historical failure classes and review every decoded mutator arguments, multiplicity and order at the execution boundary.
- Confidence: `exact`; see `evals/verified-wins/measurement-gate-audit-result-v1.json`.

### VibeThinker 3B agentic distilled variant

- Evidence: weights preserved; current eval promotion missing.
- Status: `inconclusive`.
- Failure reason: The weights exist, but the docs do not preserve a current factory eval proving a win.
- Lesson: Preserved weights are not a ship decision.
- Next action: Run the factory eval gate and publish a before/after report before using it as a specialist package.
- Confidence: `exact`.

### Apple on-device Foundation Models action-grounding probe

- Evidence: BFCL agentic `25%` full catalog / approximately `0%` compact; Pace planner action-grounding `13%`.
- Status: `failed`.
- Failure reason: Apple's on-device model could not ground actions well enough and its 4096-token context could not hold a real tool catalog.
- Lesson: Apple Foundation Models are useful as a free routing floor and intel source, not as the core capability dependency.
- Next action: Keep Core ML for our own weights as an optional future battery optimization, not a model-dependency bet.
- Confidence: `exact`.

## Pace Planner / Clarify Attempts

**The v1-v11 series, split as far as the evidence allows.**

Eleven versions were claimed; **six have a recorded per-version score** (v5, v6, v6.1, v8, v9, v11), v7 was never trained, v10 was never scored, and v1-v4 left no result behind. The entries below split the series only as far as the evidence supports.

Two cross-cutting findings the collapsed entry hid:

- **One axis was varied for five straight versions.** v5, v6, v8, v9, v10, and v11 all held rank 32 / alpha 64 / 3000 steps / lr 1e-4 / batch 4 constant and changed only the training corpus. Rank, learning rate, step count, and base model were never ablated across the whole series. The single step-count comparison that exists is inside v6.1, in a file that was later deleted.
- **The corpus compounded unmeasured.** 248 -> 307 -> 404 -> 709 rows, each version appending to the last, so any defect in the v5 base propagated through every successor. One such defect is recorded: the teacher used for v10 multiplication reflexively produced `AX.press` regardless of input.

### Pace planner v1-v4 early versions

- Evidence: datasets, builder scripts, and planned recipes survive; no per-version score was recorded.
- Status: `inconclusive`.
- Failure reason: No per-version result was kept. The v11 ship gate names this directly: v1 through v10 cycled because there was no fixed bar, no fixed eval, and no immutable record of pass criteria.
- Lesson: An unmeasured version is indistinguishable from a version that never ran. Four consecutive attempts left no score behind.
- Next action: Do not attempt to reconstruct scores for v1-v4; treat the series as starting at v5, the first version with a recorded number.
- Confidence: `missing-evidence`.
### Pace planner v5 hand-crafted gold + teacher paraphrase

- Data: 248 rows.
- Evidence: 17/19 (89%) on fm-fixtures v1 and 6/15 (40.0%) on fm-fixtures-v2.
- Status: `worked-with-caveat`.
- Failure reason: The 17/19 was measuring format compliance, not capability: a rule-based FakePace endpoint scored 19/19 on the same fixture set.
- Lesson: A high score on a fixture a deterministic endpoint can also ace is a measurement of the harness, not the model.
- Next action: Treat fm-fixtures v1 as retired; only fm-fixtures-v2 numbers are comparable.
- Confidence: `exact`.
### Pace planner v6 label-based output

- Varied from `pace-planner-v5`: output representation changed from element IDs to labels with a deterministic label-to-ID lookup; hyperparameters held constant.
- Evidence: 14/19 (74%) on fm-fixtures v1 and 3/15 (20.0%) on fm-fixtures-v2, 20pp below v5.
- Status: `regressed`.
- Failure reason: The label-based SFT destroyed capability, not just output format.
- Lesson: Changing the output representation is a capability change, not a formatting change.
- Next action: Revert to the v5 corpus for further augmentation work.
- Confidence: `exact`.
### Pace planner v6.1 four-adapter repair sweep

- Varied from `pace-planner-v6`: six adapters over corpus shape and step count: 276 rows/2000 steps, JSON-shaped/1000, fixture-gold/500, then 760 system-prompt-aligned rows at 100 and 300 steps.
- Data: 760 rows.
- Evidence: 10/19, 8/19, 2/19, 0/19, then 14/19 at 100 steps and 17/19 at 300 steps, reaching 19/19 after a serving-side minLength fix; 4/15 (26.7%) on fm-fixtures-v2.
- Status: `worked-with-caveat`.
- Failure reason: The apparent collapse was two harness bugs, not training: SFT rows omitted the Pace system prompt that serve and eval both included, and a brace-counting JSON extractor was faulty.
- Lesson: A four-way score collapse traced to prompt mismatch between training and serving. Pin the prompt, schema, and grammar triple across train, serve, and eval before believing any comparison.
- Next action: Recover the full sweep with `git show d1efcb8^:docs/prds/factory-pace-planner-v6_1.md` before repeating any step-count ablation; it is the only one in the series.
- Confidence: `exact`.
### Pace planner v7 tools-in-prompt

- Evidence: tools-in-prompt serve, verb-enum grammar, and data/eval harnesses shipped; the SFT was never run.
- Status: `superseded`.
- Failure reason: The version was never trained, and later v8-v11 planner work replaced its proposed prompt/schema direction and supplied the relevant capability evidence.
- Lesson: v7 is a numbering gap, not a training version. The eleven-version count includes a version that was never trained.
- Next action: Closed as a numbering gap. Do not cite v7 as evidence or revive it outside a new owner-led experiment.
- Confidence: `exact`.
### Pace planner v8 augmented corpus

- Varied from `pace-planner-v5`: returned to the v5 corpus after the v6 label experiment regressed and added 59 rows of semantic disambiguation, multi-element reasoning, and abstract reference (248 to 307); hyperparameters unchanged.
- Data: 307 rows.
- Evidence: reported 11/15 (73.3%) on fm-fixtures-v2, later re-measured at 5/15 (33.3%) from the same weights and same fixtures.
- Status: `inconclusive`.
- Failure reason: The headline score did not reproduce. Re-running the same eval against the same baked weights yielded 33.3%, and the gap was root-caused as prompt and schema config drift rather than any model change.
- Lesson: The 73% phantom. A score is only a score if the prompt, schema, and grammar it was measured under are recorded with it.
- Next action: Treat 33.3% as the working v8 baseline and never compare across versions without pinning the harness config.
- Confidence: `exact`.
### Pace planner v9 compose

- Varied from `pace-planner-v8`: backfilled a fourth schema field bodyText and added about 50 compose and draft rows.
- Evidence: 70% on new compose fixtures with non-compose held at the v8 level; as-shipped re-measurement 9/15 (60.0%); unhappy-path n=130 gave 0/40 ambiguous, 13/60 out-of-scope, 1/30 destructive.
- Status: `worked-with-caveat`.
- Failure reason: It shipped as the specialist but never became Pace's runtime planner, and the unhappy-path drill put it at a capacity wall: 0% ambiguous and 3% destructive.
- Lesson: Winning the happy-path fixture says nothing about ambiguous, out-of-scope, or destructive inputs, which is where the product actually needed the planner.
- Next action: Keep as the last shipped specialist; Pace runs qwen3-30b-a3b instead.
- Confidence: `exact`.
### Pace planner v10 parameterized actions

- Varied from `pace-planner-v9`: output representation changed again, from labels to a parameterized intent and payload schema, with a 404-row corpus built by 10x teacher multiplication.
- Data: 404 rows.
- Evidence: full recipe, action registry, schema, and eval plan are committed; no score was ever recorded and it is not established that training completed.
- Status: `inconclusive`.
- Failure reason: No v10 score exists anywhere in the repository. The last status recorded is that training was pending, while the v10 corpus went on to become the base of v11.
- Lesson: v10 repeated v6's move of changing the output representation, and because it was never measured the v6 regression could not be checked for recurrence. Its unmeasured corpus was then inherited by v11.
- Next action: Do not reuse a v10-derived corpus without first measuring the representation change in isolation.
- Confidence: `missing-evidence`.
### Pace planner v11 ship-gate run

- Varied from `pace-planner-v10`: 404 v10 rows plus 93 seeds plus amplification to 709 rows, a 7-intent grammar, and plain LoRA because the DoRA inference path was broken end to end.
- Data: 709 rows.
- Evidence: failed all six gate dimensions: BFCL pace-12 27.1% against a 40% bar, out-of-scope 0/30 against 80%, ambiguous 0/20 against 50%, destructive 5/10 against 90%, with train loss 0.001.
- Status: `failed`.
- Failure reason: A 0.6B planner did not reach the fixed bar on any dimension despite the lowest training loss in the series, and the first v11 attempt was voided outright by the DoRA infrastructure failure.
- Lesson: Train loss 0.001 alongside 0% on out-of-scope and ambiguous inputs is the capacity ceiling stated plainly. The one-shot fixed gate was what finally ended the cycle.
- Next action: Do not train v12. The specialist planner track is closed and Pace ships qwen3-30b-a3b.
- Confidence: `exact`.
### Pace clarify-v1 Qwen3-4B LoRA

- Evidence: 38 contrastive rows moved ambig only `0% -> 5%` while OOS regressed `80% -> 33%` in the retrospective; drilldown records the same attempt as `2%/40%/50%` on ambig/oos/destructive.
- Status: `regressed`.
- Failure reason: Small-corpus LoRA on a competent base caused catastrophic interference across planner dimensions.
- Lesson: Fine-tuning a strong base on a thin behavior slice requires coverage for every dimension that must not regress.
- Next action: Do not fine-tune the planner on narrow clarify rows unless the corpus also covers OOS, destructive, happy path, and breadth gates.
- Confidence: `inferred`.

### Pace two-stage ambiguity detector shim v2

- Evidence: ambig moved `0% -> 20%`, while OOS dropped `78% -> 55%` and destructive stayed `67%`; not shipped on top of Gemma.
- Status: `worked-with-caveat`.
- Failure reason: The shim improved ambiguity detection for the 4B floor but over-triggered and became unnecessary once Gemma reached the same ambig score with better OOS/destructive behavior.
- Lesson: Rule wrappers can expose the missing behavior, but they still need the same regression gates as model updates.
- Next action: Keep as an option only if shipping the 4B footprint floor; do not stack it on the stronger Gemma path.
- Confidence: `exact`.

### Pace reasoning-model unhappy-path drill

- Evidence: Qwen3-4B-Thinking scored `0%/10%/0%` and DeepSeek-R1-Distill-Qwen-7B scored `0%/3%/0%` on ambig/oos/destructive under a 300-token cap.
- Status: `inconclusive`.
- Failure reason: The evaluation budget was consumed by think traces, so the apparent zero scores were not a fair model-quality verdict.
- Lesson: Reasoning models need adequate max tokens and a stop-on-think strategy before interpreting planner scores.
- Next action: Re-run with max_tokens >= 1024 and stop on `</think>` only if Gemma or the locked planner fails in production.
- Confidence: `exact`.

### Pace Gemma-3-12B unhappy-path drill winner

- Evidence: Gemma-3-12B scored `22%` ambig, `82%` OOS, `77%` destructive and won all three unhappy-path dimensions in the n=130 drill.
- Status: `worked-with-caveat`.
- Failure reason: Gemma won the drill but ambiguity remained poor in absolute terms and the decision was later superseded by the general planner lock.
- Lesson: A stronger zero-shot base beat the local fine-tunes, but model-selection evidence can be superseded by later broader gates.
- Next action: Keep as historical unhappy-path evidence; prefer current `PROJECT_STATUS.md`/`docs/NEXT.md` for active planner decisions.
- Confidence: `exact`.

### Pace Qwen3.5 challenger round

- Evidence: Qwen3.5-9B scored `18%/97%/63%`; Qwen3.5-4B scored `15%/55%/70%` on ambig/oos/destructive; champion stood.
- Status: `worked-with-caveat`.
- Failure reason: Qwen3.5 improved some dimensions, especially OOS for 9B, but did not beat the stored champion across the full swap decision.
- Lesson: Single-dimension wins do not justify a planner swap when another required dimension regresses.
- Next action: Use `scripts/pipelines/eval_planner.sh` for future challengers and keep swap/no-swap verdicts tied to all required dimensions.
- Confidence: `exact`.

## Browser Product / Demo Attempts

### Browser Memory64 large-preset runs

- Evidence: larger browser presets hit Memory64 OOB; matching Node direct-export reproducer passed XL; `INITIAL_MEMORY=268435456` fixed up to XL while Behemoth still exercises growth.
- Status: `worked-with-caveat`.
- Failure reason: The original retries treated the OOB as a model-size problem before the matching reproducer showed a browser pthread plus SharedArrayBuffer memory-growth race.
- Lesson: A reproducer must match the production host and call path before it can explain a browser-only WASM failure.
- Next action: Keep the higher initial memory for supported presets and only claim Behemoth after a SAB-view-aware growth path lands.
- Confidence: `exact`.

### Browser speedup headline curve

- Evidence: the historical curve remains unqualified except at Large, where a 2026-09-02 Apple M5 Pro ABBA receipt measured `10.67x` median WebGPU-over-WASM speedup with `4.72%` maximum paired final-loss drift and zero runtime errors.
- Status: `worked-with-caveat`.
- Failure reason: The original headline made a shape-dependent result look universal, and the retained tree cannot establish that the historical curve used a real hardware adapter rather than a software fallback.
- Lesson: Qualify performance one frozen shape and machine at a time; a retained adapter identity plus alternated paired timings can convert one point without laundering the surrounding curve.
- Next action: Keep Large as the measured M5 Pro point; independently reproduce Small, Medium, and XL before promoting the historical curve.
- Confidence: `exact`.

### Browser WebGPU training loop

- Evidence: Apple M5 Pro / Metal 3 ABBA run measured `10.67x` median Large-preset speedup over WASM with `4.72%` maximum paired final-loss drift and zero runtime errors.
- Status: `worked`.
- Failure reason: None.
- Lesson: Hardware-qualified browser WebGPU can deliver a double-digit training-step win while preserving the frozen numerical-loss gate.
- Next action: Retain Large as the verified Apple M5 Pro result; Small, Medium, XL, other browsers, and other hardware require independent receipts.
- Confidence: `not-applicable`.

### Browser default corpus fix

- Evidence: the old default corpus was `863 bytes`; a Huge model memorized it with train loss `0.14`; default changed to TinyShakespeare at about `1.1 MB`.
- Status: `worked-with-caveat`.
- Failure reason: The demo was trying to prove learning with a corpus so small that memorization looked like training success.
- Lesson: Default data is part of the product claim; a training demo's default corpus must produce non-memorized samples.
- Next action: Keep corpus defaults in the same parity review as model and optimizer defaults.
- Confidence: `exact`.

### Browser learning-rate default drift

- Evidence: browser default LR was `3e-3` while Python reference used `3e-4`; training plateaued around loss `2.45` until the browser default was changed.
- Status: `worked-with-caveat`.
- Failure reason: Reference/kernel parity tests covered math drift but not hyperparameter default drift.
- Lesson: Reference defaults are part of correctness, not just documentation.
- Next action: Add or keep a config-default parity check whenever browser and reference paths share a training story.
- Confidence: `exact`.

### Browser WebGPU export serialization

- Evidence: a trained WebGPU run was lost because `webgpu/gpu_model.ts` had no checkpoint serialization; `exportState` was then implemented and worker plumbing updated.
- Status: `worked-with-caveat`.
- Failure reason: The training path could produce useful weights that the WebGPU backend could not export, and auto-cleanup destroyed a real trained artifact.
- Lesson: Long-running browser training is not product-complete until the smallest export path is smoke-tested before the long run.
- Next action: Smoke export on a short WebGPU run before any long browser training claim.
- Confidence: `exact`.

### Browser generation streaming and KV cache

- Evidence: tokens/sec counter was added, but browser generation still lacked KV cache and true token streaming; task `#72` was logged.
- Status: `rejected`.
- Failure reason: The browser track completed without implementing this feature, and no measured claim depends on pretending the typewriter animation is true streaming.
- Lesson: A typewriter animation over an already-complete response is not true streaming.
- Next action: Closed for this project with the limitation explicit. A future browser product may reopen true streaming as a new feature.
- Confidence: `exact`.

## Runtime / Browser / Architecture Attempts

### WASM backward-scratch reuse

- Evidence: standard `304 -> 305 ms/step`, capable `632 -> ~640 ms/step`.
- Status: `worked-with-caveat`.
- Failure reason: Caching backward scratch buffers removed hot-path allocations but produced no measurable speedup because compute, not malloc, was the bottleneck.
- Lesson: Hot-path hygiene is not the same as a performance win; measure the real step time before claiming speedup.
- Next action: Keep the allocation cleanup, but do not prioritize allocator work until profiling shows allocation cost again.
- Confidence: `exact`.

### WASM SIMD training speedup

- Evidence: standard `304 -> 191 ms/step`, capable `632 -> 391 ms/step`, net `1.6x` speedup.
- Status: `worked`.
- Lesson: Emscripten/LLVM autovectorization was the right browser-training speed lever before hand-written kernels.
- Next action: Keep SIMD enabled by default and use the WASM smoke gate to protect training correctness.
- Confidence: `not-applicable`.

### Browser WebGPU training loop

- Evidence: 24 kernel parity checks, GPU overfit gate loss `5.55 -> 0.002` in 150 steps, and headless-browser e2e passed.
- Status: `worked-with-caveat`.
- Failure reason: Correctness is proven, but speed is not measured because headless Chromium exposes SwiftShader software WebGPU rather than a real GPU.
- Lesson: GPU API correctness can be CI-proven, but performance claims require a hardware adapter measurement.
- Next action: Collect the documented real-device WebGPU vs WASM-SIMD benchmark before quoting a browser GPU speedup.
- Confidence: `exact`.

### WASM register/cache-blocked matmul

- Evidence: microbench `3-4x`, but end-to-end WASM training only `1.03-1.06x` after forward blocking.
- Status: `worked-with-caveat`.
- Failure reason: The isolated microbench overstated impact because the real WASM training workload was threaded, already SIMD-vectorized, and dominated by backward matmuls.
- Lesson: Optimize and report on the real workload, not only on isolated single-kernel microbenches.
- Next action: Keep the bit-exact forward kernel for inference, but judge future perf work with end-to-end training and generation benches.
- Confidence: `exact`.

### WASM backward_dA blocking

- Evidence: fwd+bwd-blocked reached small `90.3`, medium `317.6`, large `1057.4`, xl `1643.6`, or about `1.10-1.13x` over naive.
- Status: `worked-with-caveat`.
- Failure reason: The backward_dA optimization improved end-to-end training, but the remaining backward_dB path still limits the total speedup.
- Lesson: Training speed follows the backward-pass bottleneck; forward-only wins are capped until dA and dB are addressed.
- Next action: Only continue matmul blocking if backward_dB or generation benches show enough remaining headroom.
- Confidence: `exact`.

### Speculative-decoding heads Medusa/EAGLE smoke

- Evidence: baseline `232 tok/s`; Medusa 50-step `202 tok/s` at `21.7%`; Medusa 300-step `375 tok/s` at `20.8%`; EAGLE-2 50-step `200 tok/s` at `26.5%`, all bit-identical where verified.
- Status: `worked-with-caveat`.
- Failure reason: The heads trained and verified losslessly, but acceptance stayed far below the paper recipes because this run lacked long training, logit distillation, tree attention, and a full EAGLE transformer draft block.
- Lesson: Speculative heads are a valid local speed path, but the production recipe is data/training heavy rather than a quick sidecar smoke.
- Next action: Revive only with self-generated data, logit-KL distillation, tree verification, and a real acceptance-rate gate.
- Confidence: `exact`.

### MoE dense-compute smoke

- Evidence: Dense MLP `842 K` params loss `6.09 -> 1.76` at `55.6 step/s`; MoE 4 experts top-2 `2.42 M` params loss `5.95 -> 1.68` at `29.3 step/s`.
- Status: `worked-with-caveat`.
- Failure reason: The MoE architecture, save/load, sample, eval, and inspect paths work, but the current compute path runs every expert and therefore does not deliver sparse-dispatch savings.
- Lesson: MoE is a capacity feature until sparse gather/scatter or grouped matmul lands; it should not be marketed as a compute-saving win yet.
- Next action: Return to MoE only with MLX scatter_add/grouped matmul support or a scoped custom Metal sparse-dispatch kernel.
- Confidence: `exact`.

### CPU speedup bundle

- Evidence: all four items ON reached median `6.8 step/s` vs `5.0 step/s` baseline, `+36%`, with final loss `4.188-4.192` unchanged.
- Status: `worked-with-caveat`.
- Failure reason: The bundle produced a real host-side speedup, but QoS and compiled cosine LR were individually in the noise, prefetch stayed single-digit, and open CPU items remained.
- Lesson: The big win was fused accumulation inside the compiled trace; individual CPU tweaks need isolation before being credited.
- Next action: Use the bundle as shipped, but keep Rust-FFI BPE, preallocated CPU buffers, and SVD-on-CPU AMX as separate future attempts.
- Confidence: `exact`.

### Cold-start bundle

- Evidence: mmap saved `10-20 ms` and `25 MB` peak RSS on `demo.tinygpt`; lazy embedding deferred `262.1 KB`; package tests passed `43/43`.
- Status: `worked-with-caveat`.
- Failure reason: The cold-start path improved the measured demo case, but the 250 MB target file was missing, async spinner overhead added about `30 ms`, and persistent Metal pipeline caching was infeasible through public MLX-Swift APIs.
- Lesson: mmap and direct byte construction are good scaling levers, but large-model cold-start claims need large-model measurements.
- Next action: Re-measure on a real 50-250 MB checkpoint and keep persistent Metal cache work parked unless MLX-Swift exposes pipeline descriptors.
- Confidence: `exact`.

### Gradient checkpointing Mac training

- Evidence: behemoth B=4 ctx=1024 peak memory dropped `27679 MB -> 17816 MB` while step/s moved `0.4 -> 0.3`; tiny memory worsened `161 MB -> 189 MB`.
- Status: `worked-with-caveat`.
- Failure reason: Checkpointing recovered large-model memory but hurt small-model memory and speed, and the OOMGuard estimator still reports uncheckpointed activation projections.
- Lesson: Activation recompute is a scale-dependent lever; it should stay opt-in for models where memory, not step time, is the blocker.
- Next action: Update memory estimation for `--grad-checkpoint` and consider selective layer checkpointing before broad default use.
- Confidence: `exact`.

### KV cache optimization bundle

- Evidence: prompt-cache hot run `1.005 s -> 0.106 s`; pre-alloc decode stayed `706 -> 711 tok/s` with physical cache flat at `6.3 MB`.
- Status: `worked-with-caveat`.
- Failure reason: Persistent prompt cache delivered the TTFT win, but pre-alloc was kept opt-in, pre-alloc does not compose with KIVI or StreamingLLM, and some cache keying edge cases remain.
- Lesson: Reuse of prefilled KV is the user-visible win; cache storage policy changes need composition gates before becoming defaults.
- Next action: Keep prompt-cache as the main shipped path and revisit pre-alloc defaults only after KIVI/StreamingLLM interactions are designed.
- Confidence: `exact`.

### YOCO cache-halving smoke

- Evidence: huge cache at 206 tokens dropped `5.1 MB -> 2.5 MB`, while throughput moved `767 -> 676 tok/s`.
- Status: `worked-with-caveat`.
- Failure reason: YOCO halved decode KV cache memory, but throughput dropped at ctx=256 and HF checkpoint round-trip or production-quality YOCO weights were not proven.
- Lesson: YOCO is a long-context memory lever, not an immediate short-context speedup.
- Next action: Treat YOCO as a long-context experiment until anchor tuning, HF round-trip, and long-context quality gates exist.
- Confidence: `exact`.

### StreamingLLM + KIVI cache compression

- Evidence: StreamingLLM reduced 500-token cache `12.6 MB -> 6.4 MB`; int8 KIVI matched greedy baseline `100%` and int4 averaged `96%` prefix match.
- Status: `worked-with-caveat`.
- Failure reason: The cache compression worked in smoke tests, but int4 precision still used int8 storage bytes, K scales recompute every step, and no held-out perplexity gate measured quality.
- Lesson: KV compression can preserve greedy decode locally, but storage format and quality gates matter before making long-context claims.
- Next action: Add packed int4 storage or grouped KIVI scales only after a cached-forward perplexity or trajectory-match eval exists.
- Confidence: `exact`.

### Data-side sample packing and BPE-dropout

- Evidence: sample packing flattened CoV `0.582 -> 0.061`; BPE-dropout 100-step smoke stayed stable with final loss `7.382` baseline vs `7.597` dropout.
- Status: `worked-with-caveat`.
- Failure reason: Sample packing's histogram property was proven, but BPE-dropout was only a stability smoke and did not prove downstream generalization on this corpus.
- Lesson: Data-pipeline regularizers need behavioral evals, not just stable loss curves, before being treated as quality improvements.
- Next action: Use sample-packing where length bias matters, and evaluate BPE-dropout on rare-word or morphology-sensitive gates before promotion.
- Confidence: `exact`.

### MLXFast SDPA and tied-embedding audit

- Evidence: audit found SDPA call sites and tied-embedding build/save/load paths clean; build succeeded and sample smoke reached `603 tok/s` on demo and `261 tok/s` on mega5.
- Status: `worked`.
- Lesson: The suspected SDPA mask/contiguity and tied-embedding duplication issues were not present.
- Next action: Keep this as positive verification; only reopen if new SDPA call sites or untied embedding save paths are added.
- Confidence: `not-applicable`.

### Open Kernel broad split-K router

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check afe0a26a817f473c: 0.8443x aggregate, reported 95% interval 0.8316-0.8570x; correctness passed with no flags.
- Failure reason: Applying the small-tile split-K path at larger token counts caused measured per-shape regressions and an aggregate below baseline.
- Failure-reason confidence: `exact`.
- Lesson: A fused kernel needs a measured dispatch range; correctness alone does not qualify a performance change.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel large-token router tile

- Status: `inconclusive`.
- Evidence: 2026-10-23 H200 check 9cd67921edfc40b7: 1.0088x aggregate, reported 95% interval 0.9936-1.0239x; correctness passed with no flags.
- Failure reason: The reported aggregate interval includes 1x despite improvements at individual large-token shapes.
- Failure-reason confidence: `exact`.
- Lesson: Keep per-shape improvements separate from demonstrated aggregate gains.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel narrow split-K router

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 85ab373d8dcc44f7: 1.0534x aggregate, reported 95% interval 1.0376-1.0692x; correctness passed with no flags. Earlier BK64 scored run 5b1f1c6523524705 measured 1.0309x; tile variants have overlapping aggregate intervals.
- Failure reason: The demonstrated gain is limited to the organizer H200 workload; a larger tile advantage over the earlier scored variant is not statistically established by the aggregate intervals.
- Failure-reason confidence: `exact`.
- Lesson: Preserve tiny-token and large-token baseline paths, and judge tile choices using both target-shape timing and aggregate uncertainty.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel fused attention preparation

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run f141c8d265234a99: 1.1357x aggregate, reported 95% interval 1.1187-1.1528x; correctness passed with no flags.
- Failure reason: This measures attention preparation plus the existing attention implementation on one organizer workload, not application throughput or Mac performance.
- Failure-reason confidence: `exact`.
- Lesson: Fusion must preserve BF16 rounding, the exact RoPE table, cache slot writes and non-unit scale fallbacks.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel global-expert MoE block sizing

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 84fb1b656d3c44e2: 1.0645x aggregate, reported 95% interval 1.0485-1.0804x; correctness passed with no flags.
- Failure reason: The gain is specific to the supplied expert-parallel routing distribution and organizer H200 workload.
- Failure-reason confidence: `exact`.
- Lesson: Use the global expert count for routing density; do not confuse that heuristic with local expert IDs used by alignment.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel combined decoder layer

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 0a072555103b4e2d: 1.0254x aggregate, reported 95% interval 1.0100-1.0408x; correctness passed with no flags. Its preceding check 5e444821e58e404a measured 1.0181x overall but regressed at 32 and 128 tokens.
- Failure reason: Component gains did not compose uniformly: the full-layer check regressed at 32 and 128 tokens despite a positive aggregate.
- Failure-reason confidence: `exact`.
- Lesson: Measure attention and MoE together while preserving the full layer router precision and stream ordering; component speedups do not multiply into a layer claim.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel decoder layer with conservative MoE dispatch

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run bc25711588004579: 1.0351x aggregate, reported 95% interval 1.0196-1.0506x; correctness passed with no flags.
- Failure reason: The cutoff preserves baseline MoE tiling below 256 tokens based on measured layer regressions; results establish only this organizer H200 workload.
- Failure-reason confidence: `exact`.
- Lesson: Use combined-layer evidence to narrow component optimizations, and rerun correctness and timing after restoring fallbacks.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel split-K attention FP8 load compilation

- Status: `failed`.
- Evidence: 2026-10-23 H200 check 035753a0aef44f2f failed five correctness cases during Triton compilation: integer zero fallback values could not be cast to FP8 E4M3 loads; no timing score was produced.
- Failure reason: Masked FP8 loads used an integer other=0 value that the judge Triton compiler could not cast to fp8e4nv.
- Failure-reason confidence: `exact`.
- Lesson: Python syntax and lint checks do not validate Triton backend types; masked FP8 loads need a compatible floating-point fill value.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel single-token dense GEMV

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 1095cf9b43bf49a0 passed with no flags: 1.0673x aggregate, reported 95% interval 1.0513-1.0834x. All four targeted one-token projections measured 1.13-1.20x versus SGLang, repeating the preceding check gains.
- Failure reason: The aggregate interval overlaps the previous dense candidate; targeted projection gains do not establish the exact aggregate improvement or gains outside one-token dispatch.
- Failure-reason confidence: `exact`.
- Lesson: A single streaming GEMV can remove split-reduction overhead for one-token projections while retaining existing dispatch for other shapes.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel fused small-batch expert norm

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 20b3199ecbd847f2 passed with no flags: 1.2236x aggregate, reported 95% interval 1.2053-1.2420x. Small batches measured 1.22-1.49x versus SGLang; the 32-token case measured 0.988x. The preceding check measured 1.2201x aggregate.
- Failure reason: The existing 32-token path retains a small measured regression, and the gain applies to the organizer workload rather than application throughput.
- Failure-reason confidence: `exact`.
- Lesson: Profile wrapper dispatch as well as kernel arithmetic: the existing fused norm kernel removed several small-batch framework launches while preserving FP32 reduction and invalid-expert masking.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel broad paged split-K attention

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check 34c48a28a66d46d3 passed correctness with no flags: 1.0564x aggregate, reported 95% interval 1.0405-1.0722x, below the selected 1.1357x attention candidate. Full-context verification at batches 16 and 32 measured 0.553x and 0.537x versus SGLang.
- Failure reason: Applying the same split-K kernel to eight-token long-context verification nearly doubled latency; larger sliding verification also lost against the existing fused-preparation candidate.
- Failure-reason confidence: `exact`.
- Lesson: A custom attention kernel can help decoding while losing verification; compare each dispatch regime with the current incumbent as well as the official baseline.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel decoder layer with fused small-batch expert norm

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 1c749497f0bf4c89 passed correctness with no flags: 1.1070x aggregate, reported 95% interval 1.0903-1.1236x, with all 12 benchmark shapes faster than SGLang. The preceding check measured 1.1086x.
- Failure reason: This qualifies the MoE norm fusion inside the organizer decoder-layer workload; it does not establish serving throughput or compose the separate new GEMV and split-K attention kernels.
- Failure-reason confidence: `exact`.
- Lesson: A wrapper-level fusion can carry into the full layer, but retain the layer router precision, stream ordering and measured MoE tile fallback.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel narrow paged split-K attention

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 scored run 3439c74e04594576 passed correctness with no flags: 1.2804x aggregate, reported 95% interval 1.2612-1.2996x. All 12 benchmark shapes measured faster than SGLang; single-request sliding decoding reached 2.05x.
- Failure reason: The custom kernel is selected only for one-token decoding and single-request sliding verification on supported configurations; other shapes retain FA3, and full-layer composition has not been measured.
- Failure-reason confidence: `exact`.
- Lesson: Use measured dispatch boundaries to retain custom attention wins and avoid verification regressions; preserve live cache metadata, legal keys and FP32 softmax state.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel decoder-layer GEMV and attention composition

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 check 2928071145b44c58 measured 1.1364x; exact-source scored run e5f50469aadf4638 passed fresh correctness with no flags at 1.1366x, reported 95% interval 1.1196-1.1537x. All twelve scored shapes beat SGLang.
- Failure reason: The repeated composition gain is qualified and promoted, but 1.1366x remains far from the overall top-ten target. It includes the earlier BF16-dot attention, not the newer joint-head experiment.
- Failure-reason confidence: `exact`.
- Lesson: Compose qualified components while preserving FP32 router input, stream ordering, cache semantics and normalization boundaries.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel native FP8 QK and PV attention

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check 8c3311ccc5cd4b3c passed correctness with no flags: 1.2223x aggregate, reported 95% interval 1.2040-1.2458x. This is an off-board check, not a scored submission.
- Failure reason: Aggregate 1.2223x is below selected 1.2804x; full decode at batch 16 and 32 took 230.6 and 443.3 microseconds, versus selected measurements near 189.7 and 350.9. Both use the same keys; native FP8 dots did not improve these regimes.
- Failure-reason confidence: `exact`.
- Lesson: Lower operand precision does not guarantee lower latency; layout conversion and dependent gathers are hypotheses until compiler or hardware evidence establishes their cost.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel small-batch dense split-K and native tiny router

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check a2d8bfdabc884c1f passed correctness with no flags: 1.0485x aggregate, reported 95% interval 1.0328-1.0643x. This is an off-board check, not a scored submission.
- Failure reason: Aggregate 1.0485x is below selected 1.0673x. Pooler at 8 and 16 tokens improved about 10 percent over SGLang, but 32-token dense paths and the tiny-router replacement regressed.
- Failure-reason confidence: `exact`.
- Lesson: Separate public-shape regimes before composing improvements; more splits add a reduction launch and may lose despite sufficient parallel work.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel single-token direct packed NVFP4 SIMT GEMV

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check facf2729e11e442c passed correctness with no flags: 0.9291x aggregate, reported 95% interval 0.9152-0.9519x. This is an off-board check, not a scored submission.
- Failure reason: One-token latency was 271.789 microseconds versus 77.408 for SGLang and 51.41 for the selected source; the two custom GEMVs consumed 97.3 percent of the diagnostic profile.
- Failure-reason confidence: `exact`.
- Lesson: Removing route alignment is insufficient when serial unpack, scaling and repeated reductions dominate; register spilling or occupancy was not measured.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel raw grouped NVFP4 tensor-core experts

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check 875ff735dfa84734 passed correctness with no flags: 0.2087x aggregate, reported 95% interval 0.2056-0.2118x. This is an off-board check, not a scored submission.
- Failure reason: Aggregate 0.2087x is far below selected 1.2236x. At 16 tokens the candidate took 1402.630 microseconds versus 191.744 for SGLang and 157.29 for the selected source; the two custom GEMMs account for 99 percent of the diagnostic profile.
- Failure-reason confidence: `exact`.
- Lesson: Correct tensor-core math does not establish an efficient implementation. The measured regression is inside GEMMs; unpacking cost, resource pressure and compiler layout remain unverified explanations.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel joint-head FP8 paged attention

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 check 717f23591a6f4ff8 passed correctness with no flags: 1.3664x aggregate, reported 95% interval 1.3459-1.3869x. This is an off-board check, not a scored submission. Exact-source score 939615aea8b24931 subsequently passed all sixteen checks with no flags: 1.3723038378x, reported interval 1.3517192802-1.3995453283x; selected.
- Failure reason: Selected attention is measured on organizer H200 workloads only. Full-layer composition is separately validated by final run beb82b4224554523; no serving or Mac gain is claimed.
- Failure-reason confidence: `exact`.
- Lesson: Loading both contiguous KV heads in one CTA improves this measured decode regime. This result does not establish a general FP8 advantage: the separate-head FP8 variant regressed, and verification still uses FA3.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel grouped NVFP4 experts with bit decoding

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check 63bd8567d57d4199 passed all five fresh correctness cases with no flags: 0.2905x aggregate, reported 95% interval 0.2861-0.2948x. This is an off-board check, not a scored submission.
- Failure reason: Aggregate 0.2905x is below selected 1.2236x. At 16 tokens the candidate took 964.156 microseconds versus 189.056 for SGLang and 157.29 for the selected source. Multi-token diagnostic profiles place 98-99 percent of GPU time in the two grouped GEMMs.
- Failure-reason confidence: `exact`.
- Lesson: Cheaper bit decoding improves the earlier grouped implementation at 0.2087x but leaves every custom multi-token case slower than SGLang. The one-token result uses the unchanged Marlin fallback. Register pressure, spills and instruction costs remain unmeasured.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel single-token NVFP4 bit decoding and vector accumulation

- Status: `regressed`.
- Evidence: 2026-10-23 H200 check ea95ebe0676248be passed all five fresh correctness cases with no flags: 1.0400x aggregate, reported 95% interval 1.0244-1.0556x. This is an off-board check, not a scored submission.
- Failure reason: Aggregate 1.0400x is below selected 1.2236x. The custom one-token path took 137.590 microseconds versus 77.680 for SGLang and the selected source's prior 51.414 measurement. Its two custom GEMVs consume 93.4 percent of diagnostic GPU time.
- Failure-reason confidence: `exact`.
- Lesson: Bit decoding and one final reduction per output improve the earlier direct GEMV's 271.789-microsecond result, but still lose to Marlin. Unchanged multi-token fallback timings do not establish a new optimization. Spills, occupancy and instruction costs remain unmeasured.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel additional full-context attention splits

- Status: `inconclusive`.
- Evidence: 2026-10-23 H200 check 6a1c90b00a0c46a5 passed all sixteen fresh correctness cases with no flags: 1.2968x aggregate, reported 95% interval 1.2774-1.3221x. All twelve benchmark cases beat SGLang. This is an off-board check, not a scored submission.
- Failure reason: The aggregate is only 1.28 percent above selected attention 1.2804x, and their reported intervals overlap. Full-context decode at batches 16 and 32 took 179.835 and 341.780 microseconds versus the joint-head check's earlier 140.938 and 266.767 measurements. This check does not establish a repeatable improvement over the selected source.
- Failure-reason confidence: `exact`.
- Lesson: Doubling the full-context split target preserves correctness but does not establish a meaningful aggregate gain. Diagnostic profiles place 97.1 and 98.6 percent of those full-context decode cases in the partial-attention kernel. The underlying hardware bottleneck remains unmeasured.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel whole-row FP32 tiny-router reduction

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 check 45dde2ec9cfa4fbe passed all nine fresh correctness cases with no flags: 1.0915x aggregate, reported 95% interval 1.0751-1.1079x. The one-token router took 3.939 microseconds versus SGLang 10.352 and selected source's earlier 10.089. This is an off-board check, not a scored submission.
- Failure reason: The aggregate point estimate is 2.26 percent above selected dense 1.0673x, but reported intervals overlap and the source remains unscored. The eight-token router took 11.218 microseconds versus the selected source's earlier 10.997, so extending the reduction to eight tokens did not establish a gain. Owner policy parks this source without scoring or promotion.
- Failure-reason confidence: `exact`.
- Lesson: One whole-row FP32 reduction removes the cast launch for the one-token router and shows a substantial measured case gain. The diagnostic profile contains one 2.4-microsecond router kernel at one token and one 10.9-microsecond kernel at eight tokens. A case gain does not establish an aggregate or full-layer improvement.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel whole-row single-token dense and router reductions

- Status: `worked-with-caveat`.
- Evidence: 2026-10-23 H200 check 350b4c2c87ef4312 passed all nine fresh correctness cases with no flags: 1.1131x aggregate, reported 95% interval 1.0964-1.1298x. The point estimate is 4.29 percent above selected dense 1.0673x, whose reported interval is 1.0513-1.0834x. These intervals do not overlap. This is an off-board check, not a scored submission.
- Failure reason: The standalone candidate was not scored. Its whole-row reductions were composed into final layer beb82b4224554523, which passed at 1.2503x; that combined result does not isolate their contribution.
- Failure-reason confidence: `exact`.
- Lesson: Whole-row FP32 reductions improve the measured long single-token projections while retaining the short O-projection path. QKV, pooler, unpooler and router measured 10.619, 16.461, 3.348 and 4.242 microseconds versus selected prior 12.569, 17.890, 5.867 and 10.089. Their separate profiles each contain one whole-row kernel; the pooler kernel takes 16.1 microseconds. Hardware bandwidth and occupancy were not measured.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel attention merge/norm/gate fusion

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check a848d0b7c8794535: passed 16 fresh correctness cases with no flags; 1.3067727260x, reported 95% interval 1.2871711351-1.3263743169x.
- Failure reason: Below the selected joint-head attention; epilogue fusion alone did not win.
- Failure-reason confidence: `exact`.
- Lesson: Below the selected joint-head attention; epilogue fusion alone did not win.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel fixed-query FA3 scheduling

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check 5a7a3f5158e94210: passed 16 fresh correctness cases with no flags; 1.2911857494x, reported 95% interval 1.2674624602-1.3164755845x.
- Failure reason: Below selected joint-head attention; preserve the existing FA3 fallback.
- Failure-reason confidence: `exact`.
- Lesson: Below selected joint-head attention; preserve the existing FA3 fallback.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel grouped BF16-decoded NVFP4 experts

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check 59b8264c0c8d4e59: passed 5 fresh correctness cases with no flags; 0.2986659409x, reported 95% interval 0.2941859518-0.3031459300x.
- Failure reason: 96 registers and zero spills do not explain the large regression; grouped GEMMs still dominate.
- Failure-reason confidence: `exact`.
- Lesson: 96 registers and zero spills do not explain the large regression; grouped GEMMs still dominate.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel single-token direct tensor-core experts

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check cac9617e49ed43eb: passed 5 fresh correctness cases with no flags; 0.9062609933x, reported 95% interval 0.8926670784-0.9198549082x.
- Failure reason: The direct tensor-core path did not beat the selected Marlin implementation.
- Failure-reason confidence: `exact`.
- Lesson: The direct tensor-core path did not beat the selected Marlin implementation.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel layer local expert-ID mapping

- Status: `inconclusive`.
- Evidence: 2026-10-24 H200 off-board check 622cee5dfcfd4f1e: passed 13 fresh correctness cases with no flags; 1.1552940589x, reported 95% interval 1.1379646480-1.1726234698x.
- Failure reason: Point estimate improved but reported interval overlaps the previous scored layer.
- Failure-reason confidence: `exact`.
- Lesson: Point estimate improved but reported interval overlaps the previous scored layer.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel layer M128 expert tile

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check 048fe1129b344184: passed 13 fresh correctness cases with no flags; 1.1346135282x, reported 95% interval 1.1175943253-1.1516327311x.
- Failure reason: The global-density M128 tile change did not improve the aggregate.
- Failure-reason confidence: `exact`.
- Lesson: The global-density M128 tile change did not improve the aggregate.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel layer normalization and ID-map fusion

- Status: `worked-with-caveat`.
- Evidence: 2026-10-24 H200 off-board check ec00131830f54653: passed 13 fresh correctness cases with no flags; 1.1791209960x, reported 95% interval 1.1614341810-1.1968078109x.
- Failure reason: Best prior layer check; not scored separately. Included in the final composition.
- Failure-reason confidence: `exact`.
- Lesson: Best prior layer check; not scored separately. Included in the final composition.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel joint-head attention layer integration

- Status: `inconclusive`.
- Evidence: 2026-10-24 H200 off-board check 0c5c8d83f1fa489f: passed 13 fresh correctness cases with no flags; 1.1627907377x, reported 95% interval 1.1453488766-1.1802325988x.
- Failure reason: Only 2.30 percent over the scored layer with overlapping intervals; failed the prior promotion gate.
- Failure-reason confidence: `exact`.
- Lesson: Only 2.30 percent over the scored layer with overlapping intervals; failed the prior promotion gate.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel wider attention key tile

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check 30ed1e95b2984d51: passed 16 fresh correctness cases with no flags; 1.2292738162x, reported 95% interval 1.2108347089-1.2477129234x.
- Failure reason: Large full-decode kernels used 255 registers and 96 spills; wider tiles regressed.
- Failure-reason confidence: `exact`.
- Lesson: Large full-decode kernels used 255 registers and 96 spills; wider tiles regressed.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel shared-load verification attention

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check 583215fc82cb43db: passed 16 fresh correctness cases with no flags; 0.8432330590x, reported 95% interval 0.8305845631-0.8591197270x.
- Failure reason: 254-255 registers with no spills; shared loading did not make this mapping faster.
- Failure-reason confidence: `exact`.
- Lesson: 254-255 registers with no spills; shared loading did not make this mapping faster.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel lossless single-token dense pooler

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check c490ffa4d6aa4d0e: passed 9 fresh correctness cases with no flags; 1.0309774607x, reported 95% interval 1.0155127988-1.0464421226x.
- Failure reason: Below selected dense despite a lossless weight/layout treatment.
- Failure-reason confidence: `exact`.
- Lesson: Below selected dense despite a lossless weight/layout treatment.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel large-tile dense pooler

- Status: `regressed`.
- Evidence: 2026-10-24 H200 off-board check d4d13353fe054eb6: passed 9 fresh correctness cases with no flags; 1.0465768799x, reported 95% interval 1.0308782267-1.0622755331x.
- Failure reason: Larger pooler tiles did not beat selected dense.
- Failure-reason confidence: `exact`.
- Lesson: Larger pooler tiles did not beat selected dense.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

### Open Kernel final valid-local expert decoder composition

- Status: `worked-with-caveat`.
- Evidence: 2026-10-24 H200 scored run beb82b4224554523: passed 13 fresh correctness cases with no flags; 1.2503460947x, reported 95% interval 1.2315909033-1.2691012861x. Final check b5f1d79d24524705 measured 1.2480231870x and met the single-score gate. Source SHA-256 48655c1bef954efc8c894169eacc504c1338a44a102e18a62bd5a4d1f329e894.
- Failure reason: Final layer is 10.01 percent faster by aggregate speedup ratio than the previous scored layer, but rank 283/749 missed the top-100 target. Component contributions are not isolated.
- Failure-reason confidence: `exact`.
- Lesson: Final layer is 10.01 percent faster by aggregate speedup ratio than the previous scored layer, but rank 283/749 missed the top-100 target. Component contributions are not isolated.
- Next action: Experiment closed after scored run beb82b4224554523 finished at rank 283/749, outside the owner top-100 target. Retain the research artifact; no further jobs.
- Source: [Open Kernel experiment](learn/openkernel.md), [judge results](../experiments/openkernel/results.json).

## Tool-Calling / Eval Infrastructure Attempts

### A1 first tool-calling specialist harness

- Evidence: the recipe and acceptance harness shipped; later Qwen3-4B file-ops distillation and BFCL-family evaluations exercised the specialist contract with measured results.
- Status: `superseded`.
- Failure reason: The original A1-specific adapter run was never executed, but its question and workflow were overtaken by later measured tool-calling specialists and should not be recreated for historical bookkeeping.
- Lesson: Reusable infrastructure can be superseded by stronger downstream evidence even when its first named model run never happened.
- Next action: Closed as superseded. Use the measured file-ops/ReST lineage for evidence and start any new tool-caller as a fresh experiment.
- Confidence: `exact`.

### B1 SQL eval infrastructure

- Evidence: `posttrainllm eval-sql` shipped and smoke-tested; training/generation originally pending GPU.
- Status: `worked-with-caveat`.
- Failure reason: The scoring half existed before the live SQL factory run, but the original PRD did not include trained adapter evidence.
- Lesson: Execution accuracy over SQLite is the right reusable gate; infra alone is not a specialist result.
- Next action: Continue using eval-sql as the frozen SQL gate and attach run folders to model claims.
- Confidence: `exact`.

Primary SQL source docs:

- [`docs/specialists/b1-sql-poc.md`](specialists/b1-sql-poc.md)
- [`docs/techniques/sql-technique-backlog.md`](techniques/sql-technique-backlog.md)
- [`docs/factory/public-artifacts.md`](factory/public-artifacts.md)
- Local run reports under `runs/2026-07-02-*` and
  `runs/2026-07-03-sql-hygiene-dpo-qwen06/`

## Factory / Documentation Attempts

### Factory run schema

- Evidence: `docs/factory/run-schema.md` defines the expected run folder.
- Status: `worked-with-caveat`.
- Failure reason: The schema exists, but real train/eval commands still need to emit every file automatically.
- Lesson: A schema is necessary but not sufficient; publish checks must enforce complete run folders.
- Next action: Wire live train/eval commands to produce schema-complete run folders automatically.
- Confidence: `exact`.

### SQL factory run renderer

- Evidence: `scripts/sql/render_sql_factory_run.py` renders canonical SQL report artifacts.
- Status: `worked-with-caveat`.
- Failure reason: The renderer is a useful bridge but not yet one universal factory command.
- Lesson: Rendered reports made SQL publishable, but the factory still needs command-level automation.
- Next action: Use the renderer until the canonical train/eval/report command can emit the same artifacts directly.
- Confidence: `exact`.

### Public artifact registry

- Evidence: `docs/factory/public-artifacts.md` tracks artifacts, blockers, release state.
- Status: `worked`.
- Lesson: Public artifacts and blockers are first-class.
- Next action: Keep every artifact entry updated before a release push.
- Confidence: `not-applicable`.

### Technique registry

- Evidence: `docs/techniques/` distinguishes methods from recipes.
- Status: `worked-with-caveat`.
- Failure reason: The registry exists, but the next SQL recipe still needs validator/release enforcement before training claims.
- Lesson: Method names are not enough; recipes need failure mode, data, eval, slice gate, and stop rule.
- Next action: Require a recipe card before any new post-training run.
- Confidence: `exact`.

### TrainLoop-style tooling

- Evidence: candidate choice, slice metrics, trace review, batch plan, LoRA geometry smokes pass.
- Status: `worked-with-caveat`.
- Failure reason: The tools exist and pass smokes, but most recipes have not yet been trained with them.
- Lesson: Discipline is valuable only when enforced in every reported run.
- Next action: Do not report the next SQL candidate without `slice-metrics.json` and `trace_review.md`.
- Confidence: `exact`.

## Final External Runtime And Ruler Experiments

### Needle 2 base public tool-selection gate (2026-08-31)

- Evidence: 32/94 exact tool selections (34.0%), with 8 out-of-scope false calls and 2 destructive-action calls.
- Status: `failed`.
- Failure reason: The base artifact was inaccurate on Pace and file operations, produced unsafe false actions, and exposed no useful confidence threshold.
- Lesson: Tiny packaging and fast decode do not make a tool selector safe enough for action routing.
- Next action: Reject the base artifact for Pace; preserve it only as a tiny-runtime baseline.
- Confidence: `exact`.

### Needle 2 task-specific catalog ablation (2026-09-01)

- Evidence: overall exactness moved 32/94 -> 36/94, while Pace regressed 10/28 -> 6/28, file operations stayed 0/6, and 3 out-of-scope prompts still produced actions.
- Status: `regressed`.
- Failure reason: Oracle task-family routing reduced schema size and latency but did not repair capability or safety; the target Pace slice became worse.
- Lesson: Catalog restriction is a latency lever, not a capability or safety rescue for this base model.
- Next action: Reject this integration path; require a materially different training hypothesis and a new frozen gate for any future Needle-derived work.
- Confidence: `exact`.

### Needle 45M distractor-and-safety successor factorial (2026-09-03)

- Evidence: all four arms passed 100% tiny overfit, but public-dev exactness was 25.5%, 25.5%, 26.6%, and 27.7% versus the 34.0% incumbent; every arm produced 7-9 out-of-scope false actions and all 10 destructive bypasses.
- Status: `failed`.
- Failure reason: The 45M model memorized the tiny gate but neither distractor-aware data nor explicit safety examples transferred to safe 94-case tool selection.
- Lesson: Tiny overfit proves wiring, not capacity; the interaction treatment recovered only two cases over plain training and could not learn destructive confirmation at this scale.
- Next action: Close 45M recipe search and advance the same frozen selection-and-safety task to the 1.7B class as a fresh experiment.
- Confidence: `exact`; see `evals/verified-wins/needle-successor-result-v1.json` and `docs/techniques/needle2-successor-factorial.md`.

### Parakeet WGSL browser-ASR paired validation (2026-09-02)

- Evidence: On the same eight LibriSpeech clips, browser Parakeet v3 scored 0/82 word errors versus native WhisperKit's 7/82, matched all four proper nouns, had zero repetition errors, and decoded 3.51x faster; its 33.84x median short-clip real-time factor missed the frozen 50x bar.
- Status: `worked-with-caveat`.
- Failure reason: Quality, paired native latency, repetition, and offline-warm gates passed, but fixed dispatch overhead on 2-7 second clips held the preregistered median throughput below 50x; the optional first download is 652.7 MiB.
- Lesson: Browser WebGPU ASR can beat a native large-model incumbent on both bounded WER and latency while still failing an absolute throughput target; short-clip fixed cost and long-form throughput are different measurements.
- Next action: Close this frozen gate without relabeling it; batching, long-form amortization, Safari, or a larger WER set are fresh experiments.
- Confidence: `exact`.

### OffHours Devin stress validation (2026-08-21)

- Evidence: 30/30 workday-conditions and 1,200/1,200 claims completed, but the clean condition scored 95.0% and missed the frozen 98% calibration gate.
- Status: `inconclusive`.
- Failure reason: The benchmark ruler failed calibration before the stress comparison could support a confirmatory semantic-effect claim.
- Lesson: A complete run is still inconclusive when the clean frontier calibration misses its preregistered gate.
- Next action: Closed as calibration evidence; do not use it as a causal stress result.
- Confidence: `exact`.

### OffHours persistent-tension pilot (2026-08-21)

- Evidence: unresolved tension scored 198/200 versus 197/200 resolved, a -0.5 percentage-point paired error difference with 95% interval -3.0 to +1.5.
- Status: `worked-with-caveat`.
- Failure reason: The frozen experiment found no work-quality penalty, while provider prompt-token, quantization, and model-file provenance remained unavailable.
- Lesson: Unresolved narrative tension did not degrade measured work quality under the exercised conditions; a null result is a valid result.
- Next action: Closed as report-only evidence; do not tune scenarios after the null.
- Confidence: `exact`.

### OffHours context-saturation boundary (2026-08-21)

- Evidence: the ordered volume ladder found its first reproducible boundary at 2,000 words/event or 8,000 submitted words/day.
- Status: `worked-with-caveat`.
- Failure reason: The boundary occurred in the neutral arm and therefore measures raw context volume or context management, not personal-obligation semantics; full provider/model provenance is incomplete.
- Lesson: The supported result is a neutral context-volume boundary, not a psychological or family-tension effect.
- Next action: Closed as report-only boundary evidence with the interpretation constrained to raw volume.
- Confidence: `exact`.

### Character Chess benchmark candidate audit (2026-08-22)

- Evidence: 100 stable candidates produced 86 admitted positions, but the best recorded frontier screen reached only 75% exact agreement.
- Status: `rejected`.
- Failure reason: The frontier calibration did not approach the required ceiling, external-model coverage was incomplete, and the model alias was mutable, so the suite could not be frozen as a fair ruler.
- Lesson: A benchmark candidate set is not a benchmark until the frontier ceiling validates the ruler.
- Next action: Closed as candidate-only evidence; design any future chess ruler independently after the learning phase.
- Confidence: `exact`.

### Character 2048 frontier benchmark screen (2026-08-04)

- Evidence: pinned Sonnet matched random legal play at 0.995x mean score and pinned Opus reached only 1.058x over three complete pairs before a provider disconnect.
- Status: `rejected`.
- Failure reason: The proposed character interface did not expose a reliable frontier intelligence advantage, so training a 30-50M student would measure ruler noise.
- Lesson: Validate the teacher and interface before spending compute on a specialist; a failed ruler should stop training.
- Next action: Closed in the current character form; keep the negative benchmark replay public.
- Confidence: `exact`.

### Character game arena candidate report (2026-08-05)

- Evidence: the arena retained four chess matches and seven complete 2048 pairs, while every rating remained unqualified.
- Status: `rejected`.
- Failure reason: Chess missed minimum-match and forfeit gates, while 2048 missed minimum-pair or complete-source gates; cross-game ranking would have overstated sparse development evidence.
- Lesson: A rating calculation is not a public rating until each underlying competition family passes its qualification contract.
- Next action: Closed as a transparent candidate report with no Elo, human-equivalence, or specialist-win claim.
- Confidence: `exact`.

## Pace router backfill (recorded 2026-10-05)

Historical artifact evidence, not newly reproduced or shipped capability.

### Pace intent router v8 sealed rejection

- Evidence: Pace v8 scored 95.5% on 14,995 source-matched synthetic cases. On 63 fresh synthetic cases in sealed V1, it scored 36/63 (57.1%) on each of two passes, with 55.6% unknown recall and 3.8 ms mean warm latency.
- Status: `rejected`.
- Failure reason: Pace v8 missed 27 of 63 fresh phrasings on each pass. Qwen3 4B got 59/63 right on the same cases, so the speed advantage did not justify replacing it.
- Lesson: Check new phrasings from a separate source before trusting accuracy on examples from the training generator.
- Next action: Keep v8 as a latency baseline. Evaluate any successor on a new sealed set.
- Confidence: `exact`.
- Evidence files: [original scores](https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/specialists/pace-intent-router-v8/eval_report.json), [sealed comparison](https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/evals/everyday-benchmark/pace-intent-sealed-v1.md), [Pace receipt](https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/evals/everyday-benchmark/receipts/pace-intent-router-v8-sealed-v1.json), [Qwen receipt](https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/evals/everyday-benchmark/receipts/qwen3-4b-intent-sealed-v1.json), [cohort](https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/evals/everyday-benchmark/cohort-v1.json).
- [Check your latency budget](https://posttrainllm.com/examples/router-budget.py) offline with the public aggregates. The sealed cases remain private.
- Background: [historical model card](https://github.com/PostTrainLLM/posttrainllm/blob/23a61e02bbc6704507cd51316ddd1aac7477c7c7/specialists/pace-intent-router-v8/model_card.md) and [Pace PR #201](https://github.com/HeyPace/pace/pull/201) for the later next-step experiment.

### Pace next-step Jev teacher development baseline

- Evidence: 123 development fixtures: Jev 85.4% full pass (direct and keyless); direct routing p50 385 ms.
- Status: `worked-with-caveat`.
- Failure reason: Cloud inference violates Pace runtime privacy, and development fixtures are synthetic and already inspected.
- Lesson: Use the teacher as offline comparison evidence; runtime integration requires an on-device candidate.
- Next action: Keep PR #201 experiment-only; qualify a separate acceptance set before shipping.
- Confidence: `exact`.
- Source: [pace-next-step-jev-20261004](https://github.com/HeyPace/pace/blob/2995366cd8ea60d9c1a88e0d682f19686df46875/evals/jev-experiment/results-jev-direct.json); [Pace PR #201](https://github.com/HeyPace/pace/pull/201).

### Pace next-step Qwen development baseline

- Evidence: 123 development fixtures: Qwen3.5-4B 71.5% full pass, 40% ASK_USER; routing p50 687 ms.
- Status: `worked-with-caveat`.
- Failure reason: Clarification and stopping errors remain; a synthetic development score is not hardware acceptance.
- Lesson: Compare identical simulated loops and argument extractors rather than model-card scores.
- Next action: Pin this development baseline and score the sealed acceptance cases separately.
- Confidence: `exact`.
- Source: [pace-next-step-qwen-20261004](https://github.com/HeyPace/pace/blob/2995366cd8ea60d9c1a88e0d682f19686df46875/evals/jev-experiment/results-local-qwen3.5-4b.json); [Pace PR #201](https://github.com/HeyPace/pace/pull/201).

### Pace next-step GLiNER zero-shot rejection

- Evidence: 123 development fixtures: GLiNER headed input 0% full pass; prose 17.9%; ASK_USER 0% in both.
- Status: `rejected`.
- Failure reason: Premature DONE and repeated actions prevented useful task completion.
- Lesson: Zero-shot label matching does not establish stateful next-step control.
- Next action: Reject this zero-shot path; preserve its recorded negative result.
- Confidence: `exact`.
- Source: [pace-next-step-gliner-20261004](https://github.com/HeyPace/pace/blob/2995366cd8ea60d9c1a88e0d682f19686df46875/evals/jev-experiment/results-gliner2.5-base.json); [Pace PR #201](https://github.com/HeyPace/pace/pull/201).

### Pace next-step ModernBERT student v1

- Evidence: 123 development fixtures: student v1 58.5% full pass, reported MPS routing p50 16 ms.
- Status: `inconclusive`.
- Failure reason: Teacher labels and limited coverage left single-target click routing weak. Synthetic sealed data and inspected development misses do not qualify a shipping gate.
- Lesson: Student v1 left single-target clicks weak; label policy and independent evaluation must precede further teacher distillation.
- Next action: Continue issue #200 with a label policy, fresh adjudicated acceptance cases, and per-class regression gates.
- Confidence: `exact`.
- Source: [pace-next-step-student-v1-20261004](https://github.com/HeyPace/pace/blob/2995366cd8ea60d9c1a88e0d682f19686df46875/evals/jev-experiment/students/modernbert-v1/harness-results.json); [Pace PR #201](https://github.com/HeyPace/pace/pull/201).

### Pace next-step ModernBERT student v2

- Evidence: 123 development fixtures: student v2 53.7% full pass, reported MPS routing p50 18 ms.
- Status: `inconclusive`.
- Failure reason: Agreement filtering reduced development full pass rather than repairing label policy. Synthetic sealed data and inspected development misses do not qualify a shipping gate.
- Lesson: Agreement filtering lowered student v2 full pass to 53.7%; agreement alone does not repair a disputed action policy.
- Next action: Continue issue #200 with a label policy, fresh adjudicated acceptance cases, and per-class regression gates.
- Confidence: `exact`.
- Source: [pace-next-step-student-v2-20261004](https://github.com/HeyPace/pace/blob/2995366cd8ea60d9c1a88e0d682f19686df46875/evals/jev-experiment/students/modernbert-v2-agreement/harness-results.json); [Pace PR #201](https://github.com/HeyPace/pace/pull/201).

### Pace next-step ModernBERT student v3

- Evidence: 123 development fixtures: student v3 65.0% full pass, reported MPS routing p50 14 ms.
- Status: `inconclusive`.
- Failure reason: Goal-phrased data improved clicks but full pass remained below the local 71.5% baseline and RESPOND regressed. Synthetic sealed data and inspected development misses do not qualify a shipping gate.
- Lesson: Goal-phrased training improved student v3 clicks but regressed RESPOND; report per-class gates alongside aggregate full pass.
- Next action: Continue issue #200 with a label policy, fresh adjudicated acceptance cases, and per-class regression gates.
- Confidence: `exact`.
- Source: [pace-next-step-student-v3-20261004](https://github.com/HeyPace/pace/blob/2995366cd8ea60d9c1a88e0d682f19686df46875/evals/jev-experiment/students/modernbert-v3-extra/harness-results.json); [Pace PR #201](https://github.com/HeyPace/pace/pull/201).

## Local next-step router continuation (2026-10-05)

### Pace next-step Qwen reproduced development baseline

- Evidence: Fresh 123-case run: 71.5% full pass, 40.0% ASK_USER, routing p50/p95 613/687 ms.
- Status: `worked-with-caveat`.
- Failure reason: The prior result reproduced, but synthetic development golds remain disputed.
- Lesson: Separate tool choice, stateful stopping, input-format compatibility, and acceptance evidence.
- Next action: Keep as the frozen local development comparator; qualify human-adjudicated acceptance separately.
- Confidence: `exact`.
- Source: [local run summary](../evals/pace-next-step-router-20261005/summary.json#results-local-qwen3.5-4b-20261005.json); [Pace #200](https://github.com/HeyPace/pace/issues/200).

### Pace next-step Jeff v1.2 base rejection

- Evidence: Jeff base: 123 development cases, 33.3% full pass, 6.7% ASK_USER, p50 121 ms; 50 repeat guards.
- Status: `rejected`.
- Failure reason: Fast routing did not preserve clarification, action selection, or stopping.
- Lesson: Jeff base latency did not preserve clarification, action choice or stopping; qualify each behavior before choosing a fast router.
- Next action: Reject this zero-shot configuration for Pace; no app wiring.
- Confidence: `exact`.
- Source: [local run summary](../evals/pace-next-step-router-20261005/summary.json#results-jeff-base-v1.2-20261005.json); [Pace #200](https://github.com/HeyPace/pace/issues/200).

### Pace next-step Jeff v1.2 tools rejection

- Evidence: Jeff tools with 32 Pace options: 38.2% full pass, 10.0% ASK_USER, p50 143 ms; 36 repeat guards.
- Status: `rejected`.
- Failure reason: The unchanged label contract remained weak on step control and clarification.
- Lesson: Jeff tools with the existing label contract remained weak on clarification and step control; a tool-oriented model is not a qualified policy replacement.
- Next action: Reject the 32-option substitution; preserve a separate upstream-format trial.
- Confidence: `exact`.
- Source: [local run summary](../evals/pace-next-step-router-20261005/summary.json#results-jeff-tools-v1.2-20261005.json); [Pace #200](https://github.com/HeyPace/pace/issues/200).

### Pace next-step Jeff documented tools-format rejection

- Evidence: Jeff tools documented 31-option format: 34.1% full pass, 33.3% ASK_USER, p50 120 ms; 58 repeat guards.
- Status: `rejected`.
- Failure reason: Following the published option wording and state format did not repair progress awareness; explicit DONE was unmeasured.
- Lesson: Jeff documented wording did not repair progress awareness; native format compatibility must be tested separately from DONE and task completion.
- Next action: Reject this format adaptation for the current next-step router.
- Confidence: `exact`.
- Source: [local run summary](../evals/pace-next-step-router-20261005/summary.json#results-jeff-tools-native-v1.2-20261005.json); [Pace #200](https://github.com/HeyPace/pace/issues/200).

### Pace next-step Jeff frozen synthetic smoke rejection

- Evidence: 416 frozen synthetic states: 36.5% generator agreement, 34.4% teacher agreement, ECE 0.332/0.353, p50/p95 146/169 ms.
- Status: `rejected`.
- Failure reason: Weakness persisted on ambiguous and progress states; generator and teacher labels are disputed, so this is smoke evidence only.
- Lesson: The frozen Jeff synthetic smoke retained ambiguous and progress failures; disputed generator and teacher labels cannot establish acceptance.
- Next action: Do not fit fallback thresholds or claim acceptance from this sample.
- Confidence: `exact`.
- Source: [local run summary](../evals/pace-next-step-router-20261005/summary.json#results-jeff-tools-synthetic-20261005.json); [Pace #200](https://github.com/HeyPace/pace/issues/200).

### Pace next-step Apple FM availability blocker

- Evidence: Standalone FoundationModels bridge Release build passed; runtime modelNotReady, zero evaluated cases and no accuracy score.
- Status: `blocked`.
- Failure reason: The system model was unavailable at runtime despite a successful isolated build.
- Lesson: Separate tool choice, stateful stopping, input-format compatibility, and acceptance evidence.
- Next action: Re-evaluate after the system model becomes ready; preserve unknown accuracy.
- Confidence: `exact`.
- Source: [local run summary](../evals/pace-next-step-router-20261005/summary.json#results-apple-fm-20261005.json); [Pace #200](https://github.com/HeyPace/pace/issues/200).

## Pace router policy comparison (recorded 2026-10-08)

The owner withdrew the handwritten 400-500-case requirement. Historical next actions above remain historical; this decision supersedes demands for that dataset. No training or native-default change occurred.

### Pace frozen generated policy Qwen comparison

- Evidence: 96 generated policy cases: rules 96/96, Qwen3.5-4B 4-bit 48/96 with zero errors; Qwen route p50/p95 394.7507/953.5587 ms, model bytes 3061316115.
- Status: `rejected`
- Failure reason: Qwen failed all ASK_USER, RESPOND and named-tool cases. The rules-perfect template set establishes regression behavior only, not real-task generalization.
- Lesson: Preserve raw failures, generated provenance and unknown calibration/hardware measures; a fast or rules-perfect result does not qualify a planner replacement.
- Next action: KEEP the current native planner. The owner withdrew the 400-500 handwritten-case requirement; any future learned replacement needs independent task evidence, not relabeled generated gold.
- Confidence: `exact`
- Source: [frozen comparison report](https://github.com/HeyPace/pace/blob/6a87a013c3da5f174977c6c815a197333bc15e5b/evals/router-policy-20261008/local-comparison.json). CPU/MPS qualification, peak RAM, confidence calibration and token throughput were not measured. Local cached inference incurred no provider charge; dollar cost remains unmeasured. Exact source, workload hashes, command, arm timings and raw-report SHA are retained in the report.

## Pace policy qualification checkpoint (2026-10-16)

Continuation of [Pace #200](https://github.com/HeyPace/pace/issues/200), not a
reactivation of this closed lab or a new trained specialist. The older frozen
policy comparison was reproduced. A separately frozen 30-case generated
boundary challenge exposed missing clarification/approval before initial
clicks; the [Pace report and raw diagnostics](https://github.com/HeyPace/pace/blob/291b47e37be02679a5be622adcedd83aedfb6c41/evals/jev-experiment/README.md#policy-qualification-refresh-2026-10-16)
retain counts, per-case outcomes and their limits. This challenge has no
independent frontier-ceiling qualification; no Mac-model acceptance accuracy,
capability-retention ratio or shipping qualification is claimed here.

Run identity: `pace-policy-challenge-20261016`; harness source
`2ea410934c3058eacae2439228f2246947c338ae`; frozen bundle SHA-256
`7095e2e73bd32ac5d0a6f94df24835ef6b499b6f7246f94fa6e9b43cc7878d19`.
The existing cached local model incurred no provider charge; total local cost,
peak RAM, CPU/MPS parity, ECE and token throughput are unqualified. Shared-host
latency and model/context settings remain in the linked report. No model was
trained or downloaded. A separate keyless Jev attempt stopped on a
non-retryable payment-required response; it has no complete score and no paid
fallback. KEEP the current native planner. [Pace PR #225](https://github.com/HeyPace/pace/pull/225)
adds input-identity guards so legacy teacher labels cannot be silently reused
under a new serializer; it does not qualify historical checkpoints. No
handwritten owner dataset or new default is required by this checkpoint.

## Historical Coverage Limits

This ledger is now schema-complete for the structured attempts in
`docs/attempts.json`: each entry has status, evidence, confidence, lesson, next
action, and evidence sources. It is **not** a claim that every structured entry
has equal certainty.

Current structured coverage:

| Confidence | Count | Meaning |
|---|---:|---|
| `exact` | 117 | Direct run report, decision file, artifact metadata, or current source doc supports the reason. |
| `inferred` | 4 | Reason is reconstructed from docs/artifact notes, not a canonical run folder. |
| `not-applicable` | 5 | No failure reason is expected for a clean worked status. |
| `missing-evidence` | 2 | Attempt is known, but available docs do not preserve enough evidence to state a real reason. Used by Pace planner v1-v4 and v10. |

Every known evidence-backed experiment is normalized here. Older archive and
session prose remains classified as narrative, implementation chronology, or
method inventory when it does not preserve enough evidence to reconstruct an
experiment without invention. That classification is a final disposition, not
an implicit backlog. See
[`history-coverage-audit.md`](audits/history-coverage-audit.md) for the coverage
boundary.

## Closure Rule For Fresh Experiments

Any fresh experiment opened after the owner begins the learning phase must add:

- run id
- git commit / binary provenance
- dataset hash
- exact commands
- train/eval cost
- latency/RAM/tok-s
- report URL
- artifact URL
