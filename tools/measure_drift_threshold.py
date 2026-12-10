"""Measure SimHash distances for synthetic edits, to choose the drift threshold.

Builds random pages from a 3,000-word vocabulary, replaces a share of their words,
and prints the Hamming distance between the original and edited fingerprints.
Run: uv run python tools/measure_drift_threshold.py
"""

from __future__ import annotations

import random
import statistics

from driftlink.fingerprint import hamming_distance, simhash

VOCABULARY = [f"w{i}" for i in range(3000)]
TRIALS = 30


def main() -> None:
    rng = random.Random(1)
    print("| page words | words replaced | mean bits | min | max |")
    print("|---:|---:|---:|---:|---:|")
    for length in (60, 400, 2000):
        words = [rng.choice(VOCABULARY) for _ in range(length)]
        base = simhash(" ".join(words))
        for share in (0.01, 0.05, 0.10, 0.25, 0.50):
            distances = []
            for _ in range(TRIALS):
                edited = words[:]
                for index in rng.sample(range(length), max(1, int(length * share))):
                    edited[index] = rng.choice(VOCABULARY)
                distances.append(hamming_distance(base, simhash(" ".join(edited))))
            print(
                f"| {length} | {share:.0%} | {statistics.mean(distances):.1f} "
                f"| {min(distances)} | {max(distances)} |"
            )
        unrelated = [
            hamming_distance(
                simhash(" ".join(rng.choices(VOCABULARY, k=length))),
                simhash(" ".join(rng.choices(VOCABULARY, k=length))),
            )
            for _ in range(TRIALS)
        ]
        print(
            f"| {length} | unrelated page | {statistics.mean(unrelated):.1f} "
            f"| {min(unrelated)} | {max(unrelated)} |"
        )


if __name__ == "__main__":
    main()
