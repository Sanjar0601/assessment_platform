# Decisions

Assumptions made where SPEC.md was unclear. The owner reviews this file at the end.

Format for new entries:

```
## <short title>
- Unclear: what SPEC.md did not say
- Chose: what was done
- Why: one line
```

## Decided before the build started

- Submit feedback: theoretical tasks show the error; algorithm tasks show "X of Y tests passed".
- Strike counter resets to 0 on restore.
- Auto-submit at timer expiry counts as an attempt.
- A fully passed task locks.
- Staying away: every further 30 s out of fullscreen or focus is another strike.
- Time bands fall linearly between best, average and worst; 40 after worst.
- No second-monitor check. No PIN for students.

## Step 0: Scaffold

## pytest-asyncio event loop scoping
- Unclear: SPEC/PLAN did not say how to handle the pytest-asyncio session vs function loop issue with SQLAlchemy async engines.
- Chose: Use `NullPool` for all test DB connections so SQLAlchemy never caches connections across event loops. Schema creation runs via `asyncio.run()` in a sync session-scoped fixture. Dependency override is set at module level in conftest.py.
- Why: NullPool + asyncio.run() is the simplest pattern that avoids "Future attached to a different loop" errors with pytest-asyncio 1.x.

## Backend bind mount
- Unclear: SPEC/PLAN did not specify whether to use bind mounts for the backend source.
- Chose: Mount `./backend:/app` for api, worker, and beat services so code changes are immediately visible without a rebuild.
- Why: Uvicorn runs with `--reload` and pytest reads the latest source; rebuilding for every test iteration is too slow for development.

## docker-compose.yml `version` key
- Unclear: Modern Docker Compose ignores the `version` key but emits a warning.
- Chose: Keep `version: "3.9"` for compatibility with older Docker Compose versions still in use.
- Why: The warning is benign; removing it may confuse users who check the file against docs.

## Step 1: Database

## UUID primary keys implementation
- Unclear: SPEC.md did not specify whether UUIDs should be generated server-side (PostgreSQL) or client-side (Python).
- Chose: Use both — `server_default=text("gen_random_uuid()")` for database-level default and `default=_uuid` Python-side default so models work correctly without DB round-trips in tests.
- Why: Python-side default makes ORM objects immediately usable after `flush()`; server_default provides safety if rows are inserted raw.

## Task `checks` column for theoretical tasks
- Unclear: SPEC.md lists both `checks jsonb` on task and separates `expected_stdout`, `stdin`, `ast` rules.
- Chose: Store all theoretical task check configuration (stdin, expected_stdout, ast rules) in the `checks` JSONB column on the task table.
- Why: Avoids a separate table for a small, well-structured blob that changes with the task; mirrors the JSON import format directly.

## `compare_mode` column nullable for theoretical tasks
- Unclear: `compare_mode` is only meaningful for algorithm tasks.
- Chose: `compare_mode` is nullable; it is NULL for theoretical tasks.
- Why: Theoretical tasks compare stdout (described in `checks`), not function return values; forcing a compare_mode would be misleading.

## Float compare tolerance not stored in migration
- Unclear: SPEC.md mentions `float` with tolerance but does not specify a default tolerance or where to store it.
- Chose: Tolerance defaults to 1e-9 and will be hardcoded in the grading module; no column added for now.
- Why: Keeping it simple until a task requires a custom tolerance; can be added in a later migration.

## Click added to dependencies
- Unclear: CLI tooling was not mentioned in SPEC.md requirements section.
- Chose: Added `click>=8.1.0` to pyproject.toml since the CLI is built with Click.
- Why: Click is the standard CLI framework for Python; FastAPI's ecosystem commonly uses it.

## Sample tasks — added `task_average.json` with float compare
- Unclear: SPEC.md says 4 algorithm tasks with different compare modes (exact, unordered, float) but only 4 algorithm tasks were present without float.
- Chose: Added `task_average.json` (average of list, compare=float) to satisfy the requirement.
- Why: 5 algorithm tasks is fine; having float compare tested is required by the step spec.
