"""Streamlit entry point — sidebar nav between the four view modules.

Run with: `make ui` (single process; browser opens automatically).
"""

from __future__ import annotations

import streamlit as st

from aeo.web.streamlit.keys import (
    PROVIDER_ENV_VARS,
    list_provider_status,
    missing_providers,
    set_provider_key,
)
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

    _render_api_key_sidebar()

    st.sidebar.divider()
    st.sidebar.caption(f"DB: `{database_path()}`")
    st.sidebar.caption(f"Log: `{todays_log_path().name}`")

    _render_missing_keys_banner()

    page = st.query_params.get("page", "runs")
    if page == "trigger":
        trigger.render()
    elif page == "resume":
        resume.render()
    elif page == "models":
        models.render()
    else:
        runs.render()


def _render_api_key_sidebar() -> None:
    """Sidebar section: show each provider's key state and let the user set missing ones.

    Security stance: the UI never reads or displays any saved/active key
    value — only an is-set badge. Newly-typed values are sent straight to
    `os.environ` and the form is cleared on submit so the password input
    can never be re-revealed via the browser's "show password" toggle.
    """
    # Hide Streamlit's default "show password" eye button on type=password
    # inputs so nothing is even theoretically revealable from the textbox.
    st.markdown(
        "<style>[data-testid='stTextInputRootElement'] button[aria-label*='password']"
        "{display:none !important;}</style>",
        unsafe_allow_html=True,
    )

    st.sidebar.divider()
    st.sidebar.subheader("API keys")
    statuses = list_provider_status()
    any_missing = any(not s.is_set for s in statuses)
    with st.sidebar.expander("Manage keys", expanded=any_missing):
        st.caption(
            "Keys live in process memory only; restart Streamlit to clear. "
            "Saved values are never displayed — only an is-set badge."
        )
        with st.form("api_keys_form", clear_on_submit=True):
            inputs: dict[str, str] = {}
            for s in statuses:
                badge = ":white_check_mark:" if s.is_set else ":warning:"
                label = f"{badge} {s.provider.title()} ({s.env_var})"
                placeholder = "already set — leave blank to keep" if s.is_set else "paste key here"
                inputs[s.provider] = st.text_input(
                    label,
                    value="",
                    type="password",
                    placeholder=placeholder,
                    key=f"keyinput_{s.provider}",
                )
            submitted = st.form_submit_button("Save keys")
        if submitted:
            changed = 0
            for provider, value in inputs.items():
                if value:
                    set_provider_key(provider, value)
                    changed += 1
            # Defense-in-depth: drop any lingering session_state copies of
            # the typed inputs so even a rerun cannot resurface them.
            for provider in inputs:
                st.session_state.pop(f"keyinput_{provider}", None)
            if changed:
                st.success(f"Updated {changed} key(s). Simulate runs will pick them up.")
                st.rerun()
            else:
                st.info("Nothing to save — all inputs were blank.")


def _render_missing_keys_banner() -> None:
    missing = missing_providers()
    if not missing:
        return
    env_vars = ", ".join(PROVIDER_ENV_VARS[p] for p in missing)
    st.warning(
        f"**Missing API keys**: {env_vars}. Open the sidebar's **API keys → Manage keys** "
        "expander to set them, or export them in your shell before running `make ui`. "
        "Crawl and audit work without keys; simulate needs at least one."
    )


main()
