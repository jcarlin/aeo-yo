"""Streamlit entry point — sidebar nav between the five view modules.

Run with: `make ui` (single process; browser opens automatically).

All user-facing copy is centralized in :mod:`aeo.web.streamlit.copy` —
edit strings there, not here.
"""

from __future__ import annotations

import streamlit as st

from aeo.web.streamlit import copy as _copy
from aeo.web.streamlit.runtime import database_path, todays_log_path
from aeo.web.streamlit.views import demo, models, resume, runs, trigger

# Sidebar label → query-param key. Order matches sidebar render order.
PAGES: dict[str, str] = dict(_copy.SIDEBAR_ENTRIES)

_DEFAULT_PAGE = "demo"


def _label_for(query_param: str) -> str:
    """Return the sidebar label for a `?page` value, falling back to default."""
    for label, key in PAGES.items():
        if key == query_param:
            return label
    return next(
        (label for label, key in PAGES.items() if key == _DEFAULT_PAGE),
        next(iter(PAGES)),
    )


def main() -> None:
    st.set_page_config(
        page_title="AEO local UI",
        page_icon=":bar_chart:",
        layout="wide",
    )
    st.sidebar.title(_copy.SIDEBAR_TITLE)
    st.sidebar.caption(_copy.SIDEBAR_CAPTION)

    nav_key = "nav_choice"
    if nav_key not in st.session_state:
        current = st.query_params.get("page", _DEFAULT_PAGE)
        st.session_state[nav_key] = _label_for(current)

    choice = st.sidebar.radio(
        "Navigate",
        options=list(PAGES.keys()),
        key=nav_key,
        label_visibility="collapsed",
    )

    subtitle = _copy.SIDEBAR_SUBTITLES.get(choice)
    if subtitle:
        st.sidebar.caption(subtitle)

    new_key = PAGES[choice]
    if new_key != st.query_params.get("page"):
        st.query_params["page"] = new_key
        # Clean per-page state when leaving runs/demo so query string stays tidy.
        if new_key not in ("runs", "demo"):
            st.query_params.pop("run_id", None)

    st.sidebar.divider()
    st.sidebar.caption(f"DB · `{database_path()}`")
    st.sidebar.caption(f"Log · `{todays_log_path().name}`")

    page = st.query_params.get("page", _DEFAULT_PAGE)
    if page == "trigger":
        trigger.render()
    elif page == "resume":
        resume.render()
    elif page == "models":
        models.render()
    elif page == "runs":
        runs.render()
    else:
        # Default route: the demo stepper.
        demo.render()


main()
