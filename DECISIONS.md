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

## Step 2: Sandbox and grading

## Sandbox runner uses temp files for student code
- Unclear: SPEC.md says runner.py runs each test in a subprocess but does not specify how to pass student code to the subprocess.
- Chose: Write student code to a /tmp temp file and pass the path to the driver script; write the result to a second /tmp temp file.
- Why: Using `-c` with inline exec avoids indentation issues when student code has complex structure; temp files are cleaned up after each test.

## Sandbox runner for algorithm tests uses a driver script
- Unclear: SPEC.md does not specify the mechanism for capturing function return values separately from stdout.
- Chose: Write a driver script that exec()s the student's code, calls the named function with the args, converts tuples to lists, and writes the JSON result to a temp file.
- Why: Separating the result file from stdout lets student print() calls go to stdout without contaminating the JSON result.

## Worker uses Docker Python SDK via docker.sock
- Unclear: SPEC.md says "the worker reaches Docker through the mounted docker.sock" but does not specify SDK vs CLI.
- Chose: Use the Docker Python SDK (`docker.from_env()`) with `containers.create()` + `attach_socket()` for stdin; fall back to `container.kill()` on timeout.
- Why: No docker binary is installed in the container images; the Python SDK communicates directly with the socket. The subprocess `docker run` approach failed because `docker` binary was not in PATH.

## Sync engine uses psycopg2 driver
- Unclear: SPEC.md does not specify which sync PostgreSQL driver to use for Celery tasks.
- Chose: `postgresql+psycopg2://` with `psycopg2-binary` package.
- Why: `psycopg2-binary` is the most common sync driver and was not available in the base image; `psycopg` (v3) would also work but requires `psycopg[binary]`.

## Fork bomb test allows RuntimeError
- Unclear: SPEC.md says fork bomb "should fail" but doesn't specify how the container behaves when pids-limit kills processes.
- Chose: The test accepts both a RuntimeError (container force-killed) and an error/timeout result dict.
- Why: When pids-limit is exhausted, the container may linger waiting for child processes; we force-kill it on wait timeout, raising RuntimeError. Both outcomes prove containment.

## Grading tests run in worker container
- Unclear: Tests that call run_in_sandbox() need access to docker.sock, which is only mounted in the worker container.
- Chose: Integration tests in test_grading.py must be run via `docker compose exec worker pytest tests/test_grading.py`; non-grading tests run from the api container.
- Why: docker.sock is only mounted for worker/api by design; running from api would also work once docker SDK is available there, but worker is the canonical grading service.

## score_unlimited uses best of all passing submissions (not just first pass)
- Unclear: SPEC.md says "band(T) at the passing submission; 0 if never passed" for theoretical unlimited but doesn't say first vs best.
- Chose: Take the best band score over all passing submissions (same as algorithm).
- Why: "best of" is consistent with the algorithm formula and is more student-friendly; the "first pass" interpretation would punish re-submission.

## Step 3: Student API and session logic

## Two-token auth flow for students
- Unclear: SPEC.md says students pick group+name (no password) and get an httpOnly cookie for resume. It does not say what the cookie contains before an assessment is started.
- Chose: POST /auth/student sets a short-lived JWT (HS256, 12h, type="student_auth") in the session_token cookie. POST /assessments/{id}/start replaces it with a UUID session token whose SHA-256 hash is stored in session.token_hash. Both tokens are accepted by the auth middleware.
- Why: The session row requires a non-null assessment_id, so it cannot be created at login time. A lightweight JWT avoids a separate pre-session table.

## Visible tests include expected values
- Unclear: SPEC.md says visible tests are shown "with args and expected". The task says "NEVER include hidden test args/expected values" but is silent on whether visible tests show expected.
- Chose: Include expected values for visible=True tests in GET /sessions/{id} response. Hidden test args/expected are never sent.
- Why: SPEC.md section 4 says visible tests are "shown with args and expected". The constraint only applies to hidden tests.

## Beat job tests use patched sync DB
- Unclear: Celery beat tasks use get_sync_db() which connects to the production database, but tests write to the test database.
- Chose: Patch worker.beat_tasks.get_sync_db in beat job tests to return a session connected to the test database (postgresql+psycopg2 URL from settings.database_test_url).
- Why: Tests need to verify beat job behavior against data they control; patching is the standard approach for testing side-effectful sync functions.

## Heartbeat stores state as events
- Unclear: The away strike logic requires knowing the last focused/fullscreen state between heartbeats. SPEC.md does not specify where to store this state.
- Chose: Each heartbeat call writes an Event row (type="heartbeat", is_strike=False) with focused/fullscreen state in the details JSONB. The beat job reads the most recent heartbeat event to determine state for the away strike check.
- Why: Re-using the Event table avoids adding columns to the Session table; the event log provides a natural audit trail.

## Result endpoint access rules
- Unclear: SPEC.md says "only after assessment closes (or terminated = incident list)" but doesn't state whether a finished/expired session can view results while assessment is still open.
- Chose: Results require the session to be in a completed state (finished/terminated/expired) AND either the assessment to be closed OR the session to be terminated.
- Why: "scores are never shown before the assessment closes" (SPEC.md section 4); terminated sessions are an exception because the student sees the incident list immediately.

## Step 4: Staff API

## Staff auth uses bcrypt directly (not passlib)
- Unclear: passlib 1.7.4 has a compatibility bug with bcrypt 5.x (the new bcrypt package lacks `__about__` attribute).
- Chose: Call `bcrypt.hashpw` / `bcrypt.checkpw` directly instead of using passlib's CryptContext.
- Why: passlib is not maintained; direct bcrypt API is stable and avoids the AttributeError crash.

## Staff token stored in httpOnly cookie AND accepted from Bearer header
- Unclear: SPEC.md says httpOnly cookie for staff login but tests often call endpoints directly without cookie handling.
- Chose: `get_current_staff` accepts the token from the `staff_token` httpOnly cookie OR an `Authorization: Bearer <token>` header.
- Why: Bearer header support makes test writing much simpler while still setting the cookie for browser use.

## pause_start_at stored in strike_settings JSONB
- Unclear: SPEC.md says "record pause_start_at" for the pause action but the Assessment model has no dedicated column.
- Chose: Store `_pause_start_at` as an ISO-8601 string in the `strike_settings` JSONB column, prefixed with `_` to signal it is internal.
- Why: Adding a migration column for a rarely-used timestamp is not worth the complexity at this stage; the JSONB column is already present.

## Retake cap applied in results endpoint
- Unclear: SPEC.md says "Retake: final = min(score, 70)" but does not say where the cap is applied.
- Chose: The cap is applied only in the results API response (not stored); the raw score is preserved in session_task.score.
- Why: Preserving the unrounded raw score allows teachers to see the actual performance; the cap is a display/reporting rule.

## /tasks/import accepts both single object and array at top level
- Unclear: SPEC.md says "one task object or a list of them" in the import format.
- Chose: FastAPI route accepts `list[dict] | dict` as the request body; a single object is wrapped in a list before processing.
- Why: Matches SPEC.md wording; pydantic v2 union types handle the disambiguation automatically.

## Step 5: Student frontend

## Frontend build approach: multi-stage Docker build
- Unclear: SPEC.md does not specify how the frontend build output reaches nginx.
- Chose: Use a multi-stage Dockerfile for the nginx service: stage 1 runs `npm install && npm run build` with node:22-alpine, stage 2 is nginx:alpine copying from stage 1.
- Why: Removes the need for a separate frontend_dist volume; a single `docker compose build nginx` both builds the frontend and creates the nginx image.

## cli.py passlib → bcrypt migration
- Unclear: The seed CLI used passlib which crashes with bcrypt 5.x (`__about__` missing).
- Chose: Replace `passlib.CryptContext` with direct `bcrypt.hashpw/gensalt` calls in cli.py, consistent with the DECISIONS.md Step 4 choice for staff auth.
- Why: passlib 1.7.4 is not maintained and incompatible with bcrypt 5.x; direct bcrypt API is stable.

## samples mount for Docker
- Unclear: The seed CLI reads from SAMPLES_DIR but the samples directory was not mounted into the api container.
- Chose: Added `./samples:/samples:ro` volume to the api service in docker-compose.yml.
- Why: The CLI computes `Path(__file__).parent.parent.parent / "samples"` which resolves to `/samples` inside the container.

## Playwright test runs in playwright Docker image
- Unclear: SPEC.md says "One Playwright test passes" but doesn't say how to run it.
- Chose: The Playwright test spec is in `frontend/e2e/` and can be run via the official `mcr.microsoft.com/playwright` image on the same Docker network.
- Why: Playwright requires Chromium binaries that aren't installed in the build image; the official Playwright image includes them.

## Guard big_insert detection uses onChange viewUpdate
- Unclear: SPEC.md says detect `big_insert` via "over 40 chars inserted in one editor change without paste". The original plan used `onCreateEditor` to intercept dispatch, but this caused complex type issues.
- Chose: Use CodeMirror's `onChange` callback which provides a `ViewUpdate` with `changes.iterChanges`; count inserted chars per change.
- Why: Simpler API, correct TypeScript types, same functional result.

## ESLint config added
- Unclear: The original scaffold had a lint script but no `.eslintrc.cjs` configuration file.
- Chose: Created `.eslintrc.cjs` with `@typescript-eslint/recommended`, `react-hooks/recommended`, and `react-refresh` plugins.
- Why: `eslint src --ext ts,tsx` requires a config file; without it, ESLint exits with no rules applied.

