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

Run from the [Pace checkout](https://github.com/HeyPace/pace/tree/b3551f188a368e25eeed52bc0555193419534c5c) with the verified model and Homebrew server installed. This opt-in test uses the real local server and synthetic questions. It checks action parsing without opening Music.

```sh
TEST_RUNNER_PACE_TEST_GLIMMER=1 bash scripts/test-pace.sh PaceGlimmerTests
```

The native test starts the timer at the planner call, immediately after requesting preload for the first question. It requires one completed text delivery, the expected answer word and the direct route. Classification, audio capture, UI scheduling and speech synthesis are outside this timer. Unlike the streaming probe, these times include readiness checks, the production prompt, full generation and output validation.

| Native direct answer | First run, seconds | Repeat run, seconds |
| --- | ---: | ---: |
| Italy, preload just started | 6.895 | 6.256 |
| France | 0.840 | 0.831 |
| Multiplication | 0.851 | 0.837 |
| Ocean | 1.263 | 1.297 |
| Planet | 0.855 | 0.842 |
| Portugal | 1.016 | 0.912 |
| Gold | 0.840 | 0.862 |
| **Warm median from unrounded times** | **0.853** | **0.852** |

Before this change, the [full planner smoke test](https://github.com/HeyPace/pace/tree/2d3611e) took 12.445 s on the first France question, 2.830 s for the repeat and 29.021 s for the structured Music prompt. Those are separate observations with different prompts and model state. They are not paired baselines for the native table.

The first run exposed a separate reliability problem. A 30.774 s action response was valid JSON but used `args {` instead of `args`. The parser found no executable action. Pace now buffers Glimmer's structured output, checks the envelope and requires an action to yield at least one parsed step. It retries an unusable plan once with explicit key instructions and then reports failure. This check does not replace action authorization or establish that every proposed action is correct.

On the repeat run, the malformed-key fixture was rejected and the real action prompt produced one parsed Music launch in 28.313 s. The application was never launched by the test. The test also invoked the warning and critical handlers on a live child process, checked that warning blocked preload and confirmed that normal pressure permitted a fresh launch. This simulates pressure notifications. It does not exhaust system RAM or prove recovery under actual memory exhaustion.

**Decision.** Keep direct answers for bounded questions and retain the standard local path elsewhere. Preload only after a user selects the model. Keep the three-minute sleep timer. The slow structured turn remains a separate bottleneck. A broader rollout of direct generation would need paired task-quality checks on ambiguous questions, multi-turn references and action plans, plus measurements from end of speech to first audible response.
