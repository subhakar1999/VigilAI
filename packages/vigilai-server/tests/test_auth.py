"""Exercise the real API boundary; business-logic tests bypass this dependency."""
import httpx
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.auth import require_api_token
from app.database import get_session
from app.main import app


@pytest.mark.asyncio
async def test_api_requires_the_configured_bearer_token(monkeypatch):
    app.dependency_overrides.pop(require_api_token, None)
    token = "test-only-token-" + "a" * 32
    monkeypatch.setenv("VIGILAI_API_TOKEN", token)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)

    def session():
        with Session(engine) as connection:
            yield connection

    app.dependency_overrides[get_session] = session
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/api/v1/workloads")).status_code == 401
            invalid = await client.get("/api/v1/workloads", headers={"Authorization": "Bearer wrong"})
            assert invalid.status_code == 401
            assert invalid.headers["www-authenticate"] == "Bearer"
            valid = await client.get("/api/v1/workloads", headers={"Authorization": f"Bearer {token}"})
            assert valid.status_code == 200
            assert valid.json() == []
    finally:
        app.dependency_overrides.pop(get_session, None)
        engine.dispose()


@pytest.mark.asyncio
async def test_api_fails_closed_without_configuration(monkeypatch):
    app.dependency_overrides.pop(require_api_token, None)
    monkeypatch.delenv("VIGILAI_API_TOKEN", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/api/v1/workloads")).status_code == 503
