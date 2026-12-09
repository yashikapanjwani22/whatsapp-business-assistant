"""Stage 7 units without a database: admin sign-in, override write-back, owner forms,
and the simulated demo owner. All inputs here are generated test input."""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import pytest
import requests
from pydantic import SecretStr, ValidationError

from prepwise import demo
from prepwise.pipeline.sheet_log import SERIAL_EPOCH
from prepwise.pipeline.writeback import RecLine, override_update, writeback_updates
from prepwise.views.auth import AuthError, sign_in
from prepwise.views.owner import FeedbackIn, OverrideIn

TARGET = dt.date(2026, 12, 10)
ADMIN = "admin@example.com"
KEY = SecretStr("anon-test-key")
PASSWORD = SecretStr("test-password")


class FakeResponse:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> dict[str, Any]:
        return self._body


class FakePost:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.reply: FakeResponse | Exception = FakeResponse(200, {"user": {"email": ADMIN}})

    def __call__(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append({"url": url, **kwargs})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def post(monkeypatch: pytest.MonkeyPatch) -> FakePost:
    fake = FakePost()
    monkeypatch.setattr(requests, "post", fake)
    return fake


# ── admin sign-in (TC-18.1) ──────────────────────────────────────────────────────────


def test_sign_in_accepts_the_admin(post: FakePost) -> None:
    email = sign_in("https://x.supabase.co/", KEY, " Admin@Example.com ", PASSWORD, ADMIN, 5)
    assert email == ADMIN
    call = post.calls[0]
    assert call["url"] == "https://x.supabase.co/auth/v1/token"
    assert call["params"] == {"grant_type": "password"}
    assert call["json"] == {"email": ADMIN, "password": "test-password"}
    assert call["headers"] == {"apikey": "anon-test-key"} and call["timeout"] == 5


def test_sign_in_refuses_other_emails_without_calling_supabase(
    post: FakePost,
) -> None:
    with pytest.raises(AuthError, match="Wrong email or password"):
        sign_in("https://x.supabase.co", KEY, "someone@example.com", PASSWORD, ADMIN)
    with pytest.raises(AuthError):
        sign_in("https://x.supabase.co", KEY, ADMIN, PASSWORD, None)
    assert post.calls == []


@pytest.mark.parametrize(
    "reply",
    [
        FakeResponse(400, {"error": "invalid_grant"}),
        FakeResponse(200, {"user": {"email": "other@example.com"}}),
        FakeResponse(200, {}),
    ],
)
def test_sign_in_rejects_bad_passwords_and_mismatches(post: FakePost, reply: FakeResponse) -> None:
    post.reply = reply
    with pytest.raises(AuthError, match="Wrong email or password") as err:
        sign_in("https://x.supabase.co", KEY, ADMIN, PASSWORD, ADMIN)
    assert "test-password" not in str(err.value)


def test_sign_in_network_error_is_friendly(post: FakePost) -> None:
    post.reply = requests.ConnectionError("boom")
    with pytest.raises(AuthError, match="unreachable"):
        sign_in("https://x.supabase.co", KEY, ADMIN, PASSWORD, ADMIN)


# ── override write-back (TC-11.1) ────────────────────────────────────────────────────


def _serial(day: dt.date) -> int:
    return (day - SERIAL_EPOCH).days


def test_override_update_sets_made_on_the_unlogged_row() -> None:
    rows = [
        [_serial(TARGET - dt.timedelta(days=1)), "Bun", 10, 10, 2, "", False],
        [_serial(TARGET), "Bun", 12, 12, "", "", False],
        [_serial(TARGET), "Roll", 6, 6, "", "", False],
    ]
    assert override_update(rows, TARGET, "bun", 20) == [
        {"range": "'Daily log'!D4", "values": [[20]]}
    ]


def test_override_update_leaves_logged_or_missing_rows() -> None:
    rows = [["bad date", "Bun"], [None, None], [_serial(TARGET), "Bun", 12, 12, 3, "", False]]
    assert override_update(rows, TARGET, "Bun", 20) == []  # already logged
    assert override_update(rows, TARGET, "Cake", 20) == []  # no row yet


def test_writeback_prefills_made_with_the_override_on_treatment_days() -> None:
    lines = [RecLine("Bun", 12, "Based on your recent Thursdays", made=20), RecLine("Roll", 6, "x")]
    data = writeback_updates([], "P1", TARGET, "treatment", lines)
    assert data[-1]["values"] == [
        [TARGET.isoformat(), "Bun", 12, 20, "", "", False],
        [TARGET.isoformat(), "Roll", 6, 6, "", "", False],
    ]
    hidden = writeback_updates([], "P1", TARGET, "control", lines)
    assert hidden[-1]["values"][0][2:4] == ["", ""]  # control: nothing shown, even overrides


# ── owner forms ──────────────────────────────────────────────────────────────────────


def test_override_needs_a_known_reason_and_trims_the_note() -> None:
    item = uuid.uuid4()
    assert OverrideIn(item_id=item, qty=5, reason="order", note="  ").note is None
    assert OverrideIn(item_id=item, qty=5, reason="order", note=" wedding ").note == "wedding"
    with pytest.raises(ValidationError):
        OverrideIn(item_id=item, qty=5, reason="mood")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        OverrideIn(item_id=item, qty=-1, reason="other")


def test_feedback_trims_long_text_and_needs_a_valid_rating() -> None:
    assert FeedbackIn(rating=5, text="x" * 900).text == "x" * 500  # TC-22.2
    assert FeedbackIn(rating=3, text="   ").text is None
    with pytest.raises(ValidationError):
        FeedbackIn(rating=0)


# ── the simulated demo owner ─────────────────────────────────────────────────────────


def test_gut_feel_is_last_week_plus_fifteen_percent() -> None:
    assert demo.gut_feel(20, 5) == 23
    assert demo.gut_feel(None, 10) == 12  # first week: falls back to that day's demand
    assert demo.gut_feel(0, 0) == 1


def test_simulate_leftovers_and_sell_out_time() -> None:
    day = demo.DayDemand(4, (500, 540, 600, 1100))
    assert demo.simulate(6, day) == (2, None)
    assert demo.simulate(2, day) == (0, dt.time(9, 0))  # 2nd sale at 09:00
    assert demo.simulate(3, day) == (0, dt.time(10, 0))
    assert demo.simulate(0, day) == (0, None)
    late = demo.DayDemand(3, (500, 1080, 1100))  # 18:00 is after closing
    assert demo.simulate(2, late) == (0, None)


def test_dataset_days_loop_on_the_same_weekday() -> None:
    assert demo.dataset_day(demo.DATASET_START) == 0
    later = demo.DATASET_START + dt.timedelta(days=demo.CYCLE_DAYS + 3)
    assert demo.dataset_day(later) == 3
    assert later.weekday() == (demo.DATASET_START + dt.timedelta(days=3)).weekday()


def test_experiment_starts_on_the_monday_after_baseline() -> None:
    start = demo.experiment_start(dt.date(2026, 10, 14))  # a Wednesday
    assert start.weekday() == 0 and start == dt.date(2026, 11, 16)
    assert list(demo.days_to_log(dt.date(2026, 12, 6), dt.date(2026, 12, 8), 56)) == [
        dt.date(2026, 12, 7),
        dt.date(2026, 12, 8),
    ]
    assert len(list(demo.days_to_log(None, dt.date(2026, 12, 8), 30))) == 30


def test_build_daily_aggregates_items_per_trading_day(tmp_path: Path) -> None:
    raw = tmp_path / "raw.csv"
    raw.write_text(
        "Transaction,Item,date_time,period_day,weekday_weekend\n"
        "1,Bread,10/30/2016 09:58,morning,weekend\n"
        "1,Coffee,10/30/2016 09:58,morning,weekend\n"
        "2,Bread,10/30/2016 10:13,morning,weekend\n"
        "3,Cake,11/01/2016 14:00,afternoon,weekday\n",
        encoding="utf-8",
    )
    daily = demo.build_daily(raw)
    assert sorted(daily["day"].unique()) == [0, 2]  # day 1 had no sales: closed
    assert len(daily) == 2 * len(demo.DEMO_ITEMS)  # every demo item on every trading day
    bread = daily[(daily["day"] == 0) & (daily["item"] == "Bread")].iloc[0]
    assert bread["demand"] == 2 and bread["sale_minutes"] == "598 613"
    assert "Coffee" not in set(daily["item"])
    out = tmp_path / "daily.csv"
    demo.write_daily(daily, out)
    loaded = demo.load_daily(out)
    assert loaded[0]["Bread"] == demo.DayDemand(2, (598, 613))
    assert loaded[2]["Cake"] == demo.DayDemand(1, (840,))
    assert loaded[0]["Pastry"] == demo.DayDemand(0, ())


def test_committed_demo_file_covers_the_cycle() -> None:
    daily = demo.load_daily()
    assert max(daily) < demo.CYCLE_DAYS and len(daily) >= 150
    assert all(set(day) == {i.source_name for i in demo.DEMO_ITEMS} for day in daily.values())


def test_admin_labels_simulated_businesses() -> None:
    import uuid

    pytest.importorskip("streamlit")  # CI installs the dev extra only, not the app's
    from prepwise.ui.admin_page import _tag
    from prepwise.views.admin import BusinessRow

    def row(demo: bool, synthetic: bool) -> BusinessRow:
        return BusinessRow(uuid.uuid4(), "X", "pilot", demo, "c", "bakery", synthetic)

    assert _tag(row(True, False)) == " · DEMO"
    assert _tag(row(False, True)) == " · SYNTHETIC"
    assert _tag(row(False, False)) == ""
