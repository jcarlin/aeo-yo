"""LLM simulation module — query bank, providers, runner.

Phase 3 entry point. Builds queries from vertical YAML templates, fans them
out across configured LLM providers (Claude, GPT, Perplexity, Gemini) with
web grounding, persists raw responses as snapshots and structured rows.
"""
