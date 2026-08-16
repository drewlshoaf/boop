.PHONY: up down logs seed test lint migrate

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f api worker

seed:
	docker compose exec api python -m app.seed

test:
	docker compose run --rm --build --no-deps -e DATABASE_URL=sqlite+aiosqlite:///:memory: api sh -c "pip install -e '.[dev]' && pytest -q"

lint:
	docker compose run --rm --build --no-deps api sh -c "pip install -e '.[dev]' && ruff check app tests migrations"

migrate:
	docker compose exec api alembic upgrade head
