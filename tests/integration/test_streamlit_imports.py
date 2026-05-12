"""Smoke-import every Streamlit module so type / syntax breakage fails CI.

Streamlit views can't be unit-tested without booting the runtime, but
imports alone catch the majority of regressions: typos, bad refs, missing
deps. The ``app`` module is intentionally excluded — it runs UI code at
import time, which requires a live ScriptRunContext.
"""

from __future__ import annotations

import importlib


def test_progress_module_imports() -> None:
    importlib.import_module("aeo.web.streamlit.progress")


def test_worker_module_imports() -> None:
    importlib.import_module("aeo.web.streamlit.worker")


def test_cost_module_imports() -> None:
    importlib.import_module("aeo.web.streamlit.cost")


def test_runtime_module_imports() -> None:
    importlib.import_module("aeo.web.streamlit.runtime")


def test_format_module_imports() -> None:
    importlib.import_module("aeo.web.streamlit.format")


def test_copy_module_imports() -> None:
    importlib.import_module("aeo.web.streamlit.copy")


def test_components_package_imports() -> None:
    importlib.import_module("aeo.web.streamlit.components")
    importlib.import_module("aeo.web.streamlit.components.stepper")
    importlib.import_module("aeo.web.streamlit.components.glossary")
    importlib.import_module("aeo.web.streamlit.components.cost_banner")


def test_view_runs_imports() -> None:
    importlib.import_module("aeo.web.streamlit.views.runs")


def test_view_trigger_imports() -> None:
    importlib.import_module("aeo.web.streamlit.views.trigger")


def test_view_resume_imports() -> None:
    importlib.import_module("aeo.web.streamlit.views.resume")


def test_view_models_imports() -> None:
    importlib.import_module("aeo.web.streamlit.views.models")


def test_view_demo_imports() -> None:
    importlib.import_module("aeo.web.streamlit.views.demo")


def test_each_view_exposes_render() -> None:
    """Every view module is wired by app.py via ``module.render()`` — enforce."""
    for name in ("runs", "trigger", "resume", "models", "demo"):
        mod = importlib.import_module(f"aeo.web.streamlit.views.{name}")
        assert callable(getattr(mod, "render", None)), (
            f"{name}.render missing or not callable"
        )
