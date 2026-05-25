# Chatflow Backend (Public Portfolio Version)

Chatflow is a FastAPI backend for automated customer support across WhatsApp and Instagram.
This repository is a **sanitized public version** intended for portfolio and technical review.

## Highlights

- Layered architecture (API, services, domain, repositories, integrations)
- FastAPI + SQLAlchemy 2.x + PostgreSQL
- Webhook pipelines for WhatsApp and Instagram
- Conversation, session, and message persistence
- Template-based reply routing
- Human handoff support
- Admin endpoints for templates/settings
- Structured logging and typed exceptions
- App factory pattern (`create_app`) to reduce import side effects

## Tech Stack

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy 2.x
- Pydantic v2
- Alembic
- Pytest

## Project Structure

```text
app/
  core/
  api/
    routers/
  services/
  domain/
  repositories/
  integrations/
  main.py
alembic/
tests/
```

## Local Setup

1. Create environment file from template:

```bash
cp .env.example .env
```

2. Start dependencies:

```bash
docker compose up -d postgres
```

3. Create virtual environment and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

4. Run migrations:

```bash
alembic upgrade head
```

5. Start the API:

```bash
uvicorn app.main:create_app --factory --reload
```

## Health Endpoints

- `GET /health`
- `GET /health/ready`

## Testing

```bash
pytest -q
```

## Security Notes

- No private production credentials are included in this repository.
- `.env` is ignored and should never be committed.
- Use strong secrets for tokens and webhook verification values.

## Roadmap Ideas

- Multi-tenant tenant resolution by credential/token
- RBAC/Auth hardening for admin routes
- Outbox/event bus for async sending and retries
- Message idempotency by external message id
- Observability with tracing and metrics

## License

MIT
