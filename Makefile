.PHONY: dev test lint format migrate docker-up docker-down install

install:
	pip install -r requirements.txt -r requirements-dev.txt

dev:
	uvicorn app.main:create_app --factory --reload

test:
	pytest --cov=app -v

lint:
	ruff check app/ tests/

format:
	ruff format app/ tests/

migrate:
	alembic upgrade head

docker-up:
	docker compose up -d

docker-down:
	docker compose down

docker-build:
	docker compose build
