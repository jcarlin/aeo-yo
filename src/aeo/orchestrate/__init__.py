"""LangGraph workflow + checkpointer.

PRD §8.8. Initial DAG (Phase 1): [start] -> [crawl] -> [end].
SQLite-backed checkpointer enables `aeo resume --run-id X`.
"""
