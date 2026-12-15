"""Test your requirements against two published Pace sealed V1 results.

Run python3 router-budget.py --accuracy 90 --ms 100
Source: https://posttrainllm.com/evaluate-local-llm#pace-v8
Scores: https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/evals/everyday-benchmark/cohort-v1.json
Pace timing: https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/specialists/pace-intent-router-v8/eval_report.json

Both passes gave consistent answers on the same 63 synthetic cases.
Use exact counts and reported mean warm times. No inference or network.
"""

import argparse
import math

CASES = 63
ROUTERS = (
    ("Pace v8", 36, 3.8020923024132136, 0),
    ("Qwen3 4B 4-bit", 59, 211, 0.5),
)


def main():
    parser = argparse.ArgumentParser(
        description="Compare two sealed V1 routers offline."
    )
    parser.add_argument("--accuracy", type=float, default=90, help="minimum percent")
    parser.add_argument(
        "--ms", type=float, default=250, help="maximum mean warm latency in ms"
    )
    args = parser.parse_args()
    if not 0 <= args.accuracy <= 100 or not math.isfinite(args.ms) or args.ms < 0:
        parser.error("Use an accuracy from 0 to 100 and a finite, nonnegative time.")

    print(f"Target: at least {args.accuracy:g}% accuracy within {args.ms:g} ms")
    print("Comparing measured warm means. Individual requests may take longer.")
    print("Qwen reports whole ms. Assume nearest-ms rounding (±0.5 ms).")
    for name, correct, ms, margin in ROUTERS:
        accuracy = 100 * correct / CASES
        misses = []
        if accuracy < args.accuracy:
            misses.append("accuracy")
        if ms - margin > args.ms:
            misses.append("latency")
        if misses:
            outcome = "Misses " + " and ".join(misses)
        elif args.ms < ms + margin:
            outcome = "Inconclusive at this latency limit due to rounding"
        else:
            outcome = "Passes both"
        print(f"{name}: {correct}/{CASES} ({accuracy:.5f}%), {ms:g} ms. {outcome}.")


if __name__ == "__main__":
    main()
