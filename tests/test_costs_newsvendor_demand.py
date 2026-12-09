import numpy as np
import pytest
from pydantic import ValidationError

from prepwise.costs import ItemEconomics, critical_ratio, money_lost
from prepwise.demand import (
    IntradayProfile,
    estimate_demand,
    linear_profile,
    profile_from_sales,
)
from prepwise.newsvendor import round_to_batch

# ---------- costs ----------


def test_money_lost_splits_waste_and_lost_sales() -> None:
    loss = money_lost(
        made=[10, 5, 7], demand=[6, 8, 7], unit_price=20, unit_cost=8, salvage_value=2
    )
    np.testing.assert_allclose(loss.waste_units, [4, 0, 0])
    np.testing.assert_allclose(loss.lost_units, [0, 3, 0])
    np.testing.assert_allclose(loss.waste_money, [24, 0, 0])  # 4 × (8 − 2)
    np.testing.assert_allclose(loss.lost_sales_money, [0, 36, 0])  # 3 × (20 − 8)
    np.testing.assert_allclose(loss.total_money, [24, 36, 0])


def test_critical_ratio() -> None:
    # Cu = 12, Co = 6 → 12/18
    assert critical_ratio(20, 8, 2) == pytest.approx(2 / 3)
    econ = ItemEconomics(unit_price=20, unit_cost=8, salvage_value=2)
    assert econ.underage_cost == 12
    assert econ.overage_cost == 6
    assert econ.critical_ratio == pytest.approx(2 / 3)


@pytest.mark.parametrize(
    ("price", "cost", "salvage"),
    [(10, 10, 0), (10, 12, 0), (10, 5, 6)],
)
def test_item_economics_rejects_bad_ordering(price: float, cost: float, salvage: float) -> None:
    with pytest.raises(ValidationError):
        ItemEconomics(unit_price=price, unit_cost=cost, salvage_value=salvage)


# ---------- newsvendor rounding ----------


def test_round_to_whole_units_and_never_negative() -> None:
    np.testing.assert_array_equal(round_to_batch([2.4, 2.5, -3, np.nan]), [2, 3, 0, 0])


def test_round_to_trays() -> None:
    # tray of 12: 17 → 12 (1.42 trays), 18 → 24 (1.5 trays rounds up)
    np.testing.assert_array_equal(round_to_batch([17, 18, 0], batch_size=12), [12, 24, 0])


def test_min_display_rounds_up_to_a_whole_tray() -> None:
    np.testing.assert_array_equal(
        round_to_batch([0, 3, 30], batch_size=12, min_display_qty=5), [12, 12, 36]
    )


def test_batch_size_must_be_positive() -> None:
    with pytest.raises(ValueError, match="batch_size"):
        round_to_batch([5], batch_size=0)


# ---------- censored demand ----------


def test_no_sell_out_means_demand_equals_sales() -> None:
    profile = linear_profile(8 * 60, 20 * 60)
    out = estimate_demand([10, 4], [np.nan, np.nan], profile)
    np.testing.assert_allclose(out, [10, 4])


def test_sell_out_halfway_doubles_demand_on_linear_day() -> None:
    profile = linear_profile(8 * 60, 20 * 60)  # 08:00–20:00
    out = estimate_demand([30], [14 * 60], profile)  # sold out at 14:00 = 50% of the day
    np.testing.assert_allclose(out, [60])


def test_scale_is_capped() -> None:
    profile = linear_profile(8 * 60, 20 * 60)
    # sold out 1 minute after opening → share ~0.0014, capped at 3×
    out = estimate_demand([10], [8 * 60 + 1], profile, max_scale=3)
    np.testing.assert_allclose(out, [30])


def test_sell_out_after_close_is_not_scaled() -> None:
    profile = linear_profile(8 * 60, 20 * 60)
    np.testing.assert_allclose(estimate_demand([10], [21 * 60], profile), [10])


def test_profile_from_sales_follows_the_data() -> None:
    # 75% of units sold in the morning slot
    profile = profile_from_sales([8 * 60 + 5, 8 * 60 + 10, 12 * 60], [2, 1, 1], slot_minutes=60)
    assert profile.share_by(9 * 60) == pytest.approx(0.75)
    assert profile.share_by(13 * 60) == pytest.approx(1.0)
    assert profile.share_by(7 * 60) == 0.0


def test_profile_validation() -> None:
    with pytest.raises(ValueError):
        IntradayProfile(np.array([1.0, 1.0]), np.array([0.0, 1.0]))
    with pytest.raises(ValueError):
        IntradayProfile(np.array([1.0, 2.0]), np.array([0.0, 0.8]))
    with pytest.raises(ValueError):
        IntradayProfile(np.array([1.0]), np.array([0.0]))
    with pytest.raises(ValueError):
        linear_profile(10, 5)
    with pytest.raises(ValueError):
        profile_from_sales([], [])
    with pytest.raises(ValueError):
        estimate_demand([1], [1], linear_profile(0, 10), max_scale=0.5)
