"""Uncertainty and model choice for backtest results."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

import numpy as np
import numpy.typing as npt
import pandas as pd

TIE_TOLERANCE = 0.01  # within 1% of the best ₹ lost counts as a tie → simpler method wins


class Interval(NamedTuple):
    mean: float
    low: float
    high: float


def bootstrap_mean_diff(
    a: npt.ArrayLike,
    b: npt.ArrayLike,
    n_boot: int = 2000,
    level: float = 0.90,
    rng: np.random.Generator | None = None,
) -> Interval:
    """Mean of (a − b) over paired days with a percentile bootstrap CI (resampling days)."""
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    diff = diff[~np.isnan(diff)]
    if diff.size == 0:
        raise ValueError("no paired values")
    generator = rng or np.random.default_rng()
    idx = generator.integers(0, diff.size, size=(n_boot, diff.size))
    means = diff[idx].mean(axis=1)
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(means, [tail, 100 - tail])
    return Interval(float(diff.mean()), float(low), float(high))


def choose_method(money_lost: pd.Series, simplest_first: Sequence[str]) -> str:
    """Lowest ₹ lost wins; anything within ``TIE_TOLERANCE`` of the best is a tie,
    and ties go to the method listed first (the simplest)."""
    best = money_lost.min()
    for method in simplest_first:
        if method in money_lost.index and money_lost[method] <= best * (1 + TIE_TOLERANCE):
            return method
    raise ValueError("no method to choose from")
