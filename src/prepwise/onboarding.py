"""Onboard a business: profile (FR-1), item catalogue (FR-2) and owner link (FR-13).

No personal data is stored: a business is identified by its code, and the owner's
contact details stay in Google Drive sharing and Brevo, never in the database.
"""

from __future__ import annotations

import csv
import datetime as dt
import secrets
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode

import psycopg
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from prepwise.costs import ItemEconomics
from prepwise.db import hash_token

BusinessType = Literal["bakery", "cafe", "sweet_shop", "cloud_kitchen"]
ITEM_COLUMNS = (
    "name",
    "unit_price",
    "unit_cost",
    "salvage_value",
    "batch_size",
    "shelf_life_days",
    "min_display_qty",
)
TOKEN_BYTES = 24  # 32 URL-safe characters, ~192 bits


class BusinessIn(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    code: str = Field(pattern=r"^[A-Za-z0-9-]{2,40}$")
    type: BusinessType
    city: str = Field(min_length=1, max_length=60)
    timezone: str = "Asia/Kolkata"
    open_time: dt.time
    close_time: dt.time
    is_demo: bool = False
    is_synthetic: bool = False  # simulated owner (D1); never served by the real nightly run

    @model_validator(mode="after")
    def _hours(self) -> BusinessIn:
        if self.open_time >= self.close_time:
            raise ValueError("closing time must be after opening time")
        if self.is_demo and self.is_synthetic:
            raise ValueError("a business can't be both demo and synthetic")
        return self


class ItemIn(ItemEconomics):
    """An item row: money rules come from ItemEconomics (same as the database checks)."""

    name: str = Field(min_length=1, max_length=60)
    shelf_life_days: int = Field(default=1, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _blank_is_default(cls, data: object) -> object:
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if not (isinstance(v, str) and not v.strip())}
        return data


@dataclass(frozen=True)
class RowError:
    line: int
    name: str
    message: str


def parse_items_csv(path: Path) -> tuple[list[ItemIn], list[RowError]]:
    """Read an item catalogue. Valid rows are returned; invalid ones are listed with reasons."""
    items: list[ItemIn] = []
    errors: list[RowError] = []
    seen: set[str] = set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = {"name", "unit_price", "unit_cost"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"items CSV is missing columns: {', '.join(sorted(missing))}")
        for line, row in enumerate(reader, start=2):
            data = {k: row.get(k) for k in ITEM_COLUMNS if row.get(k) is not None}
            name = (row.get("name") or "").strip()
            try:
                item = ItemIn.model_validate(data)
            except ValidationError as exc:
                reason = "; ".join(
                    ".".join(str(p) for p in e["loc"])
                    + ": " * bool(e["loc"])
                    + e["msg"].removeprefix("Value error, ")
                    for e in exc.errors()
                )
                errors.append(RowError(line, name, reason))
                continue
            if item.name.lower() in seen:
                errors.append(RowError(line, name, "duplicate item name"))
                continue
            seen.add(item.name.lower())
            items.append(item)
    return items, errors


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def owner_link(app_url: str, token: str) -> str:
    return f"{app_url.rstrip('/')}/?{urlencode({'b': token})}"


def create_business(conn: psycopg.Connection, business: BusinessIn) -> tuple[uuid.UUID, str]:
    """Insert a business in 'onboarding' status. Returns its id and the one-time owner token."""
    token = new_token()
    with conn.transaction():
        row = conn.execute(
            """insert into businesses (code, type, city, timezone, open_time, close_time,
                                       owner_link_token_hash, status, is_demo, is_synthetic)
               values (%s, %s, %s, %s, %s, %s, %s, 'onboarding', %s, %s)
               returning id""",
            (
                business.code,
                business.type,
                business.city,
                business.timezone,
                business.open_time,
                business.close_time,
                hash_token(token),
                business.is_demo,
                business.is_synthetic,
            ),
        ).fetchone()
    if row is None:  # pragma: no cover - insert ... returning always yields a row
        raise RuntimeError("insert returned no id")
    return row[0], token


def business_id(conn: psycopg.Connection, code: str) -> uuid.UUID:
    row = conn.execute("select id from businesses where code = %s", (code,)).fetchone()
    if row is None:
        raise LookupError(f"no business with code {code!r}")
    return row[0]


def upsert_items(conn: psycopg.Connection, business: uuid.UUID, items: list[ItemIn]) -> int:
    """Insert new items and update existing ones (matched by name). Returns rows written."""
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """insert into items (business_id, name, unit_price, unit_cost, salvage_value,
                                  batch_size, shelf_life_days, min_display_qty)
               values (%s, %s, %s, %s, %s, %s, %s, %s)
               on conflict (business_id, name) do update set
                   unit_price = excluded.unit_price,
                   unit_cost = excluded.unit_cost,
                   salvage_value = excluded.salvage_value,
                   batch_size = excluded.batch_size,
                   shelf_life_days = excluded.shelf_life_days,
                   min_display_qty = excluded.min_display_qty,
                   active = true""",
            [
                (
                    business,
                    i.name,
                    i.unit_price,
                    i.unit_cost,
                    i.salvage_value,
                    i.batch_size,
                    i.shelf_life_days,
                    i.min_display_qty,
                )
                for i in items
            ],
        )
    return len(items)


def rotate_token(conn: psycopg.Connection, code: str) -> str:
    """Replace the owner token; the old link stops working immediately (TC-21.2)."""
    token = new_token()
    with conn.transaction():
        updated = conn.execute(
            "update businesses set owner_link_token_hash = %s where code = %s",
            (hash_token(token), code),
        ).rowcount
    if updated != 1:
        raise LookupError(f"no business with code {code!r}")
    return token


def active_items(conn: psycopg.Connection, business: uuid.UUID) -> list[str]:
    rows = conn.execute(
        "select name from items where business_id = %s and active order by name", (business,)
    ).fetchall()
    return [r[0] for r in rows]
