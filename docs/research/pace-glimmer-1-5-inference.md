# Pace on M5 Pro — shortening the wait for a local answer

On 20 December 2026 we tested Meta Muse Glimmer 1.5 in [Pace PR 297](https://github.com/HeyPace/pace/pull/297). On six short questions the warm server produced its first visible text in a median **208 ms** when prompted directly in the answer channel, compared with **2,479 ms** through chat completions. That measures a change in how much the model generates before answering. It does not establish a change in decode throughput.

## What changed

Even with low reasoning effort and a zero reasoning budget, chat completions could spend seconds generating before returning visible text. For a standalone question such as “Capital of France?”, Pace can ask the server to render the model's chat template and then continue directly in the user-facing channel. This trades away an opportunity for deliberation. Keep it narrow.

- Require a confident simple answer or chat classification. Exclude actions, history-dependent questions, current information, screen suggestions, active visual context, visual explanations and Japanese practice. Skip empty questions, model control delimiters and inputs over 300 UTF-8 bytes.
- Send just the current question and short instructions. Require the rendered prompt to end in `<|start|>assistant`, then append ` to=user<|message|>` including the leading space. Treat this as specific to the pinned model. Recheck on runtime or template changes.
- In Pace, buffer the complete response with an 80-token cap. Reject truncation, unrecognized stops, empty text, control tags, structured output and `PACE_USE_SELECTED_PLANNER` before speech. Retry through the regular local planner with the original context when the template or answer is unsuitable. The regular planner retains structured action handling.
- Switching to Codex is a separate user choice with off-device consent. There is no automatic cloud retry or API charge for this local path. Hardware, electricity, storage and the initial download still have costs.

## Reproduce the server comparison

Apple M5 Pro, 48 GiB unified memory. Homebrew llama.cpp build 12774 (171527522). [Meta GGUF](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF) file `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf`, 15,686,273,440 bytes, SHA-256 `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91`.

Use a single authenticated offline server on a private loopback port with the flags below. Pace uses a fresh child-only bearer token, disables redirects and verifies the model alias before sending a prompt.

```text
--offline --no-webui --host 127.0.0.1 --port PORT --model FILE --alias bench
--ctx-size 16384 --parallel 1 --reasoning-effort low --reasoning-budget 0
--sleep-idle-seconds 180
```

Use temperature zero, prompt caching and streaming. Start a monotonic clock before each request and stop timing at the first nonempty content delta. Drain the stream before the next request. Ignore reasoning deltas. Both arms use the same system message, “You are Pace, a concise voice assistant. Answer with only the result, in one or two words.” Set `chat_template_kwargs.reasoning_effort` to `low`.

1. **Chat** posts system and user messages to `/v1/chat/completions` with `max_tokens=256`.
2. **Direct** posts the same payload to `/apply-template`, adds the suffix above and sends the prompt to `/completion`. Include both calls in the timing. Stop on `<|eot|>`, `<|eom|>` or `<|start|>`.
3. Warm both arms with “Capital of Italy?” and exclude it. Alternate arm order each row. Pass A starts the measured rows with direct and uses `n_predict=32`. Pass B reverses order and uses 256 for both arms to check the cap difference. Server startup was 5.32 s and 1.23 s respectively, excluded from the table.

| Question | A chat ms | A direct ms | B chat ms | B direct ms |
| --- | ---: | ---: | ---: | ---: |
| Capital of France? | 1777 | 219 | 2275 | 179 |
| What is 17 times 9? | 2474 | 174 | 2361 | 232 |
| What is the largest ocean? | 2405 | 233 | 2641 | 183 |
| Which planet is called the Red Planet? | 2527 | 176 | 2357 | 234 |
| What is the capital of Portugal? | 2264 | 232 | 2596 | 184 |
| What is the chemical symbol for gold? | 3154 | 181 | 3040 | 235 |
| **Median** | **2439.5** | **200** | **2478.5** | **208** |

The equal-cap ratio of medians is 11.9×. Each row is one observation per arm per pass. Prompt cache state, run order and system load can affect timings. This is a latency probe with answer sanity checks. It cannot establish quality parity, tail latency, tokens per second or speech latency.

## Memory and lifecycle

The weights occupy 14.61 GiB on disk. A loaded server observation was about 15.4 GiB resident. Pace budgets 18 GB for this variant. Resident size is a snapshot, not a peak or a measure of total system pressure. Other applications share the same memory.

Selecting Glimmer starts loading installed weights. Launching with Glimmer selected and completing its download while selected also trigger preload. The first question can still arrive before readiness. The server sleeps after 180 idle seconds. Switching away or quitting stops it. A memory warning blocks new work and releases the server once active requests finish. Critical pressure cancels immediately. Normal pressure permits a later request to reload. No background retry loop runs.

## Native verification

Run from the [Pace checkout](https://github.com/HeyPace/pace/tree/ba065ddd8dbde8485c79276ed39428b7c194dcc2) with the verified model and Homebrew server installed. This opt-in test uses the real local server and synthetic questions. It checks action parsing without opening Music.

```sh
TEST_RUNNER_PACE_TEST_GLIMMER=1 bash scripts/test-pace.sh PaceGlimmerTests
```

The native test starts the timer at the planner call, immediately after requesting preload for the first question. It requires one completed text delivery, the expected answer word and the direct route. Classification, audio capture, UI scheduling and speech synthesis are outside this timer. Unlike the streaming probe, these times include readiness checks, the production prompt, full generation and output validation.

| Native direct answer | First run, seconds | Repeat run, seconds | Stop validation run, seconds | Final build, seconds |
| --- | ---: | ---: | ---: | ---: |
| Italy, preload just started | 6.895 | 6.256 | 6.592 | 6.157 |
| France | 0.840 | 0.831 | 0.853 | 0.855 |
| Multiplication | 0.851 | 0.837 | 0.862 | 0.872 |
| Ocean | 1.263 | 1.297 | 1.313 | 1.320 |
| Planet | 0.855 | 0.842 | 0.902 | 0.867 |
| Portugal | 1.016 | 0.912 | 0.923 | 0.916 |
| Gold | 0.840 | 0.862 | 0.857 | 0.881 |
| **Warm median from unrounded times** | **0.853** | **0.852** | 0.882 | 0.877 |

Before this change, the [full planner smoke test](https://github.com/HeyPace/pace/tree/2d3611e) took 12.445 s on the first France question, 2.830 s for the repeat and 29.021 s for the structured Music prompt. Those are separate observations with different prompts and model state. They are not paired baselines for the native table.

The first run exposed a separate reliability problem. A 30.774 s action response was valid JSON but used `args {` instead of `args`. The parser found no executable action. Pace now buffers Glimmer's structured output, checks the envelope and requires an action to yield at least one parsed step. It retries an unusable plan once with explicit key instructions and then reports failure. This check does not replace action authorization or establish that every proposed action is correct.

On the repeat run, the malformed-key fixture was rejected and the real action prompt produced one parsed Music launch in 28.313 s. The application was never launched by the test. The test also invoked the warning and critical handlers on a live child process, checked that warning blocked preload and confirmed that normal pressure permitted a fresh launch. This simulates pressure notifications. It does not exhaust system RAM or prove recovery under actual memory exhaustion.

## Why retry alone was insufficient

A subsequent live run rejected both attempts because the application name was missing from the parsed arguments. The test failed safely with `InvalidPlan`. Adding instructions to a retry could not guarantee the spelling of JSON keys.

[The Glimmer schema change](https://github.com/HeyPace/pace/commit/14bad07b398c68f3a0f80b79be08bf1db8caecfb) disables additional properties at the payload level. The initial allowed fields were `name`, `args`, `calls`, `answer`, `text`, `replacement`, `command` and `target`. Arguments inside `args` stay flexible because each tool has different fields. LM Studio retains its original open payload. The parser and the existing approval checks still decide what can run.

After the schema change, the live action took 29.541 s and produced one parseable Music launch. Review also identified a boundary case in the short answer path. A word stop must name the end-of-turn delimiter. A new role header or end-of-message delimiter could indicate an unfinished turn. Pace rejects both, as well as whitespace-only answers. Critical pressure now surfaces a memory-specific interruption even if normal pressure returns before the cancelled request unwinds.

The stop validation run exposed a further limitation. The direct answers succeeded, but both launch attempts lacked a usable application argument. Closing the outer payload could not constrain an open argument dictionary. Pace rejected both. [The targeted retry](https://github.com/HeyPace/pace/commit/ba065ddd8dbde8485c79276ed39428b7c194dcc2) requires an `App.launch` payload with `args.app` when retrying an invalid single launch. It does not force an action intent. A spoken clarification or refusal remains valid. Other tools keep flexible arguments. The normal schema also accepts the parser’s dictation and edit aliases `body`, `value`, `mode`, `instruction` and `operation`.

## Final verification

The focused suite at `ba065dd` passed 174 tests with no skips. It includes real local inference, a fixture that supplies a malformed launch followed by a correct one, a two-attempt failure test, and simulated memory pressure. The live Music plan took 29.824 s and parsed to one launch without executing it. The final warm median was 0.877 s for complete short answers. The signed app started on the test Mac. Native UI automation was unavailable for the final typed-chat check. The timing table measures the planner in the test host.

**Decision.** Keep direct answers for bounded questions and retain the standard local path elsewhere. Preload only after a user selects the model. Keep the three-minute sleep timer. The slow structured turn remains a separate bottleneck. A broader rollout of direct generation would need paired task-quality checks on ambiguous questions, multi-turn references and action plans, plus measurements from end of speech to first audible response.

## Follow-up — can Pace reach 100×?

The original equal-cap chat median of 2,478.5 ms gives a **24.785 ms first-visible-text target**. This is a server metric. Pace withholds short answers until validation, so complete text matters more for speech. These follow-up measurements used temporary llama.cpp processes on the same Mac. The installed app and model selection stayed unchanged.

### Repeat the original comparison with a smaller model

Use the same six questions in the same order, Italy as warmup, the original short system prompt, temperature zero, streaming chat completions, a 256-token limit, and one slot. Start the timer before the local HTTP request and record first nonblank content and stream completion. Run Liquid, Glimmer, Glimmer, Liquid in separate processes. Glimmer used the original low-effort settings. Liquid used a 2,048-token context, disabled thinking and skipped server warmup. Each row pools twelve warm requests. The prompts were synthetic and no personal data was sent.

| Local server | First text median | Complete median | First complete answer after starting a new process |
| --- | ---: | ---: | ---: |
| Glimmer 1.5 30B, regular chat | 2,585.80 ms | 2,669.67 ms | 3,455 / 3,532 ms |
| Liquid LFM2.5 1.2B Instruct Q4_K_M | 21.69 ms | 26.60 ms | 215 / 200 ms |
| Liquid, 16,384 context and default warmup, separate control | 21.76 ms | 26.87 ms | 242 / 239 ms |

The first pair gives a 119.2× ratio of first-text medians and 100.4× for complete text. Versus the previously reported 208 ms direct Glimmer path, the 21.69 ms result is 9.6×. All six brief answers contained the expected result. This changes the model and serving configuration. It does not establish interchangeable capability. The 16K control used about 1 GiB resident at the end of the run.

With Pace’s actual short-answer instructions, a model identity check, 16,384 context, an 80-token cap and server warmup disabled, Liquid measured **25.12 ms to first text and 61.52 ms to complete** on the same warm set. New-process first answers took **290 and 226 ms**. Startup timers began immediately after spawning the child and included readiness polling. These processes could reuse macOS file caches. The first Liquid run with a different one-sentence prompt took 560 ms. None of these observations measures a reboot, a guaranteed upper bound, a Swift turn or audible speech.

**Quality veto.** In a wider smoke check with the Pace instructions, Liquid twice answered carbon for atomic number eight and repeated a question about Australia's capital. With the short prompt it returned 90 minutes for two and a half hours. [Qwen3 0.6B Q8](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF) was faster still but named the Atlantic as the largest ocean in a sentence-length check. These are counterexamples, not accuracy scores. Keep deterministic arithmetic and action authorization outside the model. Do not use either small model as an unchecked factual fallback.

### Preserve Glimmer and reuse the prompt

Using the production short-answer instructions and the direct channel, compare two processes per configuration in candidate, stock, stock, candidate order. Include the authenticated model check and template call. Time first content over streaming as a diagnostic and drain to completion. Production buffers completed text. Exclude the same Italy warmup and pool the next six questions per process.

| Configuration | First text | Complete | New tokens evaluated per prompt | End-of-run RSS |
| --- | ---: | ---: | ---: | ---: |
| Current flags | 842.5 ms | 915 ms | 228–232 | 15.12 GiB |
| Add `--swa-full --no-warmup` | 144.5 ms | 209.5 ms | 8–14 | 15.64 GiB |

The full sliding-window cache alone also restored prefix reuse. Disabling warmup alone still processed the full prompt. The combination cut median completion time by 4.37× at a cost of about 528 MiB. It did not fix process startup. First answers took 2.14–2.40 s across both configurations with cached files, and the first stock launch of the investigation took 6.55 s.

Two additional trials with `--swa-full` primed the actual template using an empty synthetic question and discarded the generated token. The first real question then completed in 200 and 222 ms **after** 5.60 and 1.88 seconds of background setup. That moves work earlier. The work still has to happen. The three-minute sleep policy can bring it back.

**Recommendation.** Test full sliding-window caching and background prompt preparation on selected Glimmer next. Keep memory-pressure unloading. For a fast cold path, use deterministic answers where available and evaluate the small model for constrained routing with independently verifiable outputs. Keep unknown requests on Glimmer. The [dense Glimmer model](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) and the [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) have separate costs for loading, evaluating the prompt and decoding. Speculative decoding deserves a separate long-answer trial. It cannot remove the initial load.

The [Liquid GGUF](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF) was verified against SHA-256 `b1b3de114215d9507409a662a501a631095a479a419584e8a2ded6304b19b4f5`. The Qwen file was verified against `9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031`. Both were temporary. These are native timing probes. CodeVetter has no performance adapter for the local model server.

## Same-model follow-up — can Glimmer answer before speech ends?

[Experiment 328](https://github.com/PostTrainLLM/posttrainllm/issues/328) keeps the same Glimmer 1.5 30B weights, quantization and Mac. No teacher, smaller model, training, new data or external inference was used. [Pace f3a2f3e](https://github.com/HeyPace/pace/commit/f3a2f3e) primes the prompt using one discarded token. It starts generating text locally after a keyboard voice draft stays unchanged for 120 ms. An unchanged draft can still be incomplete. Only the final route can use an answer and only once, on an exact match within the same capture and server instance. Edited input loses the provisional result.

| Native test observation | Elapsed |
| --- | ---: |
| Start server and prepare shared prompt | 7,175 ms |
| First complete answer after preparation | 236 ms |
| Median of the original six complete warm answers | 284 ms |
| Three synthetic matching drafts, final confirmation to accepted answer | 0.160 / 0.164 / 0.386 ms |
| Same three drafts, initial partial to accepted answer | 470 / 465 / 466 ms |
| Full structured Music plan, no execution | 31.3 s |

The original six warm answers at [ba065dd](https://github.com/HeyPace/pace/commit/ba065dd) took a median 877 ms. These are distinct native runs under different system load. The paired server comparison above isolates cache behavior more closely. The overlap probes simulated a 450 ms lead using France, Portugal and Italy questions. They measured the planner handoff and bypassed the microphone, speech recognition, final intent classification, UI and speech output. The result is conditional on a usable partial. It cannot establish a real hit rate or a general 100× speedup.

On a repeat run at `8375482`, startup preparation took 5,748 ms, the first prepared answer took 234 ms, and the six warm answers took a median 241 ms. The three post-confirmation waits were 0.172, 0.169 and 0.272 ms. The full partial-to-answer intervals were 455, 471 and 465 ms. Both runs used the same synthetic lead.

### Replay the timing assumptions

From the PostTrainLLM root, run the offline report and tests with Python 3. The trace in `docs/research/data/glimmer-overlap-m5pro.txt` contains only timing rows in seconds. The same script accepts a single captured Pace test log. It ignores response text and rejects missing or combined runs.

```sh
python3 scripts/bench/glimmer_overlap.py docs/research/data/glimmer-overlap-m5pro.txt
python3 -m unittest discover -s scripts/bench -p test_glimmer_overlap.py
```

For an exact match, subtract the lead after debounce from the measured generation time and floor the result at zero. A correction earns no credit. Cancellation, queueing and extra GPU work may increase the actual cost of a miss. With a 300 ms lead, only one of six sample durations fits a 25 ms residual budget. At 450 ms, four fit. At 900 ms, all six fit. These are projections excluding handoff overhead, separate from the three measured handoffs above.

In a separate loopback sleep probe we shortened the idle timeout to three **seconds** to reproduce unloading. A fresh request after sleep took 2,265 ms. On the next wake, synthetic preparation took 2,113 ms and the question after it took 301 ms. The two prompts differed. This demonstrates where the waiting happens. The [follow-up policy](https://github.com/HeyPace/pace/commit/8375482) starts preparation on interactive chat open or push-to-talk and keeps the model for 15 idle minutes on Macs with at least 48 GiB, three elsewhere. This supersedes the three-minute recommendation above. The tradeoff is longer residency of roughly 16 GiB, with pressure handling still active.

**Decision.** Keep shared prompt preparation and exact-match overlap for the local preview. Reject a blanket 25 ms claim. A realistic next test needs partial revision frequency, finalization timing, cancellation cost and end-of-speech to first audible word, tracked without storing transcripts. Record hits, misses and cold starts separately. A missed draft must never produce speech, an action or a conversation entry.

### Cancellation and repeatability check

[The cancellation fix](https://github.com/HeyPace/pace/commit/4a145fe) discards previews on ineligible final routes and forwards a malformed completion to the normal fallback without repeating the direct attempt. Rerun the report with `docs/research/data/glimmer-overlap-m5pro-recheck.txt`. Preparation took 6,332 ms, the first answer took 200 ms after preparation and the six warm answers had a median of 208 ms. The three residual waits were 0.541, 0.219 and 0.471 ms, with total times of 472, 463 and 464 ms. The projected 450 ms result changed from four to five of six, even though both runs used the same questions. Do not infer a live hit rate from either trace.

### Choosing the right execution path

[Pace 2d5981b](https://github.com/HeyPace/pace/commit/2d5981b) adds an opt-in Auto mode. Native commands and linked Powers can bypass generation entirely. Simple standalone questions can use Glimmer. Contextual planning stays with the selected Codex CLI under its existing consent policy. A failed Glimmer short answer stays local. Auto does not train or update model weights.

On the same M5 Pro, [this run](data/glimmer-auto-m5pro.txt) took 7.316 s to prepare Glimmer and 206 ms for the first prepared answer. The next six complete answers had a 207 ms median and a 636 ms maximum. Three simulated exact matches with 450 ms of lead time took 0.27–0.44 ms after confirmation. Run the replay command above with `docs/research/data/glimmer-auto-m5pro.txt`. These measurements exercise the local client directly. They do not measure the routing hit rate or end-to-end speech latency.

In a separate full-prompt test on the same build, the first and second France questions took 8.86 s and 2.69 s. Forcing the structured planner to produce an Open Music action took 30.19 s. The action was parsed without launching Music. Pace already recognizes that phrase with its native fast-action parser. This illustrates why a planner-only benchmark cannot predict application latency. A paired evaluation should replay identical requests through the router and each eligible backend, score correct outcomes including abstentions, and report cold, warm and corrected speech separately. Count an unintended off-device turn as a failure regardless of speed.

[The signed preview revision](https://github.com/HeyPace/pace/commit/db1fe4a) passed all 276 selected tests. Its [repeat measurement](data/glimmer-auto-m5pro-final.txt) took 6.077 s for preparation and 194 ms for the first prepared answer. The next six had a median of 196.5 ms. Full structured planning took 28.80 s on the same Music probe. The revision changed card authorization. Treat these differences as run-to-run variation. Both runs miss the cold-start goal.
