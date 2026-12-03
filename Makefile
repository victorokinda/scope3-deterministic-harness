.PHONY: setup lock lint typecheck test test-arch ui

setup:
	uv sync --extra dev --extra ingestion --extra extraction --extra ui

lock:
	uv lock

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

typecheck:
	uv run python -m mypy src/calculator src/models

test:
	uv run pytest -q

test-arch:
	uv run pytest tests/arch/test_deterministic_divide.py -q

ui:
	uv run streamlit run src/ui/app.py
