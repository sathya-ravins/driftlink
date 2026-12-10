from __future__ import annotations

import pytest

from driftlink import interstitial
from driftlink.store import Link


def test_render_needs_a_drift_notice() -> None:
    with pytest.raises(ValueError, match="drift notice"):
        interstitial.render(Link("abc1234", "https://example.org", "2026-12-10T00:00:00+00:00"))
