# Drift threshold measurement

Run on 2026-12-10 with `uv run python tools/measure_drift_threshold.py` (seeded, so
the numbers repeat). Pages are random words from a 3,000-word vocabulary; an edit
replaces the given share of words at random positions. 30 trials per row. Distances
are Hamming distances between 64-bit SimHash fingerprints of 3-word shingles.

| page words | words replaced | mean bits | min | max |
|---:|---:|---:|---:|---:|
| 60 | 1% | 6.2 | 2 | 10 |
| 60 | 5% | 11.5 | 6 | 16 |
| 60 | 10% | 17.0 | 10 | 25 |
| 60 | 25% | 23.1 | 14 | 31 |
| 60 | 50% | 29.7 | 22 | 40 |
| 60 | unrelated page | 31.1 | 25 | 37 |
| 400 | 1% | 5.4 | 1 | 9 |
| 400 | 5% | 11.4 | 5 | 17 |
| 400 | 10% | 15.9 | 11 | 22 |
| 400 | 25% | 22.4 | 13 | 30 |
| 400 | 50% | 29.0 | 18 | 38 |
| 400 | unrelated page | 31.7 | 24 | 40 |
| 2000 | 1% | 4.8 | 1 | 9 |
| 2000 | 5% | 10.9 | 5 | 15 |
| 2000 | 10% | 15.2 | 9 | 22 |
| 2000 | 25% | 23.5 | 12 | 31 |
| 2000 | 50% | 29.6 | 23 | 36 |
| 2000 | unrelated page | 31.5 | 24 | 43 |

## Choice

The default threshold is 18 bits (`DRIFT_THRESHOLD_BITS`). In these runs no 5% edit
reached 18 bits (max 17), and the average 25% edit was past it (means 22 to 24,
though single trials went as low as 12). So typo fixes and
a changed date line pass, and a substantially rewritten page is flagged.

## Limits of this measurement

- Random words are not real pages. Real pages repeat phrases (navigation, footers),
  which makes shingles less independent; the next step is a sample of real pages
  fetched twice a week apart.
- Replacing words at random spreads the change across the page. A real edit that
  rewrites one section of a long page changes fewer shingles than the same share
  scattered, so it scores lower.
