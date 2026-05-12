"""Glossary popover component — exposes domain definitions inline.

Reads from :data:`aeo.web.streamlit.copy.GLOSSARY` and renders a small
``ⓘ`` affordance next to a term. Click expands a popover with the
definition; falls back to a Streamlit ``help`` tooltip if popover isn't
available in the current Streamlit version.
"""

from __future__ import annotations

import streamlit as st

from aeo.web.streamlit import copy as _copy


def term(name: str, *, label: str | None = None) -> None:
    """Render a glossary term with a popover-style explanation.

    ``name`` is the GLOSSARY key. ``label`` is the rendered label; defaults
    to the key itself. Silently no-ops if ``name`` isn't in the glossary
    (avoids crashing the UI on a copy bug).
    """
    definition = _copy.GLOSSARY.get(name)
    if definition is None:
        return
    display = label if label is not None else name
    # Streamlit's popover lays out a help-style affordance with rich body
    # content. Falls back to a caption + tooltip if popover is unavailable.
    popover = getattr(st, "popover", None)
    if popover is None:
        st.caption(f":material/info: {display}", help=definition)
        return
    with popover(f"ⓘ {display}"):
        st.markdown(definition)


def render_inline_help(name: str) -> str:
    """Return the glossary definition as a plain string for inline use.

    Useful for ``help=`` kwargs on form widgets that don't accept a
    component as the help target.
    """
    return _copy.GLOSSARY.get(name, "")


__all__ = ["render_inline_help", "term"]
