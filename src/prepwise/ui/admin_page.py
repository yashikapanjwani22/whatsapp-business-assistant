"""Admin view (wireframe ④): per business compliance, follow rate, runs, data quality,
experiment calendar, ₹ by arm, items (with quick edits), check-in notes and feedback.

Real data needs a Supabase Auth sign-in (TC-18.1). ``?page=admin&demo=1`` opens a
read-only admin view of the demo business only, for the public portfolio demo.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from pydantic import SecretStr, ValidationError

from prepwise.config import get_settings
from prepwise.ui.common import DEMO_BANNER, connection, safe
from prepwise.views import admin
from prepwise.views.auth import AuthError, sign_in

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def render(demo: bool) -> None:
    if demo:
        st.info(DEMO_BANNER + " Read-only.")
    elif not _signed_in():
        return

    today = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    with connection() as conn:
        rows = admin.businesses(conn, demo_only=demo)
    if not rows:
        st.info("No businesses yet. Onboard one with `prepwise onboard` (see the runbook).")
        return
    labels = {f"{b.code} · {b.status}{_tag(b)}": b for b in rows}
    business = labels[st.sidebar.radio("Business", list(labels))]
    if not demo:
        st.sidebar.caption(f"Signed in as {st.session_state['admin']}")
        if st.sidebar.button("Sign out"):
            st.session_state.pop("admin", None)
            st.rerun()

    with connection() as conn:
        comp = admin.compliance(conn, business, today)
        follow = admin.follow_rate(conn, business)
        run = admin.last_run(conn, business)
        groups = admin.money_by_group(conn, business)
        items = admin.item_table(conn, business)
        plan = admin.calendar(conn, business)
        notes = admin.checkins(conn, business)
        feedback = admin.recent_feedback(conn, business)

    st.markdown(f"## {business.code}")
    st.caption(f"{business.type} · {business.city} · status **{business.status}**")
    c1, c2, c3 = st.columns(3)
    pct = comp["compliance_pct"]
    c1.metric(
        "Logging compliance",
        "—" if pct is None else f"{pct}%",
        f"{comp['complete_days']}/{comp['open_days']} open days",
        delta_color="off",
    )
    fr = follow["follow_rate_pct"]
    c2.metric(
        "Follow rate",
        "—" if fr is None else f"{fr}%",
        f"{follow['treatment_item_days']} treatment item-days",
        delta_color="off",
    )
    if run:
        took = f" · {run['duration_ms'] / 1000:.0f}s" if run["duration_ms"] else ""
        c3.metric(
            "Last run", run["status"], f"for {run['target_date']:%a %d %b}{took}", delta_color="off"
        )
    else:
        c3.metric("Last run", "—")

    if run and run["warnings"]:
        with st.expander(f"Data-quality issues in the last run ({len(run['warnings'])})"):
            st.dataframe(pd.DataFrame(run["warnings"]), hide_index=True)

    st.markdown("#### ₹ lost per item-day, by phase and arm")
    if groups:
        st.dataframe(
            pd.DataFrame(groups).rename(
                columns={
                    "grp": "group",
                    "money_lost_per_item_day": "₹ lost / item-day",
                    "sell_out_pct": "sell-out %",
                }
            ),
            hide_index=True,
        )
        if business.is_demo:
            st.caption("DEMO: simulated owner; not evidence. The SYNTHETIC analysis is Stage 9.")
        elif business.is_synthetic:
            st.caption("SYNTHETIC: simulated owner on public data (D7); not a real business.")
    else:
        st.caption("No logged days yet.")

    _calendar(plan)
    _items(items, business, demo)
    _notes(notes, feedback, business, demo, today)
    if not demo:
        _status(business)


def _signed_in() -> bool:
    if "admin" in st.session_state:
        return True
    settings = get_settings()
    st.markdown("## Prepwise admin")
    if not settings.supabase_url or settings.supabase_anon_key is None:
        st.error("Admin sign-in isn't configured (PREPWISE_SUPABASE_URL / _ANON_KEY).")
        return False
    with st.form("signin"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        try:
            st.session_state["admin"] = sign_in(
                settings.supabase_url,
                settings.supabase_anon_key,
                email,
                SecretStr(password),
                settings.admin_email,
                settings.http_timeout_s,
            )
        except AuthError as exc:
            st.error(str(exc))
            return False
        st.rerun()
    return False


def _calendar(plan: list[tuple[dt.date, str, int]]) -> None:
    st.markdown("#### Experiment calendar (T = use Prepwise, C = prep as usual)")
    if not plan:
        st.caption("Not planned yet: `prepwise plan-experiment`.")
        return
    weeks: dict[dt.date, dict[str, str]] = {}
    for day, arm, _ in plan:
        monday = day - dt.timedelta(days=day.weekday())
        weeks.setdefault(monday, {})[WEEKDAYS[day.weekday()]] = "T" if arm == "treatment" else "C"
    table = pd.DataFrame.from_dict(weeks, orient="index").reindex(columns=list(WEEKDAYS))
    table.index = [f"wk of {d:%d %b}" for d in table.index]
    st.dataframe(table.fillna(""))


def _items(items: list[dict], business: admin.BusinessRow, demo: bool) -> None:
    st.markdown("#### Items")
    if not items:
        st.caption("No items.")
        return
    shown = (
        pd.DataFrame(items)
        .drop(columns=["id"])
        .rename(
            columns={
                "critical_ratio": "CR",
                "wape_pct": "WAPE %",
                "money_lost_per_day": "₹ lost/day",
            }
        )
    )
    st.dataframe(shown, hide_index=True)
    st.caption("CR = (price − cost) / (price − salvage). WAPE is diagnostic; ₹ decides.")
    if demo:
        return
    with st.expander("Edit an item"):
        by_name = {i["name"]: i for i in items}
        name = st.selectbox("Item", list(by_name))
        item = by_name[name]
        with st.form("item"):
            c1, c2, c3 = st.columns(3)
            price = c1.number_input("Price ₹", value=item["price"], min_value=0.01)
            cost = c2.number_input("Cost ₹", value=item["cost"], min_value=0.0)
            salvage = c3.number_input("Salvage ₹", value=item["salvage"], min_value=0.0)
            c4, c5, c6 = st.columns(3)
            batch = c4.number_input("Tray size", value=item["batch_size"], min_value=1)
            minimum = c5.number_input("Display min", value=item["min_display_qty"], min_value=0)
            active = c6.checkbox("Active", value=item["active"])
            saved = st.form_submit_button("Save item")
        if saved:

            def save() -> None:
                with connection() as conn:
                    admin.update_item(
                        conn,
                        item["id"],
                        unit_price=price,
                        unit_cost=cost,
                        salvage_value=salvage,
                        batch_size=int(batch),
                        min_display_qty=int(minimum),
                        active=active,
                    )

            try:
                if safe(save, "Couldn't save the item"):
                    st.success(f"Saved {name}.")
            except ValidationError:
                st.error("Need salvage ≤ cost < price.")


def _notes(
    notes: list, feedback: list, business: admin.BusinessRow, demo: bool, today: dt.date
) -> None:
    st.markdown("#### Check-ins and feedback")
    if not demo:
        with st.form("checkin", clear_on_submit=True):
            day = st.date_input("Date", value=today)
            text = st.text_area("Check-in notes (no names or phone numbers)")
            if st.form_submit_button("Add note") and text.strip():

                def save() -> None:
                    with connection() as conn:
                        admin.add_checkin(conn, business, day, text)

                if safe(save, "Couldn't save the note"):
                    st.rerun()
    for day, text in notes[:10]:
        st.markdown(f"- **{day:%d %b}** {text}")
    for created, rating, text in feedback:
        st.markdown(f"- {'★' * rating}{'☆' * (5 - rating)} {created:%d %b} {text or ''}")
    if not notes and not feedback:
        st.caption("None yet.")


def _status(business: admin.BusinessRow) -> None:
    with st.expander("Change status"):
        status = st.selectbox("Status", admin.STATUSES, index=admin.STATUSES.index(business.status))
        st.caption(
            "baseline: the nightly run starts reading the Sheet. pilot: the experiment "
            "calendar applies (plan it first)."
        )
        if st.button("Save status") and status != business.status:

            def save() -> None:
                with connection() as conn:
                    admin.set_status(conn, business, status)

            if safe(save, "Couldn't change the status"):
                st.rerun()


def _tag(business: admin.BusinessRow) -> str:
    """Label simulated businesses wherever they are listed (DEMO, SYNTHETIC: never real)."""
    if business.is_demo:
        return " · DEMO"
    return " · SYNTHETIC" if business.is_synthetic else ""
