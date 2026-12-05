.PHONY: test lint dev-gateway dev-dashboard up down bench

dev-gateway:
	cd apps/gateway && uvicorn app.main:app --reload --port 8000

dev-dashboard:
	cd apps/dashboard && npm run dev

test:
	cd apps/gateway && pytest -v

lint:
	cd apps/gateway && ruff check app tests

bench:
	cd apps/gateway && python benchmarks/run_benchmark.py

up:
	docker compose up --build -d

down:
	docker compose down
