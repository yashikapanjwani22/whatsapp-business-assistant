"""Owner view (wireframe ①): tomorrow's list, change a number, this week in ₹, rate, print."""

from __future__ import annotations

import datetime as dt
import html
import logging
from urllib.parse import urlencode

import streamlit as st

from prepwise.config import get_settings
from prepwise.ui.common import DEMO_BANNER, connection, rupees, safe
from prepwise.views import owner

log = logging.getLogger(__name__)

REASONS = {
    "order": "Order / ऑर्डर",
    "weather": "Weather / मौसम",
    "festival": "Festival / त्योहार",
    "other": "Other / अन्य",
}
STATE_BANNER = {
    "use_numbers": ("pw-go", "✅ Use Prepwise numbers / Prepwise की संख्या बनाएँ"),
    "prep_as_usual": ("pw-usual", "Prep as usual / हमेशा की तरह बनाएँ"),
    "baseline": ("pw-usual", "Prep as usual: Prepwise is learning your shop / अभी सीख रहा है"),
    "not_updated": ("pw-warn", "⚠ List not updated yet: prep as usual / सूची अपडेट नहीं हुई"),
}


def render(token: str, demo: bool = False) -> None:
    if demo:
        st.info(DEMO_BANNER)
    try:
        with connection() as conn:
            data = owner.page(conn, token, demo_day=_demo_day() if demo else None)
    except Exception as exc:
        log.warning("owner page failed: %s", type(exc).__name__)
        st.error("Prepwise can't load your list right now. Please try again in a minute.")
        return
    if data is None:
        st.error("This link doesn't work any more. Ask Prepwise for a new link. / नया लिंक माँगें")
        return

    printing = st.query_params.get("print") == "1"
    business, prep, week = data.business, data.prep, data.week

    tomorrow = prep.target > owner.local_today(business)
    label = "Tomorrow / कल की तैयारी" if tomorrow else "Today / आज की तैयारी"
    st.markdown(f"### Prepwise · {html.escape(business.code)}")
    st.markdown(f"**{prep.target:%a %d %b}** · {label}")
    css, text = STATE_BANNER[prep.state]
    st.markdown(f"<div class='pw-banner {css}'>{text}</div>", unsafe_allow_html=True)
    if prep.holiday:
        st.caption(f"🎉 {prep.holiday}")

    if business.is_demo and st.query_params.get("day"):
        st.caption("Demo: showing an earlier day. [Back to tomorrow](?demo=1)")
    if prep.lines:
        _list_table(prep)
    elif business.is_demo and prep.state == "prep_as_usual":
        st.caption(
            "This is a **control day** in the demo's experiment: the owner preps as usual and "
            "Prepwise's numbers stay hidden, so the two can be compared fairly. "
            "[See both arms in the admin demo](?page=admin&demo=1)."
        )
        if data.demo_example_day:
            st.markdown(
                f"[Show an earlier day that used Prepwise numbers]"
                f"(?demo=1&day={data.demo_example_day.isoformat()})"
            )
    if printing:
        st.caption("Use your browser's menu → Print (or Share → Print) / प्रिंट करें")
    else:
        if prep.state == "use_numbers":
            _override_form(token, prep, business.is_demo, business.sheet_id)
        _week_card(week)
        _actions(token, business.is_demo)
    # Recorded after the page is drawn, so the owner never waits for it (TC-8.2).
    if "opened" not in st.session_state and not business.is_demo:
        st.session_state["opened"] = True
        _event(
            token,
            "prep_list_printed" if printing else "owner_view_opened",
            {"target_date": prep.target.isoformat()},
        )


def _demo_day() -> dt.date | None:
    try:
        return dt.date.fromisoformat(st.query_params.get("day", ""))
    except ValueError:
        return None


def _list_table(prep: owner.PrepList) -> None:
    rows = []
    for line in prep.lines:
        changed = (
            f"<br><span class='pw-why'>you changed: {line.override_qty} (was {line.qty})</span>"
            if line.override_qty is not None
            else ""
        )
        rows.append(
            f"<tr><td>{html.escape(line.item)}{changed}</td>"
            f"<td class='pw-qty'>{line.make}</td>"
            f"<td class='pw-why'>{html.escape(line.reason)}</td></tr>"
        )
    st.markdown(
        "<table class='pw-list'><tr><th>Item / आइटम</th><th style='text-align:right'>Make</th>"
        f"<th>Why / क्यों</th></tr>{''.join(rows)}</table>",
        unsafe_allow_html=True,
    )


def _override_form(token: str, prep: owner.PrepList, is_demo: bool, sheet_id: str | None) -> None:
    with st.expander("✎ Change a number / संख्या बदलें"):
        with st.form("override", clear_on_submit=True):
            names = {line.item: line for line in prep.lines}
            item = st.selectbox("Item / आइटम", list(names))
            current = names[item].make if item else 0
            qty = st.number_input("Make / बनाएँ", min_value=0, max_value=100_000, value=current)
            reason = st.radio(
                "Why? / क्यों?", list(REASONS), format_func=REASONS.get, horizontal=True, index=None
            )
            note = st.text_input("Note (optional) / नोट", max_chars=200)
            submitted = st.form_submit_button("Save / सेव करें")
        if not submitted:
            return
        if reason is None:
            st.warning("Pick a reason (one tap) / कारण चुनें")  # TC-11.2
            return
        if is_demo:
            st.info("Saving is turned off in the demo.")
            return
        override = owner.OverrideIn(
            item_id=names[item].item_id, qty=int(qty), reason=reason, note=note
        )

        def save() -> None:
            with connection() as conn:
                owner.save_override(conn, token, prep.target, override)

        if safe(save, "Couldn't save the change"):
            _update_sheet(sheet_id, prep.target, item, int(qty))
            st.success(f"Saved: {item} → {int(qty)}")
            st.rerun()


def _update_sheet(sheet_id: str | None, target: dt.date, item: str, qty: int) -> None:
    """Put the override in the Sheet's Made column now (TC-11.1). Best effort: the nightly
    run applies it anyway if the row isn't there yet."""
    settings = get_settings()
    if not sheet_id or settings.google_service_account_json is None:
        return
    from prepwise.pipeline.writeback import override_update
    from prepwise.sheets import SheetsClient

    try:
        client = SheetsClient(settings.google_service_account_json, settings.http_timeout_s)
        updates = override_update(client.read_log(sheet_id), target, item, qty)
        if updates:
            client.write_values(sheet_id, updates)
    except Exception as exc:
        log.warning("sheet override update failed: %s", type(exc).__name__)


def _week_card(week: owner.WeekMoney) -> None:
    st.markdown("#### This week / इस हफ़्ते")
    if week.days_logged == 0:
        st.caption("No days logged yet this week.")
        return
    c1, c2 = st.columns(2)
    usual_w = f"usual {rupees(week.usual_waste)}" if week.baseline_ready else None
    usual_l = f"usual {rupees(week.usual_lost)}" if week.baseline_ready else None
    c1.metric("Waste / बर्बादी", rupees(week.waste), usual_w, delta_color="off")
    c2.metric("Lost sales / छूटी बिक्री", rupees(week.lost_sales), usual_l, delta_color="off")
    st.caption(f"{week.days_logged} day(s) logged since {week.week_start:%a %d %b}.")
    if not week.baseline_ready:
        st.caption(f"Baseline still being built ({week.baseline_days} days) / अभी आधार बन रहा है")


def _actions(token: str, is_demo: bool) -> None:
    st.divider()
    params = st.query_params.to_dict()
    params["print"] = "1"
    query = urlencode(params)
    st.markdown(f"[🖨 Print view / प्रिंट](?{query})")
    with st.expander("★ Rate this list / रेटिंग दें"):
        with st.form("rating", clear_on_submit=True):
            stars = st.feedback("stars")
            text = st.text_area("Anything to tell us? / कुछ कहना है?", max_chars=500)
            sent = st.form_submit_button("Send / भेजें")
        if sent:
            if stars is None:
                st.warning("Tap a star first / पहले स्टार चुनें")
            elif is_demo:
                st.info("Saving is turned off in the demo.")
            else:
                feedback = owner.FeedbackIn(rating=stars + 1, text=text)

                def save() -> None:
                    with connection() as conn:
                        owner.save_feedback(conn, token, feedback)

                if safe(save, "Couldn't send the rating"):
                    st.success("Thank you! / धन्यवाद!")


def _event(token: str, name: str, props: dict[str, str]) -> None:
    try:
        with connection() as conn:
            owner.record_event(conn, token, name, props)
    except Exception as exc:
        log.warning("event %s failed: %s", name, type(exc).__name__)
