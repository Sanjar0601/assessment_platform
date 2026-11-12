"""
pytest configuration.

Design:
- Schema creation/teardown happens once per session via a sync fixture
  that runs asyncio.run() internally (no event loop sharing needed).
- The FastAPI dependency override is set at module level.
- A single session-scoped async engine is shared by all tests.  Each test
  gets its own AsyncSession opened from that engine, then explicitly closed
  (not via async-context-manager teardown which would run in the wrong loop).
"""

import asyncio
from collections.abc import AsyncGenerator

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _parse_db_url(url: str) -> dict:
    """Return host/port/user/password from an asyncpg-style URL."""
    without_scheme = url.split("://", 1)[1]
    userpass, hostdbpart = without_scheme.split("@", 1)
    user, password = userpass.split(":", 1)
    hostport, _ = hostdbpart.rsplit("/", 1)
    host, port = (hostport.rsplit(":", 1) if ":" in hostport else (hostport, "5432"))
    return {"host": host, "port": int(port), "user": user, "password": password}


async def _ensure_test_db() -> None:
    """Create the test database if it doesn't exist."""
    test_db_name = settings.database_test_url.rsplit("/", 1)[-1]
    creds = _parse_db_url(settings.database_url)
    try:
        conn = await asyncpg.connect(**creds, database="app")
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", test_db_name
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{test_db_name}"')
        await conn.close()
    except Exception:
        pass  # Already exists or insufficient privileges


async def _create_schema() -> None:
    engine = create_async_engine(settings.database_test_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


async def _drop_schema() -> None:
    engine = create_async_engine(settings.database_test_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


# ---------------------------------------------------------------------------
# Session-scoped (sync) schema setup — runs asyncio.run() so it has its own
# loop, completely independent of pytest-asyncio's loop management.
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def db_schema():
    asyncio.run(_ensure_test_db())
    asyncio.run(_create_schema())
    yield
    asyncio.run(_drop_schema())


# ---------------------------------------------------------------------------
# Session-scoped async engine — lives for the entire test run on the
# session event loop so teardown never crosses loop boundaries.
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def _test_engine():
    engine = create_async_engine(settings.database_test_url, poolclass=NullPool)
    yield engine
    await engine.dispose()


# ---------------------------------------------------------------------------
# FastAPI dependency override — set at module level so it applies regardless
# of which event loop a test runs on.
# ---------------------------------------------------------------------------


async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
    """NullPool: creates a fresh connection on every call — loop-safe."""
    engine = create_async_engine(settings.database_test_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


app.dependency_overrides[get_db] = _override_get_db


# ---------------------------------------------------------------------------
# Async HTTP client
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


# ---------------------------------------------------------------------------
# DB session fixture (for model tests)
# Opens a session on the session-scoped engine so all async work stays on
# the same event loop.  The session is explicitly closed rather than relying
# on context-manager teardown, which avoids loop-boundary RuntimeErrors.
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(loop_scope="session")
async def db_session(_test_engine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(_test_engine, class_=AsyncSession, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        await session.close()
