"""Async PostgreSQL lifecycle primitives shared by adapters and migrations."""
from fastapi import Request
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import Settings


class Base(DeclarativeBase):
    pass


def database_connect_args(settings: Settings, *, migration: bool = False) -> dict:
    statement = settings.migration_statement_timeout_ms if migration else settings.statement_timeout_ms
    lock = settings.migration_lock_timeout_ms if migration else settings.lock_timeout_ms
    return {
        "ssl": settings.ssl_context,
        "timeout": settings.connect_timeout,
        "command_timeout": statement / 1000 + 5,
        "server_settings": {
            "statement_timeout": str(statement),
            "lock_timeout": str(lock),
            "idle_in_transaction_session_timeout": str(settings.idle_in_transaction_session_timeout_ms),
        },
    }


def create_engine(settings: Settings, *, migration: bool = False):
    options = {"poolclass": pool.NullPool} if migration else {
        "pool_size": settings.pool_size,
        "max_overflow": settings.max_overflow,
        "pool_timeout": settings.pool_timeout,
        "pool_pre_ping": True,
    }
    return create_async_engine(
        settings.database_url,
        connect_args=database_connect_args(settings, migration=migration),
        **options,
    )


def create_database(settings: Settings):
    engine = create_engine(settings, migration=False)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request):
    """Explicit transaction ownership: handlers use `async with session.begin()`."""
    async with request.app.state.sessions() as session:
        yield session
