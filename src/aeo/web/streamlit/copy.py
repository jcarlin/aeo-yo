"""Centralized user-facing copy for the Streamlit dev UI.

Every string surfaced to a user lives here, keyed by a stable name. This
module is the single source of truth for:

- Sidebar entries and their subtitles
- Page titles, intros, and helper text
- Glossary popovers
- Empty-state messages
- Error templates (what happened + what to do)

Snapshot tests in ``tests/unit/web/streamlit/test_copy.py`` guard against
silent drift. If you change a string here, expect those tests to fail
until you accept the new snapshot.
"""

from __future__ import annotations

from typing import TypedDict


class ErrorTemplate(TypedDict):
    """A two-line error message: what happened, and what to do about it."""

    happened: str
    to_do: str


# -- Sidebar ----------------------------------------------------------------

SIDEBAR_TITLE: str = "AEO Platform"
SIDEBAR_CAPTION: str = "local dev UI · phases 0-4"

# Sidebar entries — order in this dict drives display order in the radio.
SIDEBAR_ENTRIES: dict[str, str] = {
    "Demo a Prospect URL": "demo",
    "Run History": "runs",
    "Advanced Trigger": "trigger",
    "Resume": "resume",
    "Models & Pricing": "models",
}

SIDEBAR_SUBTITLES: dict[str, str] = {
    "Demo a Prospect URL": (
        "Walk one URL through Crawl → Audit → Simulate → Analyze with "
        "cost-gated decisions between phases."
    ),
    "Run History": "Every demo or per-phase trigger creates a run. Inspect any one here.",
    "Advanced Trigger": "Per-phase re-triggers for power users.",
    "Resume": "Pick up an interrupted run from its last checkpoint.",
    "Models & Pricing": "Configured models and a calculator for projected spend.",
}


# -- Demo page --------------------------------------------------------------

DEMO_PAGE_TITLE: str = "Demo a prospect URL through AEO"
DEMO_PAGE_SUBTITLE: str = (
    "One URL through Crawl → Audit → Simulate → Analyze, with cost-gated "
    "decisions between phases."
)

DEMO_STEP_LABELS: tuple[str, str, str, str] = ("Crawl", "Audit", "Simulate", "Analyze")

DEMO_STEP1_HEADER: str = "Step 1 of 4 — Crawl & Audit"
DEMO_STEP1_SUBTITLE: str = (
    "We'll fetch the site (both no-JS and full-render), then score it against "
    "a 100-point rubric — robots.txt, llms.txt, schema.org, semantic HTML, "
    "and six more. No LLM calls, no cost."
)
DEMO_STEP1_CTA: str = "▶ Run crawl + audit"
DEMO_STEP1_ESTIMATE: str = "Takes ~30-60s · free"
DEMO_STEP1_DONE_BANNER_TEMPLATE: str = (
    "Audit complete — score {score:.0f}/100 ({band}). Spent $0.00."
)
DEMO_STEP1_CONTINUE_CTA: str = "Continue to Simulate ▶"
DEMO_STEP1_SKIP_CTA: str = "Skip — view full results in Run History"
DEMO_STEP1_FINDINGS_HEADER: str = "Top fixes (sorted by points)"
DEMO_STEP1_ALL_FINDINGS_LABEL: str = "See all checker results"
DEMO_STEP1_CRAWL_SUMMARY_LABEL: str = "Crawl summary"
DEMO_STEP1_BUSINESS_FACTS_LABEL: str = "Business facts (ground truth, JSON)"

DEMO_STEP2_HEADER: str = "Step 2 of 4 — Simulate"
DEMO_STEP2_SUBTITLE: str = (
    "Render our query bank across LLMs with web grounding enabled. We watch "
    "what each model says about this prospect."
)
DEMO_STEP2_CACHED_BADGE_TEMPLATE: str = "Using cached crawl from {minutes} min ago"
DEMO_STEP2_MISSING_KEYS_TEMPLATE: str = (
    "Missing API keys for: {providers}. Add them to `.env` and restart "
    "the app."
)
DEMO_STEP2_CTA_TEMPLATE: str = "▶ Run simulate ({cost}) · ~2 min"
DEMO_STEP2_PREVIEW_CTA: str = "Preview cost (dry-run, free)"
DEMO_STEP2_DONE_BANNER_TEMPLATE: str = (
    "Simulate complete — {cost} spent across {n} queries."
)
DEMO_STEP2_CONTINUE_CTA: str = "Continue to Analyze ▶"
DEMO_STEP2_PER_MODEL_HEADER: str = "Per-model breakdown"
DEMO_STEP2_SAMPLE_INSPECTOR_LABEL: str = "Inspect a sample response"

DEMO_STEP3_HEADER: str = "Step 3 of 4 — Analyze"
DEMO_STEP3_SUBTITLE: str = (
    "LLM-as-judge reads each simulation response and decides: did this "
    "business appear? Were competitors mentioned? Any factual hallucinations "
    "vs. the crawled ground truth?"
)
DEMO_STEP3_SLIDER_LABEL: str = "Judge sample rate"
DEMO_STEP3_SLIDER_HELP: str = (
    "Lower rate = cheaper but fewer judged responses. The rest get "
    "heuristic-only verdicts (no LLM cost)."
)
DEMO_STEP3_CTA_TEMPLATE: str = "▶ Run analyze ({cost}) · ~1 min"
DEMO_STEP3_DONE_BANNER_TEMPLATE: str = "Demo complete. Spent {cost} total."
DEMO_STEP3_OPEN_HISTORY_CTA: str = "Open in Run History →"
DEMO_STEP3_NEW_DEMO_CTA: str = "Run a new demo"
DEMO_STEP3_NO_HALLUCINATIONS: str = (
    "No hallucinations detected — every LLM claim matched the crawled "
    "ground truth."
)

DEMO_FOOTER_SESSION_TEMPLATE: str = (
    "Demo session started {started_at} · {elapsed} elapsed · spent {cost} so far"
)
DEMO_BUDGET_TEMPLATE: str = "Budget today: {remaining} / {cap} remaining"

DEMO_RUNNING_HEADER: str = "Running…"
DEMO_RETRY_CTA: str = "Retry this step"
DEMO_NEW_DEMO_TERTIARY_CTA: str = "Start a new demo"


# -- Run History page (was All Runs) ----------------------------------------

RUN_HISTORY_TITLE: str = "Run History"
RUN_HISTORY_INTRO: str = (
    "Every demo or per-phase trigger creates a run. Inspect any one to see "
    "what was crawled, audited, queried, or judged."
)
RUN_HISTORY_EMPTY: str = (
    "No runs yet. Use **Demo a Prospect URL** to start your first one, or "
    "run `make ui-seed` for an example."
)
RUN_HISTORY_COLUMN_HEADERS: list[str] = [
    "Domain",
    "Vertical",
    "When",
    "Status",
    "Audit score",
    "LLM queries",
    "Judge calls",
    "Total cost",
]
RUN_HISTORY_BACK_LABEL: str = "← Back to all runs"
RUN_HISTORY_INSPECT_LABEL: str = "Inspect"
RUN_HISTORY_DEMO_BADGE: str = "★ part of current demo session"

# Run-detail drill-down tab intros
RUN_TAB_INTROS: dict[str, str] = {
    "Crawl": (
        "What pages we fetched, how long it took, and which pages rendered "
        "with JS."
    ),
    "Audit": (
        "The 100-point scorecard — ten checkers covering crawlability, "
        "schema, and content signals."
    ),
    "Simulate": (
        "What each LLM said about this prospect across the query bank."
    ),
    "Analyze": (
        "LLM-as-judge verdicts: appeared %, competitors, hallucinations vs. "
        "ground truth."
    ),
    "Errors / Raw": "Recorded errors and the full run config snapshot.",
}

# Status label legend shown at the top of Run History
STATUS_LEGEND: dict[str, str] = {
    "○ pending": "Run created, not started yet",
    "◐ running": "Workflow is in progress",
    "● completed": "All phases finished successfully",
    "✗ failed": "A phase raised an error — see the Errors tab",
    "↻ resumed": "Restarted from a checkpoint after interruption",
}


# -- Advanced Trigger page (was Run Pipeline) -------------------------------

TRIGGER_TITLE: str = "Advanced Trigger"
TRIGGER_INTRO: str = (
    "For per-phase re-triggers or re-running on an existing run. New users: "
    "try **Demo a Prospect URL** instead — it walks the full pipeline with "
    "guidance."
)
TRIGGER_CRAWL_SUBHEADER: str = "Crawl"
TRIGGER_AUDIT_SUBHEADER: str = "Audit (crawl + audit DAG)"
TRIGGER_SIMULATE_SUBHEADER: str = "Simulate"
TRIGGER_ANALYZE_SUBHEADER: str = "Analyze (re-judge an existing run)"
TRIGGER_CRAWL_COST: str = "Projected cost: $0.00 — no LLM calls, HTTP only."
TRIGGER_AUDIT_COST: str = "Projected cost: $0.00 — deterministic checkers, no LLM calls."
TRIGGER_HEURISTIC_NOTE: str = (
    "Heuristic-only verdicts use rapidfuzz string matching — no LLM cost, "
    "but less accurate than judged verdicts."
)


# -- Resume page ------------------------------------------------------------

RESUME_TITLE: str = "Resume"
RESUME_INTRO: str = (
    "Some runs stop midway — process killed, machine slept, API timeout. "
    "If a LangGraph checkpoint exists on disk, you can pick up from the "
    "last completed phase rather than starting over."
)
RESUME_EMPTY: str = (
    "Nothing to resume — all runs are either complete or have no checkpoint."
)
RESUME_BUTTON_TEMPLATE: str = "▶ Resume from {phase}"


# -- Models & Pricing page (was Models & Costs) -----------------------------

MODELS_TITLE: str = "Models & Pricing"
MODELS_INTRO: str = (
    "Reference: what models are configured and what they cost. Use the "
    "calculator to project total spend for a simulate run."
)
MODELS_CONFIGURED_SUBHEADER: str = "Configured models"
MODELS_CALCULATOR_SUBHEADER: str = "Cost calculator"
MODELS_CALCULATOR_INTRO: str = (
    "Projects total spend for a single simulate run. Token defaults match "
    "`aeo.observe.budget.estimate_simple` (800 in / 600 out per query)."
)
MODELS_COST_MATH: str = (
    "Defaults: 800 input tokens and 600 output tokens per query. Total = "
    "queries x (input_price/M x 800 + output_price/M x 600). The actual "
    "spend can vary by ~20% depending on prompt and response length."
)
MODELS_COST_MATH_LABEL: str = "How is cost projected?"
MODELS_COLUMN_HEADERS: list[str] = [
    "Model",
    "Provider",
    "API model ID",
    "Input ($/M tokens)",
    "Output ($/M tokens)",
    "Grounding",
]


# -- Glossary popovers ------------------------------------------------------

GLOSSARY: dict[str, str] = {
    "audit": (
        "Deterministic 100-point rubric run against a crawled site. Ten "
        "checkers covering robots.txt, llms.txt, schema.org, SSR, and more. "
        "No LLM calls."
    ),
    "band": (
        "Audit score bracket. Critical (0-30), Poor (31-60), Adequate "
        "(61-80), Strong (81-100)."
    ),
    "checker": (
        "One of the ten audit validators. Each checks a specific signal — "
        "for example, the presence of llms.txt — and awards points if the "
        "site passes."
    ),
    "grounding": (
        "Web-search integration for an LLM call. Lets the model cite real "
        "URLs instead of hallucinating from training data."
    ),
    "hallucination": (
        "An LLM-stated fact (phone, address, services, hours) that "
        "contradicts the ground truth we crawled from the prospect's site."
    ),
    "judge": (
        "LLM-as-judge — a model (typically Claude) that reads each "
        "simulation response and scores it: did the business appear? Rank? "
        "Competitors? Hallucinations?"
    ),
    "matcher": (
        "Fuzzy-string matcher (rapidfuzz) that detects mentions of the "
        "business name, URL, phone, or address in LLM response text."
    ),
    "run_id": (
        "32-character unique ID for one workflow execution. Phases that "
        "share a run_id are chained results from the same demo session."
    ),
    "score": (
        "Audit's composite 0-100 score, summed from each of the ten "
        "checkers' earned points. Maps to a band."
    ),
    "simulate": (
        "Renders a query bank against four LLM providers (Claude, GPT, "
        "Gemini, Perplexity) with web grounding. Captures responses, "
        "citations, tokens, and cost per (query, model)."
    ),
    "vertical": (
        "Business category (plumbing, dentistry, HVAC, legal, etc.). Each "
        "vertical has a YAML config with query templates and "
        "platform-specific selectors."
    ),
}


# -- Error templates --------------------------------------------------------

ERRORS: dict[str, ErrorTemplate] = {
    "models_config_missing": {
        "happened": "Couldn't load `config/models.yaml` — the file is missing.",
        "to_do": (
            "Run `cp config/models.example.yaml config/models.yaml` (or copy "
            "the dev variant) to start from the default."
        ),
    },
    "models_config_invalid": {
        "happened": (
            "Couldn't parse `config/models.yaml` — it isn't valid YAML."
        ),
        "to_do": (
            "Open the file and check the indentation. Run `make typecheck` "
            "to catch schema issues."
        ),
    },
    "judge_model_missing": {
        "happened": (
            "The configured `analyze.judge_model` isn't in "
            "`config/models.yaml`."
        ),
        "to_do": (
            "Add the model under `models:` or change "
            "`settings.analyze.judge_model`."
        ),
    },
    "url_required": {
        "happened": "URL is required.",
        "to_do": (
            "Paste a prospect URL like `https://example-plumber.com` to "
            "start the demo."
        ),
    },
    "url_malformed": {
        "happened": (
            "That URL doesn't look right — it should start with http(s)://."
        ),
        "to_do": "Paste a full URL (e.g. `https://example.com`) and try again.",
    },
    "no_simulations_for_run": {
        "happened": "No simulations on disk for this run.",
        "to_do": "Run **Simulate** first to query the LLMs.",
    },
    "budget_cap_exceeded": {
        "happened": "Projected cost exceeds today's budget cap.",
        "to_do": (
            "Lower the model count or sample rate, or raise the cap in "
            "`config/settings.toml`."
        ),
    },
    "no_models_selected": {
        "happened": "No models selected.",
        "to_do": "Pick at least one model to query.",
    },
    "run_not_found": {
        "happened": "That run_id doesn't match any run on disk.",
        "to_do": (
            "Copy a run_id from **Run History**, or start a new demo via "
            "**Demo a Prospect URL**."
        ),
    },
    "no_simulations_yet": {
        "happened": "This run only has crawl + audit — no simulations yet.",
        "to_do": "Run simulate to query the LLMs about this prospect.",
    },
    "no_analyses_yet": {
        "happened": "This run has simulations but no analyses yet.",
        "to_do": "Run analyze to score the simulations with LLM-as-judge.",
    },
    "log_unreadable": {
        "happened": "Couldn't read today's log file.",
        "to_do": (
            "Check that `data/logs/` exists and is readable. Restart the "
            "app if needed."
        ),
    },
}


def render_error(key: str) -> str:
    """Render an error template as a single two-line markdown string.

    Returns the raw template if the key is unknown — never crashes UI on a
    typo, but a missing key is a copy bug.
    """
    tmpl = ERRORS.get(key)
    if tmpl is None:
        return f"Unknown error key `{key}` — please file a bug."
    return f"**{tmpl['happened']}**  \n{tmpl['to_do']}"


__all__ = [
    "DEMO_BUDGET_TEMPLATE",
    "DEMO_FOOTER_SESSION_TEMPLATE",
    "DEMO_NEW_DEMO_TERTIARY_CTA",
    "DEMO_PAGE_SUBTITLE",
    "DEMO_PAGE_TITLE",
    "DEMO_RETRY_CTA",
    "DEMO_RUNNING_HEADER",
    "DEMO_STEP1_ALL_FINDINGS_LABEL",
    "DEMO_STEP1_BUSINESS_FACTS_LABEL",
    "DEMO_STEP1_CONTINUE_CTA",
    "DEMO_STEP1_CRAWL_SUMMARY_LABEL",
    "DEMO_STEP1_CTA",
    "DEMO_STEP1_DONE_BANNER_TEMPLATE",
    "DEMO_STEP1_ESTIMATE",
    "DEMO_STEP1_FINDINGS_HEADER",
    "DEMO_STEP1_HEADER",
    "DEMO_STEP1_SKIP_CTA",
    "DEMO_STEP1_SUBTITLE",
    "DEMO_STEP2_CACHED_BADGE_TEMPLATE",
    "DEMO_STEP2_CONTINUE_CTA",
    "DEMO_STEP2_CTA_TEMPLATE",
    "DEMO_STEP2_DONE_BANNER_TEMPLATE",
    "DEMO_STEP2_HEADER",
    "DEMO_STEP2_MISSING_KEYS_TEMPLATE",
    "DEMO_STEP2_PER_MODEL_HEADER",
    "DEMO_STEP2_PREVIEW_CTA",
    "DEMO_STEP2_SAMPLE_INSPECTOR_LABEL",
    "DEMO_STEP2_SUBTITLE",
    "DEMO_STEP3_CTA_TEMPLATE",
    "DEMO_STEP3_DONE_BANNER_TEMPLATE",
    "DEMO_STEP3_HEADER",
    "DEMO_STEP3_NEW_DEMO_CTA",
    "DEMO_STEP3_NO_HALLUCINATIONS",
    "DEMO_STEP3_OPEN_HISTORY_CTA",
    "DEMO_STEP3_SLIDER_HELP",
    "DEMO_STEP3_SLIDER_LABEL",
    "DEMO_STEP3_SUBTITLE",
    "DEMO_STEP_LABELS",
    "ERRORS",
    "GLOSSARY",
    "MODELS_CALCULATOR_INTRO",
    "MODELS_CALCULATOR_SUBHEADER",
    "MODELS_COLUMN_HEADERS",
    "MODELS_CONFIGURED_SUBHEADER",
    "MODELS_COST_MATH",
    "MODELS_COST_MATH_LABEL",
    "MODELS_INTRO",
    "MODELS_TITLE",
    "RESUME_BUTTON_TEMPLATE",
    "RESUME_EMPTY",
    "RESUME_INTRO",
    "RESUME_TITLE",
    "RUN_HISTORY_BACK_LABEL",
    "RUN_HISTORY_COLUMN_HEADERS",
    "RUN_HISTORY_DEMO_BADGE",
    "RUN_HISTORY_EMPTY",
    "RUN_HISTORY_INSPECT_LABEL",
    "RUN_HISTORY_INTRO",
    "RUN_HISTORY_TITLE",
    "RUN_TAB_INTROS",
    "SIDEBAR_CAPTION",
    "SIDEBAR_ENTRIES",
    "SIDEBAR_SUBTITLES",
    "SIDEBAR_TITLE",
    "STATUS_LEGEND",
    "TRIGGER_ANALYZE_SUBHEADER",
    "TRIGGER_AUDIT_COST",
    "TRIGGER_AUDIT_SUBHEADER",
    "TRIGGER_CRAWL_COST",
    "TRIGGER_CRAWL_SUBHEADER",
    "TRIGGER_HEURISTIC_NOTE",
    "TRIGGER_INTRO",
    "TRIGGER_SIMULATE_SUBHEADER",
    "TRIGGER_TITLE",
    "ErrorTemplate",
    "render_error",
]
