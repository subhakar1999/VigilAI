"""Production boundaries use real authentication and tenant sessions, not overrides."""
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app import database, identity
from app.auth import require_api_token
from app.database import TenantSession, get_session
from app.main import app
from app.migrations import check_revision, upgrade
from app.models import Account, Credential, Tenant, Workload, utcnow

PASSWORD = "production-test-password-873!"


@pytest.fixture
def production_environment(monkeypatch):
    app.dependency_overrides.pop(require_api_token, None)
    app.dependency_overrides.pop(get_session, None)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(identity, "engine", engine)
    monkeypatch.setenv("VIGILAI_MODE", "production")
    monkeypatch.setenv("VIGILAI_ALLOWED_AGENT_HOSTS", "agent.example")
    monkeypatch.setenv("VIGILAI_EGRESS_PROXY", "http://egress:3128")
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    tokens = {}
    with Session(engine) as session:
        for tenant_id in ("alpha", "bravo"):
            session.add(Tenant(id=tenant_id, name=tenant_id, allowed_agent_hosts=["agent.example"]))
        session.flush()
        hashed = identity.password_hash(PASSWORD)
        for username, tenant, role in (("owner-a", "alpha", "OWNER"), ("owner-b", "bravo", "OWNER"), ("viewer-a", "alpha", "VIEWER"), ("analyst-a", "alpha", "ANALYST")):
            account = Account(username=username, tenant_id=tenant, role=role, password_hash=hashed)
            session.add(account)
            session.flush()
            token, credential = identity.issue(session, tenant, role, username, account.id)
            tokens[username] = token
            tokens[username + "-id"] = account.id
        for tenant in ("alpha", "bravo"):
            token, _ = identity.issue(session, tenant, "WORKER", "worker")
            tokens[tenant + "-worker"] = token
        session.commit()
    yield engine, tokens
    engine.dispose()


def headers(tokens, username):
    return {"Authorization": "Bearer " + tokens[username]}


async def submit(client, tokens, name, username="owner-a", endpoint=None):
    response = await client.post("/api/v1/scans/submit", headers=headers(tokens, username), json={"workload": {"name": name, "source_path": "agent.py", "endpoint_url": endpoint}})
    assert response.status_code == 201, response.text
    return response.json()["workload_id"]


@pytest.mark.asyncio
async def test_tenants_cannot_list_read_modify_or_delete_each_others_data(production_environment):
    engine, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        alpha = await submit(client, tokens, "same-name")
        bravo = await submit(client, tokens, "same-name", "owner-b")
        assert alpha != bravo
        for username, own, other in (("owner-a", alpha, bravo), ("owner-b", bravo, alpha)):
            auth = headers(tokens, username)
            response = await client.get("/api/v1/workloads", headers=auth)
            assert [item["id"] for item in response.json()] == [own]
            assert (await client.get(f"/api/v1/workloads/{other}", headers=auth)).status_code == 404
            assert (await client.delete(f"/api/v1/workloads/{other}", headers=auth)).status_code == 404
            assert (await client.post("/api/v1/pentest/trigger", headers=auth, json={"workload_id": other})).status_code == 404
        with Session(engine) as session:
            assert len(session.exec(select(Workload)).all()) == 2


@pytest.mark.asyncio
async def test_project_team_and_membership_links_are_tenant_scoped(production_environment):
    _, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        other = await submit(client, tokens, "other", "owner-b")
        team = (await client.post("/api/v1/teams", headers=headers(tokens, "owner-b"), json={"name": "Bravo"})).json()
        auth = headers(tokens, "owner-a")
        assert (await client.get("/api/v1/teams", headers=auth)).json() == []
        assert (await client.get(f"/api/v1/teams/{team['id']}", headers=auth)).status_code == 404
        assert (await client.post("/api/v1/projects", headers=auth, json={"key": "invalid", "name": "Invalid", "workload_ids": [other]})).status_code == 400
        assert (await client.post("/api/v1/projects", headers=auth, json={"key": "invalid", "name": "Invalid", "team_id": team["id"]})).status_code == 404
        assert (await client.post(f"/api/v1/teams/{team['id']}/members", headers=auth, json={"name": "Attack", "email": "test@example.com"})).status_code == 404


@pytest.mark.asyncio
async def test_roles_and_worker_keys_are_enforced(production_environment):
    _, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        workload = await submit(client, tokens, "scoped", "analyst-a", "https://agent.example/agent")
        viewer = headers(tokens, "viewer-a")
        assert (await client.get(f"/api/v1/workloads/{workload}", headers=viewer)).status_code == 200
        assert (await client.delete(f"/api/v1/workloads/{workload}", headers=viewer)).status_code == 403
        assert (await client.post("/api/v1/teams", headers=viewer, json={"name": "Forbidden"})).status_code == 403
        assert (await client.post("/api/v1/scans/submit", headers=viewer, json={"workload": {"name": "Forbidden"}})).status_code == 403
        assert (await client.get("/api/v1/pentest/requests/next?worker_id=x", headers=headers(tokens, "owner-a"))).status_code == 403
        assert (await client.post("/api/v1/pentest/trigger", headers=headers(tokens, "alpha-worker"), json={"workload_id": workload})).status_code == 403
        assert (await client.get("/api/v1/workloads", headers=headers(tokens, "alpha-worker"))).status_code == 403


@pytest.mark.asyncio
async def test_worker_queue_is_tenant_scoped_and_leases_are_fenced(production_environment):
    _, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        workload = await submit(client, tokens, "testable", endpoint="https://agent.example/agent")
        request = (await client.post("/api/v1/pentest/trigger", headers=headers(tokens, "owner-a"), json={"workload_id": workload})).json()
        assert (await client.get("/api/v1/pentest/requests/next?worker_id=bravo", headers=headers(tokens, "bravo-worker"))).status_code == 204
        worker = headers(tokens, "alpha-worker")
        leased = (await client.get("/api/v1/pentest/requests/next?worker_id=alpha", headers=worker)).json()
        assert leased["request_id"] == request["request_id"]
        url = f"/api/v1/pentest/requests/{leased['request_id']}/fail"
        assert (await client.post(url, headers=worker, json={"worker_id": "alpha", "error": "failure", "lease_token": "stale"})).status_code == 409
        assert (await client.post(url, headers=worker, json={"worker_id": "alpha", "error": "failure", "lease_token": leased["lease_token"]})).status_code == 200
        assert (await client.get(f"/api/v1/pentest/requests/{leased['request_id']}", headers=headers(tokens, "owner-b"))).status_code == 404


@pytest.mark.asyncio
async def test_login_logout_revocation_account_disable_and_rate_limit(production_environment):
    _, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        signed = await client.post("/api/v1/auth/login", json={"username": "viewer-a", "password": PASSWORD})
        assert signed.status_code == 200
        session_headers = {"Authorization": "Bearer " + signed.json()["token"]}
        assert (await client.get("/api/v1/auth/me", headers=session_headers)).json()["tenant_id"] == "alpha"
        assert (await client.post("/api/v1/auth/logout", headers=session_headers)).status_code == 204
        assert (await client.get("/api/v1/auth/me", headers=session_headers)).status_code == 401
        assert (await client.delete(f"/api/v1/auth/accounts/{tokens['viewer-a-id']}", headers=headers(tokens, "owner-a"))).status_code == 204
        assert (await client.get("/api/v1/workloads", headers=headers(tokens, "viewer-a"))).status_code == 401
        for _ in range(10):
            assert (await client.post("/api/v1/auth/login", json={"username": "unknown", "password": "wrong"})).status_code == 401
        assert (await client.post("/api/v1/auth/login", json={"username": "unknown", "password": "wrong"})).status_code == 429


@pytest.mark.asyncio
async def test_keys_audit_and_expiry_do_not_leak_between_tenants(production_environment):
    engine, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        auth = headers(tokens, "owner-a")
        key = (await client.post("/api/v1/auth/keys", headers=auth, json={"label": "scanner", "role": "ANALYST", "days": 1})).json()
        assert (await client.delete(f"/api/v1/auth/keys/{key['id']}", headers=headers(tokens, "owner-b"))).status_code == 404
        assert (await client.get("/api/v1/auth/audit", headers=headers(tokens, "viewer-a"))).status_code == 403
        events = (await client.get("/api/v1/auth/audit", headers=auth)).json()
        assert events and all(e["tenant_id"] == "alpha" for e in events)
        assert key["token"] not in str(events)
        with Session(engine) as session:
            credential = session.get(Credential, key["id"])
            credential.expires_at = utcnow() - timedelta(seconds=1)
            session.add(credential)
            session.commit()
        assert (await client.get("/api/v1/workloads", headers={"Authorization": "Bearer " + key["token"]})).status_code == 401


@pytest.mark.asyncio
async def test_role_changes_apply_to_existing_sessions_and_password_change_revokes_them(production_environment):
    _, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        changed = await client.post(f"/api/v1/auth/accounts/{tokens['viewer-a-id']}/role", headers=headers(tokens, "owner-a"), json={"role": "ANALYST"})
        assert changed.status_code == 200
        await submit(client, tokens, "newly-authorized", "viewer-a")
        response = await client.post("/api/v1/auth/password", headers=headers(tokens, "viewer-a"), json={"current_password": PASSWORD, "new_password": "Changed-production-test-123!"})
        assert response.status_code == 204
        assert (await client.get("/api/v1/workloads", headers=headers(tokens, "viewer-a"))).status_code == 401
        assert (await client.post("/api/v1/auth/login", json={"username": "viewer-a", "password": PASSWORD})).status_code == 401
        assert (await client.post("/api/v1/auth/login", json={"username": "viewer-a", "password": "Changed-production-test-123!"})).status_code == 200


@pytest.mark.asyncio
async def test_request_body_limit(production_environment):
    _, tokens = production_environment
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/v1/scans/submit", headers=headers(tokens, "owner-a"), content=b"x" * (4 * 1024 * 1024 + 1))
        assert response.status_code == 413


def test_migration_preserves_old_records_and_is_idempotent():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE workload (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL)"))
        connection.execute(text("INSERT INTO workload (id,name) VALUES ('old','old')"))
    upgrade(engine)
    upgrade(engine)
    check_revision(engine)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT tenant_id FROM workload WHERE id='old'")).scalar() == "local"
    assert "lease_token" in {c["name"] for c in inspect(engine).get_columns("pentestrequest")}
    engine.dispose()


def test_scoped_session_cannot_attach_cross_tenant_records(production_environment):
    engine, _ = production_environment
    with Session(engine) as session:
        record = Workload(tenant_id="bravo", name="bravo")
        session.add(record)
        session.commit()
        record_id = record.id
    with TenantSession(engine, "alpha") as session:
        assert session.get(Workload, record_id) is None
        assert session.exec(select(Workload)).all() == []


def test_production_rejects_private_dns_and_uncontrolled_proxy(production_environment, monkeypatch):
    import socket
    from app.endpoint_policy import egress_proxy, require_allowed_endpoint
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))])
    with pytest.raises(ValueError, match="public"):
        require_allowed_endpoint("https://agent.example/agent")
    with pytest.raises(ValueError, match="HTTPS"):
        require_allowed_endpoint("http://agent.example/agent")
    monkeypatch.delenv("VIGILAI_EGRESS_PROXY")
    with pytest.raises(ValueError, match="isolated"):
        egress_proxy()


def test_operator_retention_command_only_prunes_old_records(production_environment, monkeypatch):
    from app import manage
    from app.models import AuditEvent
    engine, _ = production_environment
    upgrade(engine)
    with Session(engine) as session:
        session.add(AuditEvent(tenant_id="alpha", actor="test", action="old", created_at=utcnow() - timedelta(days=100)))
        session.add(AuditEvent(tenant_id="alpha", actor="test", action="recent"))
        session.commit()
    monkeypatch.setattr(manage, "engine", engine)
    monkeypatch.setattr("sys.argv", ["manage", "prune", "--days", "90"])
    manage.main()
    with Session(engine) as session:
        events = session.exec(select(AuditEvent)).all()
        assert {event.action for event in events} == {"recent"}
