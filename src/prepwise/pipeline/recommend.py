"""Tomorrow's quantity and its one-line reason (FR-8, FR-9, US-7, US-10).

Quantity: the critical-ratio quantile of demand, rounded to whole batches and never
below the display minimum. An active item never gets 0 (TC-10.2): the floor is at least
one batch. Owners pause an item by marking it inactive, which removes it from the list.

Reasons are rule-based and at most 60 characters. They describe the history the number
came from; they never claim the model did something it didn't (e.g. the forecast does
not use holidays, so a festival only gets a "check" reminder).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import pandas as pd

from prepwise.newsvendor import round_to_batch
from prepwise.pipeline.forecast import ItemForecast

MAX_REASON = 60
WEEKDAY_EFFECT_MIN = 0.2  # mention the weekday only if it differs by >= 20%
SELL_OUT_MENTION = 2  # "sold out N times last week" from this many


@dataclass(frozen=True)
class ItemFacts:
    """What the reason rules may look at for one item, all before the target date."""

    demand: pd.Series  # estimated demand indexed by date (closed/missing days absent)
    sell_outs_last_7: int


def quantity(forecast: ItemForecast, batch_size: int, min_display_qty: int) -> int:
    raw = forecast.quantile if forecast.quantile is not None else 0.0
    floor = max(min_display_qty, 1)
    return int(round_to_batch([raw], batch_size, floor)[0])


def _fit(text: str) -> str:
    return text if len(text) <= MAX_REASON else text[: MAX_REASON - 1].rstrip() + "…"


def weekday_effect(demand: pd.Series, target: dt.date, weeks: int = 8) -> float | None:
    """Target weekday's mean demand vs all days, over the last ``weeks`` weeks (needs 3+)."""
    if demand.empty:
        return None
    index = pd.to_datetime(demand.index)
    recent = demand[index >= pd.Timestamp(target - dt.timedelta(weeks=weeks))]
    recent_index = pd.to_datetime(recent.index)
    same_day = recent[recent_index.dayofweek == target.weekday()]
    overall = recent.mean()
    if len(same_day) < 3 or not overall > 0:
        return None
    return float(same_day.mean() / overall - 1.0)


def reason(forecast: ItemForecast, facts: ItemFacts, target: dt.date, holiday: str | None) -> str:
    weekday = f"{target:%A}"
    if forecast.point is None:
        return "New item: no sales yet, showing the minimum"
    if forecast.is_new:
        return _fit(f"New item ({forecast.history_days} days): using last {weekday}")
    if facts.sell_outs_last_7 >= SELL_OUT_MENTION:
        return f"Sold out {facts.sell_outs_last_7} times last week"
    if holiday:
        return _fit(f"{holiday}: check if you need extra")
    effect = weekday_effect(facts.demand, target)
    if effect is not None and abs(effect) >= WEEKDAY_EFFECT_MIN:
        pct = round(effect * 10) * 10  # nearest 10%
        sign = "+" if pct > 0 else "−"
        return f"{weekday}: usually {sign}{abs(pct)}%"
    return f"Based on your recent {weekday}s"
