"""Censored demand: when an item sells out, sales understate demand.

We scale sales up by how much of a normal day's sales usually happen *after* the
sold-out time. ``IntradayProfile`` holds the cumulative share of daily sales by
time of day: F(t). If an item sold out at time t, unconstrained demand ≈ sold / F(t).
The scale-up is capped (default 3×) so a very early sell-out can't produce absurd numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]

DEFAULT_MAX_SCALE = 3.0


@dataclass(frozen=True)
class IntradayProfile:
    """Cumulative share of a day's sales by minute of day (piecewise linear).

    ``minutes`` must be increasing; ``cumulative_share`` must be non-decreasing, start
    at 0 and end at 1.
    """

    minutes: FloatArray
    cumulative_share: FloatArray

    def __post_init__(self) -> None:
        if len(self.minutes) != len(self.cumulative_share) or len(self.minutes) < 2:
            raise ValueError("profile needs >= 2 points of equal length")
        if np.any(np.diff(self.minutes) <= 0):
            raise ValueError("minutes must be strictly increasing")
        share = self.cumulative_share
        rises = np.all(np.diff(share) >= 0)
        if not rises or not np.isclose(share[0], 0) or not np.isclose(share[-1], 1):
            raise ValueError("cumulative_share must rise from 0 to 1")

    def share_by(self, minute_of_day: npt.ArrayLike) -> FloatArray:
        """F(t): share of a normal day's sales made by this time (0 before open, 1 after close)."""
        t = np.asarray(minute_of_day, dtype=float)
        return np.interp(t, self.minutes, self.cumulative_share, left=0.0, right=1.0)


def linear_profile(open_minute: int, close_minute: int) -> IntradayProfile:
    """Default when a business has no intraday data: sales spread evenly over opening hours."""
    if close_minute <= open_minute:
        raise ValueError("close must be after open")
    return IntradayProfile(
        minutes=np.array([open_minute, close_minute], dtype=float),
        cumulative_share=np.array([0.0, 1.0]),
    )


def profile_from_sales(
    minute_of_day: npt.ArrayLike, quantity: npt.ArrayLike, slot_minutes: int = 30
) -> IntradayProfile:
    """Build a profile from individual sales (time + quantity), bucketed into slots."""
    minutes = np.asarray(minute_of_day, dtype=float)
    qty = np.clip(np.asarray(quantity, dtype=float), 0, None)
    if minutes.size == 0 or qty.sum() <= 0:
        raise ValueError("need some positive sales to build a profile")
    start = np.floor(minutes.min() / slot_minutes) * slot_minutes
    end = (np.floor(minutes.max() / slot_minutes) + 1) * slot_minutes
    edges = np.arange(start, end + slot_minutes, slot_minutes)
    per_slot, _ = np.histogram(minutes, bins=edges, weights=qty)
    cumulative = np.concatenate([[0.0], np.cumsum(per_slot) / per_slot.sum()])
    return IntradayProfile(minutes=edges.astype(float), cumulative_share=cumulative)


def estimate_demand(
    sold: npt.ArrayLike,
    sold_out_minute: npt.ArrayLike,
    profile: IntradayProfile,
    max_scale: float = DEFAULT_MAX_SCALE,
) -> FloatArray:
    """Unconstrained demand estimate. ``sold_out_minute`` is NaN when the item did not sell out."""
    if max_scale < 1:
        raise ValueError("max_scale must be >= 1")
    sold_a = np.asarray(sold, dtype=float)
    t = np.asarray(sold_out_minute, dtype=float)
    share = np.clip(profile.share_by(np.nan_to_num(t, nan=1e9)), 1.0 / max_scale, 1.0)
    return np.where(np.isnan(t), sold_a, sold_a / share)
