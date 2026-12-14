# 0006: Strict core and domain separation

Status: Accepted

## Context

As projects built from this starter grow, mixing HTTP routing, SQLAlchemy
persistence, runtime plumbing, and business logic in flat modules makes domain
rules hard to unit-test without databases or frameworks and couples reusable
platform code to product-specific features.

## Decision

Enforce strict directional separation on both backend and frontend while keeping
the starter free of sample business tables:

1. **Backend (`app/`):**
   - `app/core/` holds reusable platform infrastructure (`config.py`, `db.py`,
     `observability.py`). It must not import `app.domain`, `app.adapters`, or
     `app.main`.
   - `app/domain/` holds pure Python business logic (entities, value objects,
     rules, and port `Protocol`s). It must not import `app.core`,
     `app.adapters`, `app.main`, or web/database/validation frameworks
     (`fastapi`, `starlette`, `sqlalchemy`, `asyncpg`, `alembic`, `uvicorn`,
     `httpx`, `dotenv`, `pydantic`).
   - `app/adapters/` bridges `app.domain` and `app.core` with FastAPI routers
     and SQLAlchemy models/repositories. It exports `routers` (mounted before
     the SPA fallback by `app/main.py`) and `import_models()` (called by
     `migrations/env.py` for Alembic metadata discovery). It must not import
     `app.main`.
   - `app/main.py` is the thin composition root assembling `app/core` and
     `app/adapters`.
2. **Frontend (`frontend/src/`):**
   - `frontend/src/core/` holds framework-free client infrastructure (same-origin
     HTTP transport and `X-App-Version` rollout tracking). It must not import
     `domain/`, `ui/`, or React.
   - `frontend/src/domain/` holds pure TypeScript domain types, invariants, and
     state derivations. It must not import React, `core/`, or `ui/`, and must
     not reference browser globals (`window`, `document`, `fetch`, storage,
     `navigator`).
   - `frontend/src/ui/` holds React components and views bridging `domain/` and
     `core/`.
   - `frontend/src/main.tsx` is the entry point mounting `ui/App`.
3. **Mechanical enforcement:** `tests/test_architecture.py` parses Python ASTs
   and TypeScript import specifiers on every test run to fail builds on boundary
   violations.
