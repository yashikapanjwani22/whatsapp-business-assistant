"""Turn a demand quantile into a quantity an owner would actually prepare.

The newsvendor-optimal quantity is the critical-ratio quantile of tomorrow's demand
(see ``costs.critical_ratio``). This module only rounds it: to whole batches/trays,
never below the minimum display quantity, never negative.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

IntArray = npt.NDArray[np.int64]


def round_to_batch(
    quantity: npt.ArrayLike,
    batch_size: npt.ArrayLike = 1,
    min_display_qty: npt.ArrayLike = 0,
) -> IntArray:
    """Round to the nearest whole batch (halves round up), then apply the display minimum.

    The display minimum itself is rounded *up* to whole batches: if a tray holds 12 and
    the owner wants at least 5 on show, one full tray (12) is made.
    Missing quantities (NaN) are treated as 0 before the display minimum is applied.
    """
    qty = np.nan_to_num(np.asarray(quantity, dtype=float), nan=0.0)
    batch = np.asarray(batch_size, dtype=float)
    min_qty = np.asarray(min_display_qty, dtype=float)
    if np.any(batch < 1):
        raise ValueError("batch_size must be >= 1")

    batches = np.floor(np.maximum(qty, 0.0) / batch + 0.5)
    rounded = batches * batch
    floor_qty = np.ceil(min_qty / batch) * batch
    return np.maximum(rounded, floor_qty).astype(np.int64)
