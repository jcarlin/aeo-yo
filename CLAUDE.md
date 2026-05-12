# CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

---

## 5. AEO Engineering Invariants

Project-specific rules for the AEO Platform (PRD §15). Non-negotiable.

1. **No business logic in `cli.py`.** CLI only handles argument parsing and calls module functions. All logic in modules.
2. **No `try: except Exception: pass`.** Every exception is either handled meaningfully or propagated.
3. **No mutable default arguments. No `from x import *`.**
4. **All external HTTP calls use the `retry` utility from `utils/retry.py`.** No raw `httpx` calls outside `utils/http.py`.
5. **All LLM calls go through `simulate/models/` clients.** No direct SDK calls elsewhere.
6. **All persistence through SQLAlchemy ORM.** No raw SQL except in migrations.
7. **All Pydantic, no dataclasses** for any data crossing module boundaries.
8. **All prompts externalized to `.md` files.** No prompt strings in Python.
9. **All paths are `pathlib.Path`, never strings.**
10. **All datetimes UTC, ISO 8601, timezone-aware.**

### Stub guardrails
- No function body that is just `pass` or `...` in `src/aeo/`.
- No `raise NotImplementedError` in `src/aeo/`.
- These patterns are enforced by `tests/test_no_stubs.py`. Exceptions:
  - `cli.py` subcommands declared before their owning phase may `raise typer.Exit(code=2)` with a clear "implemented in phase N" message — this is CLI scaffolding, not module stubbing.
  - Abstract methods (`@abstractmethod`) may have a `...` body — that's the protocol contract.

### Build/cost discipline
- Set `AEO_ENV=dev` for local iteration. It loads `config/settings.dev.toml` (tiny budget caps) and `config/models.dev.yaml` (cheap models).
- Every command does pre-flight cost projection. `--yes` skips the prompt; `--force` overrides budget caps.
- LLM tests use VCR cassettes by default. Refresh via `make live-record LIVE=1`.
