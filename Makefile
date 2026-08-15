.PHONY: install demo test lint serve docker-build docker-run

install:
	pip install -e ".[dev]"

demo:
	python scripts/demo.py

test:
	pytest -v --cov=amlgraph --cov-report=term-missing

lint:
	ruff check src tests

serve:
	uvicorn amlgraph.api.main:app --reload --port 8004

docker-build:
	docker build -t amlgraph:local .

docker-run:
	docker compose up --build
