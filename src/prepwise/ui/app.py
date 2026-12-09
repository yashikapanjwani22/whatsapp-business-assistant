"""Prepwise web app (Streamlit). Routes on the URL:

/?b=<token>              owner view for the business that token opens (FR-12, FR-13)
/?b=<token>&print=1      printable list (TC-8.3)
/?demo=1                 owner view of the public demo business (FR-17)
/?page=admin             admin view, Supabase Auth sign-in (FR-14)
/?page=admin&demo=1      read-only admin view of the demo business
/                        a short landing page with the demo links; no data
"""

from __future__ import annotations

import streamlit as st

from prepwise.demo import DEMO_TOKEN
from prepwise.ui import admin_page, owner_page
from prepwise.ui.common import setup_page


def main() -> None:
    params = st.query_params
    demo = params.get("demo") == "1"
    if params.get("page") == "admin":
        setup_page("Prepwise admin")
        admin_page.render(demo)
    elif demo:
        setup_page("Prepwise demo")
        owner_page.render(DEMO_TOKEN, demo=True)
    elif params.get("b"):
        setup_page("Prepwise")
        owner_page.render(params["b"])
    else:
        setup_page("Prepwise")
        _landing()


def _landing() -> None:
    st.markdown("## Prepwise 🥐")
    st.markdown(
        "Tells a small bakery or café **how much of each item to make tomorrow**, from a "
        "2-minute daily log in Google Sheets, balancing waste against selling out, in ₹."
    )
    st.markdown("- [Owner view: demo](?demo=1)\n- [Admin view: demo](?page=admin&demo=1)")
    st.caption(
        "Demo = a public-domain (CC0) Edinburgh bakery dataset with a simulated owner and "
        "illustrative ₹ prices. Owners open their own list with a private link."
    )


if __name__ == "__main__":  # `streamlit run src/prepwise/ui/app.py`
    main()
