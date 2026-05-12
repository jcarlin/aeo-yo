"""Provider-specific LLM clients.

Each concrete client inherits from `ModelClient`, validates its credentials
at construction time, and converts a `Query` into a fully-populated
`ModelResponse` with citations, cost, and a snapshot blob on disk.
"""

from __future__ import annotations

from aeo.simulate.models.base import ModelClient

__all__ = ["ModelClient"]
