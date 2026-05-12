"""Externalized prompt loader for the analyze phase (CLAUDE.md §15.8).

`load_prompt(name, **vars)` reads `prompts/{name}.md` colocated with this
module and substitutes `{placeholders}` via `str.format_map`. Missing
placeholders raise `KeyError` rather than landing in the prompt sent to the
judge — that's the only safe failure mode for a templating layer that drives
billable LLM calls.

No Jinja2 / no escaping. Prompts are author-controlled, not user-input. If a
prompt ever needs conditionals or loops, revisit the templating choice.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

_PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str, **vars: Any) -> str:
    """Render `prompts/{name}.md` with `{placeholders}` filled from kwargs.

    Raises FileNotFoundError if the prompt file is missing, and KeyError if any
    `{placeholder}` in the template was not provided in `vars`.
    """
    path = _PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"prompt not found: {path} ({name!r})")
    template = path.read_text(encoding="utf-8")
    return template.format_map(_StrictDict(vars))


class _StrictDict(dict[str, Any]):
    """`format_map` mapping that raises a clear `KeyError(name)` for missing keys.

    Without this, `str.format_map` raises `KeyError('name')` whose repr is the
    quoted name — fine, but we want the exception message to be the bare name
    so test matchers like `match="phone_match_bool"` work cleanly.
    """

    def __missing__(self, key: str) -> str:
        raise KeyError(key)


__all__ = ["load_prompt"]
