"""Persistent production identities, revocable opaque credentials and RBAC."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlmodel import Session, select

from .config import production
from .database import engine
from .models import Account, AuditEvent, Credential, LoginBucket, Tenant, utcnow

router = APIRouter(prefix="/api/v1/auth", tags=["identity"])
ROLES = {"OWNER", "ADMIN", "MAINTAINER", "ANALYST", "VIEWER"}
ITERATIONS = 600_000


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password: str) -> str:
    if not 14 <= len(password) <= 256:
        raise ValueError("Passwords must contain 14 to 256 characters")
    salt = secrets.token_hex(16)
    value = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${value}"


def password_matches(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256" or not 600_000 <= int(iterations) <= 2_000_000 or len(password) > 256:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    subject: str
    role: str
    credential_id: str = ""


def authenticate(token: str) -> Principal:
    if not token or len(token) > 512:
        raise HTTPException(status_code=401, detail="Authentication required")
    with Session(engine) as session:
        credential = session.exec(select(Credential).where(Credential.digest == digest(token))).first()
        if credential is None or credential.revoked or aware(credential.expires_at) <= utcnow():
            raise HTTPException(status_code=401, detail="Session or API key is invalid or expired")
        role = credential.role
        subject = credential.id
        if credential.account_id:
            account = session.get(Account, credential.account_id)
            if account is None or not account.active or account.tenant_id != credential.tenant_id:
                raise HTTPException(status_code=401, detail="Account is inactive")
            subject, role = account.id, account.role
        return Principal(credential.tenant_id, subject, role, credential.id)


def authorize(principal: Principal, method: str, path: str) -> None:
    worker_route = path == "/api/v1/pentest/requests/next" or path == "/api/v1/pentest/callback" or (path.startswith("/api/v1/pentest/requests/") and path.endswith("/fail"))
    if worker_route:
        if principal.role != "WORKER":
            raise HTTPException(status_code=403, detail="A tenant-scoped worker key is required")
        return
    if principal.role == "WORKER":
        if method == "GET" and path.startswith("/api/v1/workloads/"):
            return
        raise HTTPException(status_code=403, detail="Worker credential cannot perform this operation")
    if path.startswith("/api/v1/auth/"):
        return  # Identity endpoints apply their own account/administrator checks.
    if method == "GET":
        return
    required = {"OWNER", "ADMIN"}
    if path.startswith("/api/v1/workloads/") or path.startswith("/api/v1/projects"):
        required |= {"MAINTAINER"}
    if path in {"/api/v1/endpoints/onboard", "/api/v1/scans/submit", "/api/v1/pentest/trigger"}:
        required |= {"MAINTAINER", "ANALYST"}
    if principal.role not in required:
        raise HTTPException(status_code=403, detail="Your role does not permit this operation")


def issue(session: Session, tenant_id: str, role: str, label: str, account_id: str | None = None, hours: int = 8) -> tuple[str, Credential]:
    token = "vai_" + secrets.token_urlsafe(48)
    credential = Credential(digest=digest(token), tenant_id=tenant_id, account_id=account_id, kind="session" if account_id else "service", role=role, label=label, expires_at=utcnow() + timedelta(hours=hours))
    session.add(credential)
    return token, credential


def audit(session: Session, principal: Principal, action: str, resource: str = "") -> None:
    session.add(AuditEvent(tenant_id=principal.tenant_id, actor=principal.subject, action=action, resource=resource))


def active_principal(request: Request, admin: bool = False) -> Principal:
    principal = getattr(request.state, "principal", None)
    if not production() or principal is None:
        raise HTTPException(status_code=404, detail="Production identity API is not enabled")
    if admin and principal.role not in {"OWNER", "ADMIN"}:
        raise HTTPException(status_code=403, detail="Administrator access required")
    return principal


def throttle(session: Session, username: str, remote: str) -> None:
    """Atomic persistent fixed-window counters; forwarded client IPs are never trusted."""
    now = utcnow()
    # Account-only limit works even when the console is behind a shared reverse proxy.
    for key, limit in ((digest("account:" + username), 10), (digest("remote:" + remote), 200)):
        dialect_insert = pg_insert if session.bind.dialect.name == "postgresql" else sqlite_insert
        statement = dialect_insert(LoginBucket).values(key=key, attempts=0, window_start=now).on_conflict_do_nothing(index_elements=["key"])
        session.execute(statement)
        bucket = session.exec(select(LoginBucket).where(LoginBucket.key == key).with_for_update()).one()
        if (now - aware(bucket.window_start)).total_seconds() >= 900:
            bucket.window_start, bucket.attempts = now, 0
        bucket.attempts += 1
        session.add(bucket)
        if bucket.attempts > limit:
            session.commit()
            raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.", headers={"Retry-After": "900"})
    session.commit()


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=256)


@router.post("/login")
def login(payload: LoginInput, request: Request, response: Response):
    if not production():
        raise HTTPException(status_code=404, detail="Production identity API is not enabled")
    username = payload.username.strip().lower()
    with Session(engine) as session:
        throttle(session, username, request.client.host if request.client else "unknown")
        account = session.exec(select(Account).where(Account.username == username)).first()
        # Equal-cost KDF for nonexistent names limits account enumeration by timing.
        encoded = account.password_hash if account else f"pbkdf2_sha256${ITERATIONS}$dummy-salt-for-unknown-account${'0' * 64}"
        valid = password_matches(payload.password, encoded)
        if account is None or not valid or not account.active:
            session.add(AuditEvent(tenant_id=account.tenant_id if account else "unknown", actor="anonymous", action="login.failed"))
            session.commit()
            raise HTTPException(status_code=401, detail="Invalid username or password")
        token, credential = issue(session, account.tenant_id, account.role, "browser session", account.id)
        audit(session, Principal(account.tenant_id, account.id, account.role), "login.succeeded")
        session.commit()
        response.headers["Cache-Control"] = "no-store"
        return {"token": token, "expires_in": 28800, "username": account.username, "tenant_id": account.tenant_id, "role": account.role}


@router.get("/me")
def me(request: Request):
    p = active_principal(request)
    return {"tenant_id": p.tenant_id, "role": p.role, "account_id": p.subject}


@router.post("/logout", status_code=204)
def logout(request: Request):
    p = active_principal(request)
    with Session(engine) as session:
        credential = session.get(Credential, p.credential_id)
        credential.revoked = True
        session.add(credential)
        audit(session, p, "logout")
        session.commit()
    return Response(status_code=204)


class AccountInput(BaseModel):
    username: str = Field(min_length=3, max_length=200, pattern=r"^[a-zA-Z0-9@._+-]+$")
    password: str = Field(min_length=14, max_length=256)
    role: str = "VIEWER"


@router.post("/accounts", status_code=201)
def create_account(payload: AccountInput, request: Request):
    p = active_principal(request, admin=True)
    if payload.role not in ROLES or (payload.role == "OWNER" and p.role != "OWNER"):
        raise HTTPException(status_code=403, detail="Role cannot be assigned")
    with Session(engine) as session:
        if session.exec(select(Account).where(Account.username == payload.username.lower())).first():
            raise HTTPException(status_code=409, detail="Username is unavailable")
        account = Account(tenant_id=p.tenant_id, username=payload.username.lower(), password_hash=password_hash(payload.password), role=payload.role)
        session.add(account)
        audit(session, p, "account.created", account.id)
        session.commit()
        return {"id": account.id, "username": account.username, "role": account.role}


@router.get("/accounts")
def list_accounts(request: Request):
    p = active_principal(request, admin=True)
    with Session(engine) as session:
        return [{"id": a.id, "username": a.username, "role": a.role, "active": a.active} for a in session.exec(select(Account).where(Account.tenant_id == p.tenant_id)).all()]


@router.delete("/accounts/{account_id}", status_code=204)
def disable_account(account_id: str, request: Request):
    p = active_principal(request, admin=True)
    with Session(engine) as session:
        account = session.get(Account, account_id)
        if account is None or account.tenant_id != p.tenant_id:
            raise HTTPException(status_code=404, detail="Account not found")
        if account.role == "OWNER" or account.id == p.subject:
            raise HTTPException(status_code=409, detail="Owner and current accounts cannot be disabled here")
        account.active = False
        session.add(account)
        audit(session, p, "account.disabled", account.id)
        session.commit()
    return Response(status_code=204)


class RoleInput(BaseModel):
    role: str


@router.post("/accounts/{account_id}/role")
def update_role(account_id: str, payload: RoleInput, request: Request):
    p = active_principal(request, admin=True)
    if payload.role not in ROLES or (payload.role == "OWNER" and p.role != "OWNER"):
        raise HTTPException(status_code=403, detail="Role cannot be assigned")
    with Session(engine) as session:
        # Serialize owner changes within a tenant and prevent removing its last owner.
        session.exec(select(Tenant).where(Tenant.id == p.tenant_id).with_for_update()).one()
        account = session.get(Account, account_id)
        if account is None or account.tenant_id != p.tenant_id:
            raise HTTPException(status_code=404, detail="Account not found")
        if account.id == p.subject or (account.role == "OWNER" and p.role != "OWNER"):
            raise HTTPException(status_code=409, detail="Current or protected owner role cannot be changed")
        if account.role == "OWNER" and payload.role != "OWNER":
            owners = session.exec(select(Account).where(Account.tenant_id == p.tenant_id, Account.role == "OWNER", Account.active == True)).all()
            if len(owners) <= 1:
                raise HTTPException(status_code=409, detail="A tenant must retain an active owner")
        account.role = payload.role
        session.add(account)
        audit(session, p, "account.role.changed", account.id)
        session.commit()
        return {"id": account.id, "role": account.role}


class KeyInput(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    role: str = "ANALYST"
    days: int = Field(default=30, ge=1, le=90)


class PasswordInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=14, max_length=256)


@router.post("/password", status_code=204)
def change_password(payload: PasswordInput, request: Request):
    p = active_principal(request)
    with Session(engine) as session:
        account = session.get(Account, p.subject)
        if account is None or account.tenant_id != p.tenant_id or not password_matches(payload.current_password, account.password_hash):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
        account.password_hash = password_hash(payload.new_password)
        session.add(account)
        for credential in session.exec(select(Credential).where(Credential.account_id == account.id)).all():
            credential.revoked = True
            session.add(credential)
        audit(session, p, "password.changed", account.id)
        session.commit()
    return Response(status_code=204)


@router.post("/keys", status_code=201)
def create_key(payload: KeyInput, request: Request):
    p = active_principal(request, admin=True)
    if payload.role not in {"ANALYST", "VIEWER", "WORKER"}:
        raise HTTPException(status_code=400, detail="Service roles: VIEWER, ANALYST, WORKER")
    with Session(engine) as session:
        token, credential = issue(session, p.tenant_id, payload.role, payload.label, hours=24 * payload.days)
        audit(session, p, "key.created", credential.id)
        session.commit()
        return {"id": credential.id, "token": token, "expires_at": credential.expires_at}


@router.get("/keys")
def list_keys(request: Request):
    p = active_principal(request, admin=True)
    with Session(engine) as session:
        return [{"id": c.id, "label": c.label, "role": c.role, "expires_at": c.expires_at, "revoked": c.revoked} for c in session.exec(select(Credential).where(Credential.tenant_id == p.tenant_id, Credential.kind == "service")).all()]


@router.delete("/keys/{credential_id}", status_code=204)
def revoke_key(credential_id: str, request: Request):
    p = active_principal(request, admin=True)
    with Session(engine) as session:
        credential = session.get(Credential, credential_id)
        if credential is None or credential.tenant_id != p.tenant_id:
            raise HTTPException(status_code=404, detail="Credential not found")
        credential.revoked = True
        session.add(credential)
        audit(session, p, "credential.revoked", credential.id)
        session.commit()
    return Response(status_code=204)


@router.get("/audit")
def audit_log(request: Request):
    p = active_principal(request, admin=True)
    with Session(engine) as session:
        return session.exec(select(AuditEvent).where(AuditEvent.tenant_id == p.tenant_id).order_by(AuditEvent.created_at.desc()).limit(200)).all()
