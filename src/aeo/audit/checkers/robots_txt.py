"""robots.txt checker (10 pts, PRD §8.2).

Scoring (sums to 10):
    3 — file exists at /robots.txt
    5 — does not block any of the named AI bots (1pt per bot not blocked):
        GPTBot, ClaudeBot, PerplexityBot, Google-Extended, OAI-SearchBot
    1 — `Sitemap:` directive present
    1 — at least one explicit `Allow` rule (signals an intentional, curated file)

A wildcard `User-agent: * Disallow: /` blocks every AI bot too.
"""

from __future__ import annotations

from aeo.types.audit import CheckResult, CheckStatus, Finding
from aeo.types.crawl import CrawlResult

CHECKER_ID = "robots_txt"
POINTS_POSSIBLE = 10.0

NAMED_AI_BOTS: tuple[str, ...] = (
    "GPTBot",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
    "OAI-SearchBot",
)


def check(crawl: CrawlResult) -> CheckResult:
    content = crawl.robots_txt_content
    if content is None:
        return CheckResult(
            checker_id=CHECKER_ID,
            points_earned=0.0,
            points_possible=POINTS_POSSIBLE,
            status="fail",
            findings=[
                Finding(
                    severity="error",
                    message="robots.txt is missing — AI crawlers can't discover allow rules.",
                    remediation_hint=(
                        "Publish a robots.txt at the site root with explicit Allow rules "
                        "for GPTBot, ClaudeBot, PerplexityBot, Google-Extended, OAI-SearchBot."
                    ),
                )
            ],
            raw_evidence={"present": False},
        )

    findings: list[Finding] = []
    points = 3.0  # file exists

    rules = _parse_robots(content)
    blocked = _blocked_ai_bots(rules)
    points += float(len(NAMED_AI_BOTS) - len(blocked))
    for bot in blocked:
        findings.append(
            Finding(
                severity="error",
                message=f"robots.txt blocks {bot}.",
                remediation_hint=f"Remove the Disallow rule for {bot} (or User-agent: *).",
            )
        )

    has_sitemap = any(line.lower().startswith("sitemap:") for line in content.splitlines())
    if has_sitemap:
        points += 1.0
    else:
        findings.append(
            Finding(
                severity="warn",
                message="robots.txt does not reference a Sitemap.",
                remediation_hint="Append `Sitemap: https://<domain>/sitemap.xml` to robots.txt.",
            )
        )

    has_explicit_allow = any(_directive(line)[0] == "allow" for line in content.splitlines())
    if has_explicit_allow:
        points += 1.0
    else:
        findings.append(
            Finding(
                severity="warn",
                message="robots.txt has no explicit Allow rules.",
                remediation_hint=(
                    "Add explicit `Allow: /` directives under each AI bot user-agent group."
                ),
            )
        )

    status = _status_from_points(points)
    return CheckResult(
        checker_id=CHECKER_ID,
        points_earned=points,
        points_possible=POINTS_POSSIBLE,
        status=status,
        findings=findings,
        raw_evidence={
            "present": True,
            "blocked_ai_bots": list(blocked),
            "has_sitemap": has_sitemap,
            "has_explicit_allow": has_explicit_allow,
        },
    )


def _parse_robots(content: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Group rules by user-agent. Returns [(user_agent, [(directive, value), ...]), ...]."""
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    current_ua: str | None = None
    current_rules: list[tuple[str, str]] = []
    for line in content.splitlines():
        directive, value = _directive(line)
        if directive == "user-agent":
            if current_ua is not None:
                groups.append((current_ua, current_rules))
            current_ua = value
            current_rules = []
        elif directive in ("allow", "disallow") and current_ua is not None:
            current_rules.append((directive, value))
    if current_ua is not None:
        groups.append((current_ua, current_rules))
    return groups


def _directive(line: str) -> tuple[str, str]:
    stripped = line.split("#", 1)[0].strip()
    if ":" not in stripped:
        return ("", "")
    name, _, value = stripped.partition(":")
    return (name.strip().lower(), value.strip())


def _blocked_ai_bots(
    groups: list[tuple[str, list[tuple[str, str]]]],
) -> list[str]:
    """Return the subset of NAMED_AI_BOTS that are blocked by any matching group."""
    blocked: list[str] = []
    for bot in NAMED_AI_BOTS:
        if _is_bot_blocked(bot, groups):
            blocked.append(bot)
    return blocked


def _is_bot_blocked(bot: str, groups: list[tuple[str, list[tuple[str, str]]]]) -> bool:
    """A bot is blocked if it (or `*`) has `Disallow: /` (or `Disallow:` blanket)
    AND no explicit `Allow: /` rule overrides it within the same group."""
    bot_lower = bot.lower()
    bot_specific_blocks = False
    wildcard_blocks = False
    bot_specific_allows = False
    for ua, rules in groups:
        ua_lower = ua.lower()
        if ua_lower not in (bot_lower, "*"):
            continue
        disallows = [v for d, v in rules if d == "disallow" and _is_blanket_disallow(v)]
        allows = [v for d, v in rules if d == "allow" and v == "/"]
        if ua_lower == bot_lower:
            if disallows and not allows:
                bot_specific_blocks = True
            if allows:
                bot_specific_allows = True
        elif ua_lower == "*" and disallows and not allows:
            wildcard_blocks = True
    if bot_specific_allows:
        return False
    return bot_specific_blocks or wildcard_blocks


def _is_blanket_disallow(value: str) -> bool:
    """A `Disallow:` line that blocks the entire site.

    Per the robots.txt spec, an empty `Disallow:` cancels parent rules (allow
    all). Only `Disallow: /` is a blanket block.
    """
    return value == "/"


def _status_from_points(points: float) -> CheckStatus:
    if points >= POINTS_POSSIBLE:
        return "pass"
    if points >= POINTS_POSSIBLE * 0.6:
        return "warn"
    return "fail"
