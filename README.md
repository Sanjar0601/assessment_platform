# Code Checker

A web app where students solve Python tasks in a fullscreen browser session.
Code is graded automatically in a sandboxed Docker container.

## Requirements

- Docker Desktop with WSL2 (Windows) or Docker Engine (Linux)
- Port 80 must be free

## Quick start

1. Clone the repo
2. Copy `.env.example` to `.env` (edit SECRET_KEY in production)
3. Build the sandbox image:
   ```
   docker build -t code-checker-sandbox ./backend/sandbox
   ```
4. Start everything:
   ```
   docker compose up -d --build
   ```
5. Run database migrations:
   ```
   docker compose exec api alembic upgrade head
   ```
6. Create the first admin:
   ```
   docker compose exec api python -m app.cli create-admin admin@example.com yourpassword
   ```
7. Load sample data:
   ```
   docker compose exec api python -m app.cli seed
   ```
8. Open http://localhost in Chrome or Edge

## Classroom firewall

Allow inbound TCP on port 80 from the classroom subnet in Windows Defender Firewall.

## Running tests

```
docker compose exec api pytest                   # all backend tests
docker compose exec worker pytest tests/test_grading.py  # sandbox tests (uses Docker)
cd frontend && npm test                          # frontend unit tests (vitest)
```

## Running the load test

First create the load-test admin account (one time):

```
docker compose exec api python -m app.cli create-admin loadtest-admin@example.com loadtest1234
```

Then run the load test:

```
docker compose exec api python tests/load_test.py
```

## Stopping

```
docker compose down          # keep data
docker compose down -v       # wipe everything
```

## Backup

```
docker compose exec postgres pg_dump -U app app > backup.sql
```

## Restore

```
cat backup.sql | docker compose exec -T postgres psql -U app app
```
