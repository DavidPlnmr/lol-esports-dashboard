.PHONY: help install up down dashboard test lint fmt
.DEFAULT_GOAL := help

help: ## List commands
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

install: ## Install dependencies (including dev tools)
	uv sync --group dev

up: ## Start PostgreSQL and pgAdmin
	docker compose up -d

down: ## Stop PostgreSQL and pgAdmin (data is kept)
	docker compose down

dashboard: ## Run the Streamlit dashboard
	uv run streamlit run dashboard/app.py

test: ## Run the tests
	uv run pytest -q

lint: ## Check style (ruff)
	uv run ruff check src dashboard tests
	uv run ruff format --check src dashboard tests

fmt: ## Fix style automatically
	uv run ruff check --fix src dashboard tests
	uv run ruff format src dashboard tests
