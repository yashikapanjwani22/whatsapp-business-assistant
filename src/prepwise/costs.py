"""Item economics and the money metric (₹ lost). The single home of these business rules.

₹ lost for one item-day = waste units × (unit cost − salvage value)
                        + lost-sales units × (unit price − unit cost)

Waste is what was made but not demanded; lost sales is demand that could not be served.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, ConfigDict, Field, model_validator

FloatArray = npt.NDArray[np.float64]
ArrayLike = npt.ArrayLike


class ItemEconomics(BaseModel):
    """Per-unit money facts for one item, validated."""

    model_config = ConfigDict(frozen=True)

    unit_price: float = Field(gt=0)
    unit_cost: float = Field(ge=0)
    salvage_value: float = Field(default=0.0, ge=0)
    batch_size: int = Field(default=1, ge=1)
    min_display_qty: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _ordering(self) -> ItemEconomics:
        if not self.salvage_value <= self.unit_cost < self.unit_price:
            raise ValueError("need salvage_value <= unit_cost < unit_price")
        return self

    @property
    def underage_cost(self) -> float:
        """Cu: margin lost on each unit of unmet demand."""
        return self.unit_price - self.unit_cost

    @property
    def overage_cost(self) -> float:
        """Co: money lost on each unit made but not sold."""
        return self.unit_cost - self.salvage_value

    @property
    def critical_ratio(self) -> float:
        return float(critical_ratio(self.unit_price, self.unit_cost, self.salvage_value))


def critical_ratio(
    unit_price: ArrayLike, unit_cost: ArrayLike, salvage_value: ArrayLike
) -> FloatArray:
    """Newsvendor critical ratio Cu / (Cu + Co) = (price − cost) / (price − salvage)."""
    price = np.asarray(unit_price, dtype=float)
    cost = np.asarray(unit_cost, dtype=float)
    salvage = np.asarray(salvage_value, dtype=float)
    return (price - cost) / (price - salvage)


class Loss(NamedTuple):
    waste_units: FloatArray
    lost_units: FloatArray
    waste_money: FloatArray
    lost_sales_money: FloatArray
    total_money: FloatArray


def money_lost(
    made: ArrayLike,
    demand: ArrayLike,
    unit_price: ArrayLike,
    unit_cost: ArrayLike,
    salvage_value: ArrayLike = 0.0,
) -> Loss:
    """Vectorised ₹ lost, split into waste and lost sales."""
    made_a = np.asarray(made, dtype=float)
    demand_a = np.asarray(demand, dtype=float)
    price = np.asarray(unit_price, dtype=float)
    cost = np.asarray(unit_cost, dtype=float)
    salvage = np.asarray(salvage_value, dtype=float)

    waste_units = np.maximum(made_a - demand_a, 0.0)
    lost_units = np.maximum(demand_a - made_a, 0.0)
    waste_money = waste_units * (cost - salvage)
    lost_money = lost_units * (price - cost)
    return Loss(waste_units, lost_units, waste_money, lost_money, waste_money + lost_money)
