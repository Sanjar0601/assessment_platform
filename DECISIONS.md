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
