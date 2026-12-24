"""Replay Glimmer timing traces without transcripts, model weights or network access.

Use seconds as printed by PaceGlimmerTests. Only synthetic timing rows are read.
A lead is the interval between the last partial and the final transcript.
The estimate excludes handoff, cancellation, queueing, classification and speech.
"""

import argparse
import math
import statistics
from pathlib import Path

DEBOUNCE_MS = 120
BUDGET_MS = 25


def residual_ms(generation_ms, lead_ms, *, exact):
    """No credit before debounce or on a correction. A miss can also incur queueing."""
    if not all(math.isfinite(t) and t >= 0 for t in (generation_ms, lead_ms)):
        raise ValueError("timings must be finite and nonnegative")
    overlap = max(0, lead_ms - DEBOUNCE_MS) if exact else 0
    return max(0, generation_ms - overlap)


def read_trace(path):
    prepared, direct, overlap = [], [], []
    with path.open(errors="replace") as rows:
        for row in rows:
            fields = row.split(maxsplit=4)
            if len(fields) < 3 or fields[0] != "Glimmer":
                continue
            if fields[1] not in {"prepared", "direct", "overlap"}:
                continue
            value = float(fields[2]) * 1000
            if not math.isfinite(value) or value < 0:
                raise ValueError("invalid measurement")
            if fields[1] == "prepared":
                prepared.append(value)
            elif fields[1] == "direct":
                direct.append(value)
            else:
                elapsed = float(fields[3]) * 1000
                if not math.isfinite(elapsed) or elapsed < value:
                    raise ValueError("elapsed time cannot be shorter than handoff")
                overlap.append((value, elapsed))
    if (len(prepared), len(direct), len(overlap)) != (1, 7, 3):
        raise ValueError(
            "expected one preparation, seven direct and three overlap rows"
        )
    return prepared[0], direct, overlap


def report(path):
    prepared, direct, overlap = read_trace(path)
    # The first Italy probe is kept separate from the original six-question set.
    warm = direct[1:]
    print(f"Preparation {prepared:.1f} ms, first prepared answer {direct[0]:.1f} ms")
    print(f"Six warm answers, median {statistics.median(warm):.1f} ms")
    for label, samples in zip(("post-final", "partial-to-answer"), zip(*overlap)):
        print(f"Measured {label} (ms)", [round(t, 3) for t in samples])
    print("Projected exact matches, excluding handoff overhead")
    print("lead_ms median_ms worst_ms within_25ms")
    for lead in (0, 120, 200, 300, 450, 600, 900):
        times = [residual_ms(t, lead, exact=True) for t in warm]
        hits = sum(t <= BUDGET_MS for t in times)
        print(
            f"{lead:7} {statistics.median(times):9.1f} {max(times):8.1f} {hits}/{len(warm)}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    report(parser.parse_args().trace)
