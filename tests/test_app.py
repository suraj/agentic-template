import asyncio
import json
import logging

from fastapi import APIRouter
import httpx
import pytest

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def application(tmp_path):
    (tmp_path / "index.html").write_text("<html>starter</html>")
    return create_app(Settings.from_env(), dist=tmp_path)


async def test_health_readiness_timeout_and_failure(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        async def broken():
            raise RuntimeError("sensitive database connection")
        application.api.state.check_database = broken
        response = await client.get("/readyz")
        assert response.status_code == 503
        assert "sensitive" not in response.text
        assert (await client.get("/healthz")).status_code == 200
        assert (await client.head("/healthz")).status_code == 200
        async def hanging():
            await asyncio.sleep(1)
        application.api.state.check_database = hanging
        application.api.state.readiness_timeout = .01
        assert (await client.get("/readyz")).status_code == 503


async def test_spa_and_api_boundary(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        page = await client.get("/nested/navigation")
        assert page.status_code == 200
        assert "default-src 'self'" in page.headers["content-security-policy"]
        assert page.headers["referrer-policy"] == "no-referrer"
        assert "strict-transport-security" not in page.headers
        assert "x-app-version" not in page.headers
        for path in ("/api/missing", "/api", "/missing.js", "/assets", "/assets/missing"):
            assert (await client.get(path)).status_code == 404
        info = await client.get("/api/info")
        assert info.json()["name"] == "Starter"
        assert info.headers["cache-control"] == "no-store"
        assert info.headers["x-app-version"] == "dev"
        docs = await client.get("/docs")
        assert docs.status_code == 200
        assert "content-security-policy" not in docs.headers
        assert (await client.get("/openapi.json")).status_code == 200


async def test_hosted_environment_disables_api_docs_and_sets_hsts(tmp_path):
    (tmp_path / "index.html").write_text("<html>starter</html>")
    hosted_settings = Settings.from_env({
        "APP_ENV": "prd",
        "APP_VERSION": "v1.2.3",
        "DATABASE_URL": "postgresql://user:pw@db.example/app?sslmode=verify-full",
    })
    hosted_app = create_app(hosted_settings, dist=tmp_path)
    assert hosted_app.api.docs_url is None
    assert hosted_app.api.redoc_url is None
    assert hosted_app.api.openapi_url is None
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=hosted_app), base_url="https://example.test") as client:
        info = await client.get("/api/info")
        assert info.status_code == 200
        assert info.headers["x-app-version"] == "v1.2.3"
        assert info.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
        assert "frame-ancestors 'none'" in info.headers["content-security-policy"]
        assert (await client.get("/openapi.json")).status_code == 404
        docs = await client.get("/docs")
        assert "default-src 'self'" in docs.headers["content-security-policy"]


async def test_500_headers_and_logs_do_not_expose_secrets(application, caplog):
    @application.api.get("/api/fail/{identifier}")
    async def fail(identifier: str):
        raise RuntimeError("secret-payload")
    application.api.router.routes.insert(0, application.api.router.routes.pop())
    caplog.set_level(logging.INFO, logger="app.requests")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        response = await client.get("/api/fail/private-id?token=secret-query", headers={"Authorization": "secret-header"})
    assert response.status_code == 500
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-app-version"] == "dev"
    assert "secret" not in response.text
    event = json.loads(caplog.records[-1].message)
    assert event["route"] == "/api/fail/{identifier}"
    assert event["outcome"] == "error"
    assert event["request_id"] == response.headers["x-request-id"]
    for sensitive in ("secret-payload", "secret-query", "secret-header", "private-id"):
        assert sensitive not in caplog.text


async def test_adapter_routers_precede_spa_fallback(tmp_path):
    (tmp_path / "index.html").write_text("<html>starter</html>")
    router = APIRouter(prefix="/api")

    @router.get("/ping")
    async def ping():
        return {"pong": True}

    app = create_app(Settings.from_env(), dist=tmp_path, routers=(router,))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/ping")
    assert response.status_code == 200
    assert response.json() == {"pong": True}
    assert response.headers["x-app-version"] == "dev"


async def test_lifespan_disposes_engine(application, monkeypatch):
    from unittest.mock import AsyncMock
    dispose = AsyncMock()
    monkeypatch.setattr(type(application.api.state.engine), "dispose", dispose)
    async with application.api.router.lifespan_context(application.api):
        pass
    dispose.assert_awaited_once()
