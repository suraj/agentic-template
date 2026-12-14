import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import adapters
from .core.config import Settings
from .core.db import create_database
from .core.observability import RequestBoundary

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def create_app(settings=None, *, dist=DIST, routers=None):
    settings = settings or Settings.from_env()
    engine, sessions = create_database(settings)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title=settings.name,
        lifespan=lifespan,
        docs_url=None if settings.is_hosted else "/docs",
        redoc_url=None if settings.is_hosted else "/redoc",
        openapi_url=None if settings.is_hosted else "/openapi.json",
    )
    app.state.sessions = sessions
    app.state.engine = engine

    @app.api_route("/healthz", methods=["GET", "HEAD"], include_in_schema=False)
    async def health():
        return {"status": "ok", "version": settings.version}

    async def check_database():
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    app.state.check_database = check_database
    app.state.readiness_timeout = 2.0

    @app.api_route("/readyz", methods=["GET", "HEAD"], include_in_schema=False)
    async def ready():
        try:
            await asyncio.wait_for(app.state.check_database(), app.state.readiness_timeout)
        except Exception:
            return JSONResponse({"status": "unavailable", "version": settings.version,
                                 "checks": {"database": "error"}}, status_code=503)
        return {"status": "ok", "version": settings.version, "checks": {"database": "ok"}}

    @app.get("/api/info")
    async def info():
        return {"name": settings.name, "version": settings.version}

    for router in (adapters.routers if routers is None else routers):
        app.include_router(router)

    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str):
        if path == "favicon.svg" and (dist / path).is_file():
            return FileResponse(dist / path, headers={"Cache-Control": "public, max-age=86400"})
        if path in {"api", "assets"} or path.startswith(("api/", "assets/")) or "." in path:
            raise HTTPException(404, "Not found")
        if not (dist / "index.html").is_file():
            return JSONResponse({"detail": "Frontend build unavailable"}, status_code=503)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    # Retain FastAPI access for tests while wrapping all responses, including 500s.
    boundary = RequestBoundary(app, settings)
    boundary.api = app
    return boundary
