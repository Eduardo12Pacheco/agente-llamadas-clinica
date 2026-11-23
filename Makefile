.PHONY: install lock lint format typecheck test gate build clean

install:
	uv sync --locked

lock:
	uv lock

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

typecheck:
	uv run mypy --strict src

test:
	uv run pytest -m "not e2e and not docker and not audio and not slow and not hardware"

gate:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy --strict src
	uv run lint-imports
	uv lock --check
	uv run pytest -m "not e2e and not docker and not audio and not slow and not hardware" \
		--cov=clinic_voice_agent --cov-fail-under=85 -q

build:
	uv build

clean:
	rm -rf build dist .pytest_cache .mypy_cache .ruff_cache .hypothesis htmlcov .coverage
