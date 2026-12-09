"""Pre-registered switchback calendar (FR-10, US-15).

Each business is its own control. Over ``weeks`` whole weeks from ``start``, every
weekday gets an equal share of treatment and control days (an odd number of weeks gives
one weekday-slot a random extra), chosen with a fixed seed so the plan can be published
before it starts and regenerated exactly. ``block_id`` is the week number (1, 2, ...).

Treatment: the owner uses Prepwise's numbers. Control: the owner preps as usual and
Prepwise's number is still computed and stored, but hidden (blinding, D3).
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Literal

import numpy as np
import psycopg

Arm = Literal["control", "treatment"]


@dataclass(frozen=True)
class Assignment:
    date: dt.date
    arm: Arm
    block_id: int


def plan_calendar(start: dt.date, weeks: int, seed: int) -> list[Assignment]:
    if weeks < 2:
        raise ValueError("need at least 2 weeks so every weekday sees both arms")
    rng = np.random.default_rng(seed)
    plan: list[Assignment] = []
    for weekday in range(7):
        n_treat = weeks // 2 + (int(rng.integers(0, 2)) if weeks % 2 else 0)
        treated = set(rng.choice(weeks, size=n_treat, replace=False).tolist())
        for week in range(weeks):
            day = start + dt.timedelta(days=7 * week + weekday)
            arm: Arm = "treatment" if week in treated else "control"
            plan.append(Assignment(day, arm, week + 1))
    return sorted(plan, key=lambda a: a.date)


def save_calendar(
    conn: psycopg.Connection, business: uuid.UUID, plan: list[Assignment], today: dt.date
) -> int:
    """Store the plan for days after ``today``. Started days are never changed (TC-15.2)."""
    future = [a for a in plan if a.date > today]
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """insert into experiment_assignments (business_id, date, arm, block_id)
               values (%s, %s, %s, %s)
               on conflict (business_id, date) do update
                   set arm = excluded.arm, block_id = excluded.block_id
                   where (experiment_assignments.arm, experiment_assignments.block_id)
                         is distinct from (excluded.arm, excluded.block_id)""",
            [(business, a.date, a.arm, a.block_id) for a in future],
        )
    return len(future)
