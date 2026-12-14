"""Pure Python business domain: entities, value objects, rules, and port protocols.

Strict boundary: modules under `app.domain` must not import web, database, or
platform packages (`app.core`, `app.adapters`, `app.main`, FastAPI, SQLAlchemy,
Pydantic, etc.). Put HTTP routers and ORM models/repositories in `app.adapters`.
"""
