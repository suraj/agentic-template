"""Only run in the disposable Compose test stack; no persistent schema fixtures."""
import os
import subprocess

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.core.db import create_database
from app.main import create_app


def require_disposable_database():
    url = make_url(os.environ["DATABASE_URL"])
    assert os.getenv("APP_ENV") == "dev"
    assert os.getenv("APP_PROFILE") == "test"
    assert os.getenv("DISPOSABLE_DATABASE") == "compose-test-only"
    assert (url.host, url.database, url.username, url.password) == ("db", "app_test", "app_test", "disposable-only")


async def test_migrations_and_transactions():
    require_disposable_database()
    for _ in range(2):
        subprocess.run(["alembic", "upgrade", "head"], check=True)
    engine, sessions = create_database(Settings.from_env())
    try:
        async with engine.connect() as connection:
            assert (await connection.execute(text("SELECT version_num FROM alembic_version"))).scalar_one() == "0001"
            tables = (await connection.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))).scalars().all()
            assert tables == ["alembic_version"]
            assert (await connection.execute(text("SHOW statement_timeout"))).scalar_one() == "30s"
            assert (await connection.execute(text("SHOW lock_timeout"))).scalar_one() == "5s"
            assert (await connection.execute(text("SHOW idle_in_transaction_session_timeout"))).scalar_one() == "15s"
        async with sessions() as session:
            async with session.begin():
                await session.execute(text("CREATE TEMP TABLE transaction_probe (id integer) ON COMMIT PRESERVE ROWS"))
                await session.execute(text("INSERT INTO transaction_probe VALUES (1)"))
            async with session.begin():
                assert (await session.execute(text("SELECT count(*) FROM transaction_probe"))).scalar_one() == 1
            with pytest.raises(RuntimeError):
                async with session.begin():
                    await session.execute(text("INSERT INTO transaction_probe VALUES (2)"))
                    raise RuntimeError("rollback")
            assert (await session.execute(text("SELECT count(*) FROM transaction_probe"))).scalar_one() == 1
    finally:
        await engine.dispose()
    subprocess.run(["alembic", "downgrade", "base"], check=True)
    subprocess.run(["alembic", "upgrade", "head"], check=True)


async def test_real_readiness():
    require_disposable_database()
    app = create_app()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/readyz")).status_code == 200
    finally:
        await app.api.state.engine.dispose()
