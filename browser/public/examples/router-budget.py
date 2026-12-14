"""Test your requirements against two published Pace sealed V1 results.

Run python3 router-budget.py --accuracy 90 --ms 100
Source: https://posttrainllm.com/evaluate-local-llm#pace-v8
Scores: https://github.com/PostTrainLLM/posttrainllm/blob/d620bbfdda8e5a3594260e1952b17d0fd9460836/evals/everyday-benchmark/cohort-v1.json

Both passes gave consistent answers on the same 63 synthetic cases.
Use exact counts and reported mean warm times. No inference or network.
"""

import argparse
import math

CASES = 63
ROUTERS = (
    ("Pace v8", 36, 3.8),
    ("Qwen3 4B 4-bit", 59, 211),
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
    for name, correct, ms in ROUTERS:
        accuracy = 100 * correct / CASES
        misses = []
        if accuracy < args.accuracy:
            misses.append("accuracy")
        if ms > args.ms:
            misses.append("latency")
        outcome = "Misses " + " and ".join(misses) if misses else "Passes both"
        print(f"{name}: {correct}/{CASES} ({accuracy:.1f}%), {ms:g} ms. {outcome}.")


if __name__ == "__main__":
    main()
