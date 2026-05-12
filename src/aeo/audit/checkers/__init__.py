"""Audit checker registry.

Each checker module exposes:
    CHECKER_ID: str
    POINTS_POSSIBLE: float
    def check(crawl: CrawlResult) -> CheckResult
"""
