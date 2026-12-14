"""Delivery and persistence adapters bridging `app.domain` and `app.core`.

Register FastAPI routers in `routers` so `app.main` mounts them before the SPA
fallback, and import SQLAlchemy model modules inside `import_models()` so
Alembic discovers table metadata automatically.
"""
from fastapi import APIRouter

routers: tuple[APIRouter, ...] = ()


def import_models() -> None:
    """Import SQLAlchemy model modules here so Base.metadata stays complete."""
