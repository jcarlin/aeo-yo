.DEFAULT_GOAL := help
.PHONY: help bootstrap test lint typecheck check clean migrate live-record gitleaks

help: ## Show available targets
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

bootstrap: ## One-shot dev environment setup
	./scripts/setup.sh

test: ## Run tests (VCR replay mode; no live calls)
	uv run pytest -q

test-cov: ## Run tests with coverage report
	uv run pytest --cov --cov-report=term-missing --cov-report=html

lint: ## Run ruff lint + format check
	uv run ruff check src tests
	uv run ruff format --check src tests

format: ## Auto-format with ruff
	uv run ruff format src tests
	uv run ruff check --fix src tests

typecheck: ## Run mypy strict
	uv run mypy src/aeo

check: lint typecheck test gitleaks ## Run all gates (lint + types + tests + secret scan)

gitleaks: ## Scan full git history for leaked secrets
	@command -v gitleaks >/dev/null 2>&1 || { \
		echo "gitleaks not installed. Install: brew install gitleaks"; \
		exit 1; \
	}
	gitleaks git --no-banner --config .gitleaks.toml

migrate: ## Run alembic upgrade head
	uv run alembic upgrade head

migrate-roundtrip: ## Verify upgrade/downgrade/upgrade round-trip
	uv run alembic upgrade head
	uv run alembic downgrade base
	uv run alembic upgrade head

clean: ## Remove caches and build artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage build dist *.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

live-record: ## Refresh VCR cassettes with LIVE API calls (cost-gated)
	@if [ "$$LIVE" != "1" ]; then \
		echo "Set LIVE=1 to confirm you want to make REAL API calls and spend money."; \
		echo "Example: make live-record LIVE=1"; \
		exit 1; \
	fi
	@echo "Recording VCR cassettes against live APIs. Costs apply."
	VCR_RECORD_MODE=new_episodes uv run pytest -m live -v
