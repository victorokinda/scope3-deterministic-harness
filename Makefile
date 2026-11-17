.PHONY: setup lock lint typecheck test test-arch ui ablation

setup:
	uv sync --all-extras

lock:
	uv lock

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

typecheck:
	uv run python -m mypy src

test:
	uv run pytest -q

test-arch:
	uv run pytest tests/arch/test_deterministic_divide.py -q

ui:
	@test -f src/ui/app.py || (echo "Phase 6 UI is not implemented yet; follow specs/prompts/phase_6_hitl_ui_and_ablation.md"; exit 2)
	uv run streamlit run src/ui/app.py

ablation:
	@test -f src/evaluation/runner.py || (echo "Evaluation runner is not implemented yet; follow specs/prompts/phase_6_hitl_ui_and_ablation.md"; exit 2)
	uv run scope3-harness evaluate --offline --config A --split synthetic
	uv run scope3-harness evaluate --offline --config B --split synthetic
	uv run scope3-harness evaluate --offline --config C --split synthetic
	uv run scope3-harness evaluate --offline --config D --split synthetic
