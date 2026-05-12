"""Streamlit entry point for the local AEO UI.

Wire-up is intentionally thin; all rendering lives in `views/*`.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="AEO local UI", page_icon=":bar_chart:", layout="wide")
st.title("AEO local UI")
st.caption("Scaffold — views land in subsequent commits.")
