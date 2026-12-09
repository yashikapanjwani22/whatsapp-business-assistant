"""Shared Streamlit helpers: one database connection per server process, styles, labels."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import psycopg
import streamlit as st

from prepwise.config import get_settings

DEMO_BANNER = (
    "**DEMO DATA (public dataset).** A public-domain Edinburgh bakery dataset (CC0), "
    "replayed with a simulated owner and illustrative ₹ prices. Not a real business or pilot."
)

CSS = """
<style>
  .block-container {max-width: 760px; padding-top: 1.2rem;}
  .pw-list {width: 100%; border-collapse: collapse; font-size: 1.05rem;}
  .pw-list td, .pw-list th {padding: .45rem .3rem; border-bottom: 1px solid #e6e6e6;}
  .pw-list th {text-align: left; font-weight: 600; color: #555; font-size: .85rem;}
  .pw-qty {font-size: 1.7rem; font-weight: 700; text-align: right; width: 4.5rem;}
  .pw-why {color: #555; font-size: .9rem;}
  .pw-banner {padding: .7rem 1rem; border-radius: .5rem; font-weight: 600; margin: .5rem 0;}
  .pw-go {background: #e3f1e8; color: #1f5137;}
  .pw-usual {background: #f3f3f3; color: #333;}
  .pw-warn {background: #fbeee2; color: #7a3d0c;}
  @media print {
    header, footer, [data-testid="stSidebar"], [data-testid="stToolbar"],
    .stButton, .pw-noprint {display: none !important;}
    .pw-qty {font-size: 2.2rem;}
    .pw-list {font-size: 1.3rem;}
  }
</style>
"""

_lock = threading.Lock()


@st.cache_resource(show_spinner=False)
def _connection_holder() -> dict[str, psycopg.Connection | None]:
    return {"conn": None}


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    """A shared connection, reopened if broken. Serialised: traffic is a handful of users."""
    from prepwise import db

    holder = _connection_holder()
    settings = get_settings()
    with _lock:
        conn = holder["conn"]
        if conn is None or conn.closed or conn.broken:
            conn = db.connect(settings.require_database(), settings.http_timeout_s)
            conn.autocommit = True  # each view function opens its own transaction
            holder["conn"] = conn
        try:
            yield conn
        except psycopg.OperationalError:
            holder["conn"] = None
            raise


def setup_page(title: str) -> None:
    st.set_page_config(page_title=title, page_icon="🥐", layout="centered")
    st.markdown(CSS, unsafe_allow_html=True)


def rupees(value: float | None) -> str:
    return "—" if value is None else f"₹{value:,.0f}"


def safe(call: Callable[[], object], message: str) -> bool:
    """Run a write; True if it worked. Shows a friendly error, never data or a traceback."""
    try:
        call()
    except Exception as exc:
        st.error(f"{message} ({type(exc).__name__}). Please try again.")
        return False
    return True
