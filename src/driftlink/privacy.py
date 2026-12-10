"""Differentially private counts.

Each published hourly count gets noise from the discrete Laplace (two-sided
geometric) distribution. One click changes a count by at most 1, so noise with
scale 1/epsilon gives epsilon-differential privacy per click: the published
number looks almost the same whether or not any one click happened.

Integer noise avoids the floating-point weakness of textbook Laplace sampling,
where the low bits of a noisy float can reveal the true value (Mironov, 2012).
"""

from __future__ import annotations

import math
import random

# SystemRandom reads the OS entropy pool; a seeded PRNG would let anyone who
# recovers the seed subtract the noise again.
_system_random = random.SystemRandom()


def _geometric(failure_probability: float, rng: random.Random) -> int:
    """Failures before the first success, success probability 1 - failure_probability."""
    uniform = 1.0 - rng.random()  # in (0, 1], so the log is finite
    return math.floor(math.log(uniform) / math.log(failure_probability))


def discrete_laplace(epsilon: float, rng: random.Random = _system_random) -> int:
    """Sample noise with P(k) proportional to exp(-epsilon * |k|)."""
    if epsilon <= 0:
        raise ValueError("epsilon must be positive")
    # The difference of two independent geometric variables is two-sided geometric.
    failure_probability = math.exp(-epsilon)
    return _geometric(failure_probability, rng) - _geometric(failure_probability, rng)


def noisy_count(true_count: int, epsilon: float, rng: random.Random = _system_random) -> int:
    # Clamping is post-processing, so it costs no privacy. It does bias small
    # counts upwards, which the dashboard states next to the numbers.
    return max(0, true_count + discrete_laplace(epsilon, rng))
