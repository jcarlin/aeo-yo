# aeo

Agentic Engine Optimization platform — audits SMB websites for visibility in LLM-driven search, simulates queries across Claude/GPT/Perplexity/Gemini, generates deploy-ready remediation assets, and produces sales-grade PDF reports.

See `AEO-Platform-PRD.md` for the build spec and `docs/PLAN.md` for the phased implementation plan.

## Bootstrap

Requires:
- macOS or Linux
- Python 3.12+ (uv will install if needed)
- [`uv`](https://docs.astral.sh/uv/) 0.7+

One-shot:

```bash
./scripts/setup.sh
```

Or manually:

```bash
uv sync --all-groups
uv run playwright install chromium
cp .env.example .env  # fill in API keys
cp config/settings.dev.toml.example config/settings.dev.toml
uv run alembic upgrade head
uv run aeo --help
```

## Phase status

The build progresses through phases tracked in `docs/PLAN.md`. Current phase: **Phase 0 — Foundation**.

Phase 0 ships the project skeleton: deps, persistence, observability, all Pydantic type contracts, and the CLI shell. No business logic yet — that arrives in Phase 1 (crawl + audit).
