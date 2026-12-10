from __future__ import annotations

import math
import random
from collections import Counter

import pytest

from driftlink.privacy import discrete_laplace, noisy_count


def test_noise_is_centred_on_zero_and_symmetric() -> None:
    rng = random.Random(7)
    samples = [discrete_laplace(1.0, rng) for _ in range(20_000)]

    assert abs(sum(samples) / len(samples)) < 0.05
    counts = Counter(samples)
    for k in (1, 2, 3):
        assert counts[k] == pytest.approx(counts[-k], rel=0.1)


@pytest.mark.parametrize("epsilon", [0.5, 1.0, 2.0])
def test_noise_variance_matches_the_distribution(epsilon: float) -> None:
    # The two-sided geometric with parameter a = exp(-epsilon) has variance
    # 2a / (1 - a)^2; a sampler with the wrong scale fails this.
    rng = random.Random(11)
    samples = [discrete_laplace(epsilon, rng) for _ in range(40_000)]
    mean = sum(samples) / len(samples)
    variance = sum((s - mean) ** 2 for s in samples) / len(samples)
    a = math.exp(-epsilon)

    assert variance == pytest.approx(2 * a / (1 - a) ** 2, rel=0.08)


def test_probability_ratio_of_neighbouring_counts_is_bounded_by_epsilon() -> None:
    # The privacy promise: P(noise = k) / P(noise = k + 1) <= e^epsilon.
    epsilon = 1.0
    rng = random.Random(3)
    counts = Counter(discrete_laplace(epsilon, rng) for _ in range(100_000))
    for k in range(0, 3):
        assert counts[k] / counts[k + 1] == pytest.approx(math.exp(epsilon), rel=0.1)


def test_noisy_counts_are_never_negative() -> None:
    rng = random.Random(5)
    assert min(noisy_count(0, 0.1, rng) for _ in range(2_000)) == 0


def test_non_positive_epsilon_is_rejected() -> None:
    with pytest.raises(ValueError, match="positive"):
        discrete_laplace(0)
