# Code Checker

A web application for conducting Python coding assessments in a classroom setting.
Students solve tasks in a fullscreen browser session; code is graded automatically in a sandboxed container.

## Quick Start

### Requirements

- Docker Desktop (with WSL2 on Windows)
- Git

### Start the stack

```bash
cp .env.example .env
docker compose up -d --build
```

### Stop the stack

```bash
docker compose down
```

To also remove data volumes:

```bash
docker compose down -v
```

### Run database migrations

```bash
docker compose exec api alembic upgrade head
```

### Build the sandbox image

The sandbox image must be built separately before grading will work:

```bash
docker build -t code-checker-sandbox ./backend/sandbox
```

This builds the `code-checker-sandbox:latest` image used for running student code.
Run this once after cloning and after any changes to `backend/sandbox/runner.py`.

### Run backend tests

Non-grading tests (scoring, AST checker, API):

```bash
docker compose exec api pytest
```

Integration tests that run real sandbox containers (requires sandbox image):

```bash
docker compose exec worker pytest tests/test_grading.py
```

### Run frontend build (after npm install)

```bash
cd frontend
npm install
npm run build
npm run lint
npm test
```

### Run end-to-end tests (stack must be running)

```bash
cd frontend
npx playwright test
```

## Create the first admin

> Note: The CLI will be added in Step 1.

```bash
docker compose exec api python -m app.cli create-admin admin@example.com password
```

## Seed sample data

> Note: The seed command will be added in Step 1.

```bash
docker compose exec api python -m app.cli seed
```

## View logs

```bash
docker compose logs -f api worker
```

## Architecture

```
Browser → nginx (port 80)
            ├── /         → frontend static files
            └── /api/     → FastAPI (api:8000)
                              ├── PostgreSQL 16
                              └── RabbitMQ → Celery worker (4 processes)
                                               └── Docker sandbox containers
```

## Services

| Service   | Purpose                              |
|-----------|--------------------------------------|
| postgres  | Primary database (PostgreSQL 16)     |
| rabbitmq  | Message broker (RabbitMQ 3)          |
| api       | FastAPI backend                      |
| worker    | Celery worker, 4 processes           |
| beat      | Celery beat scheduler (30 s jobs)    |
| nginx     | Serves frontend, proxies /api        |

## Environment Variables

See `.env.example` for all required configuration. Never commit `.env` with real secrets.
