from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import create_app
from app.services import ai_pipeline, ai_scheduler


@pytest_asyncio.fixture
async def test_db_engine(tmp_path):
    db_file = tmp_path / "test_factorypulse.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    engine = create_async_engine(
        db_url,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fks(dbapi_conn, _rec):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine
    await ai_pipeline.wait_for_pending_ai_jobs()
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session_maker(test_db_engine):
    return async_sessionmaker(
        bind=test_db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest_asyncio.fixture
async def test_app(db_session_maker):
    orig_pipeline_maker = ai_pipeline.AsyncSessionLocal
    orig_scheduler_maker = ai_scheduler.AsyncSessionLocal
    ai_pipeline.AsyncSessionLocal = db_session_maker
    ai_scheduler.AsyncSessionLocal = db_session_maker

    settings = get_settings()
    orig_scheduler_enabled = settings.ai_scheduler_enabled
    settings.ai_scheduler_enabled = False

    app = create_app()

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with db_session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield app
    finally:
        await ai_pipeline.wait_for_pending_ai_jobs()
        ai_pipeline.AsyncSessionLocal = orig_pipeline_maker
        ai_scheduler.AsyncSessionLocal = orig_scheduler_maker
        settings.ai_scheduler_enabled = orig_scheduler_enabled


@pytest_asyncio.fixture
async def client(test_app) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "tester@factorypulse.io",
            "full_name": "Test Engineer",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
