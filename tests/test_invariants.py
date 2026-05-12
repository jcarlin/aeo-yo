"""Static invariant checks for src/aeo/ (CLAUDE.md §15).

Each test scans `src/aeo/` and asserts a single grep-able rule from §15.
Failures list `path:line` like `test_no_stubs.py`. Add new invariants as
separate test functions; keep each test focused on one rule.

Migrations and `__pycache__` are excluded.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = REPO_ROOT / "src" / "aeo"
EXCLUDED_DIRS = {"migrations", "__pycache__"}
HTTP_ALLOWLIST = {SRC / "utils" / "http.py", SRC / "utils" / "retry.py"}

_DATACLASS_NAMES = {"dataclass", "dataclasses.dataclass"}
_HTTPX_CALL_RE = re.compile(
    r"httpx\.(Client|AsyncClient)\(|httpx\.(get|post|put|delete|patch|head|request)\("
)
_UTCNOW_RE = re.compile(r"\bdatetime\.utcnow\(")
# Matches Pydantic field annotations whose name implies a filesystem location
# (e.g. `data_dir: str`, `raw_response_path: str`, `agency_logo_path: str = "..."`)
# but lets `: str | Path` and `: Path` through.
_PATH_STR_FIELD_RE = re.compile(r"^\s+(?P<name>[a-z_][a-z0-9_]*_(path|dir|file)|filename):\s*str\b")


def _iter_py_files() -> list[Path]:
    return [p for p in SRC.rglob("*.py") if not any(part in EXCLUDED_DIRS for part in p.parts)]


def _rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def _decorator_name(dec: ast.expr) -> str:
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        prefix = target.value
        parts = [target.attr]
        while isinstance(prefix, ast.Attribute):
            parts.append(prefix.attr)
            prefix = prefix.value
        if isinstance(prefix, ast.Name):
            parts.append(prefix.id)
        return ".".join(reversed(parts))
    return ""


def test_no_dataclass() -> None:
    """§15.7: All Pydantic, no dataclasses for boundary types."""
    offenders: list[str] = []
    for path in _iter_py_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            for dec in node.decorator_list:
                if _decorator_name(dec) in _DATACLASS_NAMES:
                    offenders.append(f"{_rel(path)}:{node.lineno}:{node.name}")
    assert not offenders, (
        "@dataclass in src/aeo/ (use pydantic.BaseModel — CLAUDE.md §15.7):\n  "
        + "\n  ".join(offenders)
    )


def test_no_raw_httpx_outside_utils() -> None:
    """§15.4: All external HTTP via utils/retry + utils/http; no raw httpx elsewhere."""
    offenders: list[str] = []
    for path in _iter_py_files():
        if path in HTTP_ALLOWLIST:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if _HTTPX_CALL_RE.search(line):
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert not offenders, (
        "Raw httpx outside utils/ (use aeo.utils.http + aeo.utils.retry.with_retries"
        " — CLAUDE.md §15.4):\n  " + "\n  ".join(offenders)
    )


def test_no_naive_datetime() -> None:
    """§15.10: All datetimes UTC + tz-aware; no datetime.utcnow."""
    offenders: list[str] = []
    for path in _iter_py_files():
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if _UTCNOW_RE.search(line):
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert not offenders, (
        "datetime.utcnow() is naive — use datetime.now(UTC) (CLAUDE.md §15.10):\n  "
        + "\n  ".join(offenders)
    )


def test_pydantic_path_fields_not_str() -> None:
    """§15.9: filesystem path fields on Pydantic models must be Path, not str."""
    offenders: list[str] = []
    for path in _iter_py_files():
        text = path.read_text(encoding="utf-8")
        if "BaseModel" not in text:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _PATH_STR_FIELD_RE.search(line):
                offenders.append(f"{_rel(path)}:{lineno}: {line.strip()}")
    assert not offenders, (
        "Path-shaped field typed str on Pydantic model — use pathlib.Path"
        " (CLAUDE.md §15.9):\n  " + "\n  ".join(offenders)
    )


def test_cli_no_loops() -> None:
    """§15.1: cli.py parses args and delegates; rendering loops belong in renderer modules."""
    cli_path = SRC / "cli.py"
    tree = ast.parse(cli_path.read_text(encoding="utf-8"))
    offenders: list[str] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for child in ast.walk(fn):
            if isinstance(child, ast.For | ast.AsyncFor | ast.While):
                offenders.append(
                    f"{_rel(cli_path)}:{child.lineno}: loop in {fn.name} — extract to renderer"
                )
    assert not offenders, (
        "Loops in cli.py functions (extract to a renderer module — CLAUDE.md §15.1):\n  "
        + "\n  ".join(offenders)
    )
