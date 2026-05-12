"""End-to-end analyze for one run.

Loads simulations + business + facts from the DB, fans out matcher and the
deterministic hallucination detector synchronously per simulation, fans out
the LLM judge calls in parallel (semaphore-bounded), then persists the
results in one transaction via `persist_analyses`.

Sampling: `--judge-sample-rate=0.5` keeps cost down on big runs. The RNG is
seeded by `sha256(run_id)` so a re-run sees the same split. Non-sampled
simulations still produce an AnalysisRow — heuristic-only, `judge_model="none"`,
`judge_cost_usd=0` — so the "every simulation row has a corresponding analyses
row" gate (PLAN.md line 465) is satisfied regardless of sample rate.
"""

from __future__ import annotations

import asyncio
import hashlib
import random
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from aeo.analyze.hallucination import detect
from aeo.analyze.matcher import match
from aeo.analyze.persist import persist_analyses
from aeo.analyze.prompts import load_prompt
from aeo.config import settings
from aeo.observe.costs import aggregate_run_cost, log_spend
from aeo.observe.logging import bind_run_id, get_logger
from aeo.persist.db import get_session
from aeo.persist.models import (
    BusinessRow,
    CrawlRow,
    RunRow,
    SimulationRow,
)
from aeo.simulate.models.judge import JudgeClient
from aeo.types.analyze import (
    AnalyzeResult,
    Hallucination,
    MatchResult,
    QueryAnalysis,
)
from aeo.types.business import BusinessFacts, BusinessProfile, Location
from aeo.types.simulate import Citation, ModelResponse

log = get_logger(__name__)

JudgeClientFactory = Callable[[], JudgeClient]
SessionFactory = Callable[[], AbstractContextManager[Session]]

_HEURISTIC_JUDGE_MODEL = "none"


class AnalyzeRunNotFound(Exception):
    """`run_analyze --run-id X` was invoked but no run row exists for X."""


async def run_analyze_for_run(
    *,
    run_id: str,
    judge_sample_rate: float = 1.0,
    judge_client_factory: JudgeClientFactory | None = None,
    session_factory: SessionFactory = get_session,
) -> AnalyzeResult:
    """Drive the analyze stage for `run_id`. Persists analyses; returns summary."""
    with bind_run_id(run_id, module="analyze.runner"):
        log.info(
            "analyze_run_starting",
            judge_sample_rate=judge_sample_rate,
            has_judge_client=judge_client_factory is not None,
        )
        with session_factory() as session:
            sims = _load_simulations(session, run_id)
            if not sims:
                log.info("analyze_complete", n_judged=0, n_heuristic_only=0)
                return AnalyzeResult(run_id=run_id)

            business = _load_business(session, run_id)
            facts = _load_facts(session, run_id)

            sample = _seeded_sample(
                n=len(sims), rate=judge_sample_rate, run_id=run_id
            )
            judge_client = (
                judge_client_factory()
                if (judge_client_factory is not None and sum(sample) > 0)
                else None
            )

            sem = asyncio.Semaphore(settings.simulate.concurrency)
            tasks = [
                _per_simulation(
                    index=i,
                    sim=sim,
                    business=business,
                    facts=facts,
                    judge_this=bool(sample[i]) and judge_client is not None,
                    judge_client=judge_client,
                    run_id=run_id,
                    sem=sem,
                )
                for i, sim in enumerate(sims)
            ]
            outcomes = await asyncio.gather(*tasks)

            analyses: list[QueryAnalysis] = []
            simulation_ids: list[int] = []
            errors: list[str] = []
            n_judged = 0
            n_heuristic = 0
            judge_cost_total = Decimal("0")

            for sim, outcome in zip(sims, outcomes, strict=True):
                analyses.append(outcome.analysis)
                simulation_ids.append(sim.id)
                judge_cost_total += outcome.cost
                if outcome.error is not None:
                    errors.append(outcome.error)
                if outcome.analysis.judge_model == _HEURISTIC_JUDGE_MODEL:
                    n_heuristic += 1
                else:
                    n_judged += 1

            persist_analyses(
                session=session,
                run_id=run_id,
                analyses=analyses,
                simulation_ids=simulation_ids,
                business=business,
            )

            # Cost discipline (CLAUDE.md §6): RunRow.cost_total_usd must reflect
            # the *current* sum of simulation + judge spend after analyze runs.
            run = session.get(RunRow, run_id)
            if run is not None:
                run.cost_total_usd = aggregate_run_cost(session, run_id)
                session.flush()

            log.info(
                "analyze_complete",
                n_judged=n_judged,
                n_heuristic_only=n_heuristic,
                judge_cost_usd=str(judge_cost_total),
                errors=len(errors),
            )

            return AnalyzeResult(
                run_id=run_id,
                analyses=analyses,
                judge_cost_usd=judge_cost_total,
                n_judged=n_judged,
                n_heuristic_only=n_heuristic,
                errors=errors,
            )


class _Outcome:
    """Per-simulation result bundle. Local-only — not a cross-module boundary."""

    __slots__ = ("analysis", "cost", "error")

    def __init__(self, analysis: QueryAnalysis, cost: Decimal, error: str | None):
        self.analysis = analysis
        self.cost = cost
        self.error = error


async def _per_simulation(
    *,
    index: int,
    sim: SimulationRow,
    business: BusinessProfile,
    facts: BusinessFacts,
    judge_this: bool,
    judge_client: JudgeClient | None,
    run_id: str,
    sem: asyncio.Semaphore,
) -> _Outcome:
    response = _sim_to_response(sim)
    match_result = match(response, business, facts)
    deterministic_halls = detect(response, facts)

    if not judge_this or judge_client is None:
        return _Outcome(
            analysis=_heuristic_only_analysis(match_result, deterministic_halls),
            cost=Decimal("0"),
            error=None,
        )

    async with sem:
        try:
            prompt = _render_judge_prompt(
                business=business,
                facts=facts,
                response=response,
                match_result=match_result,
            )
            judged, cost, in_tok, out_tok = await judge_client.judge(
                prompt, run_id=run_id
            )
        except Exception as e:  # noqa: BLE001 — collected, not silenced
            log.warning(
                "analyze_judge_call_failed",
                index=index,
                model_id=sim.model_id,
                query_hash=sim.query_hash,
                error=str(e),
            )
            return _Outcome(
                analysis=_heuristic_only_analysis(match_result, deterministic_halls),
                cost=Decimal("0"),
                error=str(e),
            )

    merged = _merge_judge_with_heuristics(judged, deterministic_halls)
    log_spend(
        run_id=run_id,
        kind="judge",
        model_id=judge_client.model_id,
        provider="anthropic",
        cost_usd=cost,
        input_tokens=in_tok,
        output_tokens=out_tok,
    )
    log.info(
        "analyze_judge_call_persisted",
        index=index,
        model_id=sim.model_id,
        query_hash=sim.query_hash,
        cost_usd=str(cost),
    )
    return _Outcome(analysis=merged, cost=cost, error=None)


def _sim_to_response(sim: SimulationRow) -> ModelResponse:
    """Reconstruct a `ModelResponse` shape from a persisted SimulationRow.

    SQLite strips tz info on `DateTime(timezone=True)` round-trip; coerce
    `run_at` back to UTC so ModelResponse (`AwareDatetime`) accepts it.
    """
    citations = [Citation(**c) for c in (sim.citations_json or [])]
    run_at = sim.run_at if sim.run_at.tzinfo is not None else sim.run_at.replace(tzinfo=UTC)
    return ModelResponse(
        model_id=sim.model_id,
        provider=sim.provider,  # type: ignore[arg-type]
        query=sim.query,
        query_hash=sim.query_hash,
        response_text=sim.response_text,
        citations=citations,
        grounded=sim.grounded,
        input_tokens=sim.input_tokens,
        output_tokens=sim.output_tokens,
        cost_usd=sim.cost_usd,
        latency_ms=sim.latency_ms,
        raw_response_path=Path(sim.raw_response_path or "/dev/null"),
        run_at=run_at,
        raw={},
    )


def _load_simulations(session: Session, run_id: str) -> list[SimulationRow]:
    return (
        session.query(SimulationRow)
        .filter_by(run_id=run_id)
        .order_by(SimulationRow.id.asc())
        .all()
    )


def _load_business(session: Session, run_id: str) -> BusinessProfile:
    run = session.get(RunRow, run_id)
    if run is None:
        raise AnalyzeRunNotFound(f"no run row for run_id={run_id!r}")
    biz = session.get(BusinessRow, run.business_id)
    if biz is None:
        raise AnalyzeRunNotFound(f"run {run_id!r} references missing business row")
    return BusinessProfile(
        domain=biz.domain,
        name=biz.name,
        vertical=biz.vertical,
        location=Location(city=biz.city, state=biz.state, country=biz.country),
        phone=biz.phone,
        address=biz.address,
    )


def _load_facts(session: Session, run_id: str) -> BusinessFacts:
    """Reconstruct BusinessFacts from CrawlRow.metadata_json (if a crawl exists)."""
    crawl = session.query(CrawlRow).filter_by(run_id=run_id).first()
    if crawl is None:
        return BusinessFacts()
    facts_dict = (crawl.metadata_json or {}).get("business_facts") or {}
    return BusinessFacts(**facts_dict)


def _seeded_sample(*, n: int, rate: float, run_id: str) -> list[bool]:
    """Reproducible per-`run_id` sample mask. Always returns length `n`."""
    if n == 0:
        return []
    if rate >= 1.0:
        return [True] * n
    if rate <= 0.0:
        return [False] * n
    digest = hashlib.sha256(run_id.encode("utf-8")).digest()
    seed = int.from_bytes(digest[:8], "big")
    rng = random.Random(seed)
    return [rng.random() < rate for _ in range(n)]


def _render_judge_prompt(
    *,
    business: BusinessProfile,
    facts: BusinessFacts,
    response: ModelResponse,
    match_result: MatchResult,
) -> str:
    import json

    citations_render = (
        "\n".join(
            f"{i + 1}. {c.url or ''} ({c.title or ''})"
            for i, c in enumerate(response.citations)
        )
        or "(no citations)"
    )
    schema = json.dumps(_judge_output_schema_summary())
    return load_prompt(
        "judge",
        business_name=business.name,
        business_domain=business.domain,
        business_phone=business.phone or facts.phone or "(unknown)",
        business_address=business.address or facts.address or "(unknown)",
        query=response.query,
        response_text=response.response_text,
        citations=citations_render,
        name_match_score=f"{match_result.name_match_score:.1f}",
        url_match_bool=str(match_result.url_match).lower(),
        phone_match_bool=str(match_result.phone_match).lower(),
        json_schema=schema,
    )


def _judge_output_schema_summary() -> dict[str, object]:
    """Minimal JSON-schema summary embedded in the prompt for the LLM's reference.

    The host-validated truth lives in `JudgeClient`'s `tool_use` schema; this
    is purely informational for the model author who reads the prompt.
    """
    return {
        "type": "object",
        "required": [
            "appeared",
            "appearance_confidence",
            "citation_type",
            "context_accuracy",
            "sentiment",
        ],
        "properties": {
            "appeared": {"type": "boolean"},
            "appearance_confidence": {"type": "number", "minimum": 0, "maximum": 1},
        },
    }


def _heuristic_only_analysis(
    match_result: MatchResult, hallucinations: list[Hallucination]
) -> QueryAnalysis:
    """Build a heuristic-only `QueryAnalysis` for non-sampled simulations."""
    appeared = (
        match_result.name_match_score >= 85.0
        or match_result.url_match
        or match_result.phone_match
    )
    if match_result.url_match:
        citation_type = "source_link"
    elif appeared:
        citation_type = "named_in_prose"
    else:
        citation_type = "none"
    return QueryAnalysis(
        appeared=appeared,
        appearance_confidence=min(match_result.name_match_score / 100.0, 1.0)
        if appeared
        else 0.05,
        rank=None,
        citation_type=citation_type,
        context_snippet="",
        context_accuracy="unverifiable",
        sentiment="none",
        competitors_mentioned=[],
        hallucinations=hallucinations,
        judge_reasoning="heuristic-only (judge sampled out)",
        judge_model=_HEURISTIC_JUDGE_MODEL,
        judge_cost_usd=Decimal("0"),
    )


def _merge_judge_with_heuristics(
    judged: QueryAnalysis, deterministic: list[Hallucination]
) -> QueryAnalysis:
    """Union deterministic hallucinations onto the judge's verdict.

    The deterministic detector is precision-tuned (regex + ground truth) so
    its hits are kept verbatim; the judge may add more (e.g. semantic
    inconsistencies the regex can't catch).
    """
    if not deterministic:
        return judged
    existing_keys = {(h.claim_type, h.llm_claim) for h in judged.hallucinations}
    extras = [
        h for h in deterministic if (h.claim_type, h.llm_claim) not in existing_keys
    ]
    if not extras:
        return judged
    return judged.model_copy(update={"hallucinations": [*judged.hallucinations, *extras]})


__all__ = ["AnalyzeRunNotFound", "run_analyze_for_run"]
