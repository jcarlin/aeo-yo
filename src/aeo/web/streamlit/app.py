"""Streamlit entry point — sidebar nav between the four view modules.

Run with: `make ui` (single process; browser opens automatically).
"""

from __future__ import annotations

import streamlit as st

from aeo.web.streamlit.runtime import database_path, todays_log_path
from aeo.web.streamlit.views import models, resume, runs, trigger

PAGES: dict[str, str] = {
    "All Runs": "runs",
    "Run Pipeline": "trigger",
    "Resume": "resume",
    "Models & Costs": "models",
}


def main() -> None:
    st.set_page_config(page_title="AEO local UI", page_icon=":bar_chart:", layout="wide")
    st.sidebar.title("AEO")
    st.sidebar.caption("local UI · phases 0-4")

    nav_key = "nav_choice"
    if nav_key not in st.session_state:
        current = st.query_params.get("page", "runs")
        st.session_state[nav_key] = next(
            (label for label, key in PAGES.items() if key == current), "All Runs"
        )
    choice = st.sidebar.radio("Navigate", options=list(PAGES.keys()), key=nav_key)
    new_key = PAGES[choice]
    if new_key != st.query_params.get("page"):
        st.query_params["page"] = new_key
        if new_key != "runs":
            st.query_params.pop("run_id", None)

    st.sidebar.divider()
    st.sidebar.caption(f"DB: `{database_path()}`")
    st.sidebar.caption(f"Log: `{todays_log_path().name}`")

    page = st.query_params.get("page", "runs")
    if page == "trigger":
        trigger.render()
    elif page == "resume":
        resume.render()
    elif page == "models":
        models.render()
    else:
        runs.render()


main()
