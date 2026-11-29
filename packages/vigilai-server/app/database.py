"""Database engine and request-scoped session helpers."""

from __future__ import annotations

import os
from pathlib import Path
from collections.abc import Generator

from fastapi import HTTPException, Request
from sqlalchemy import event
from sqlalchemy.orm import with_loader_criteria
from sqlmodel import Session, SQLModel, create_engine

from .models import PentestRequest, PentestRun, Project, Scan, Team, TeamMember, Workload


DATABASE_URL = os.getenv("VIGILAI_DATABASE_URL", "sqlite:///./vigilai.db")
connection_options = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
if os.getenv("VIGILAI_DATABASE_PASSWORD_FILE"):
    connection_options["password"] = Path(os.environ["VIGILAI_DATABASE_PASSWORD_FILE"]).read_text().strip()
engine = create_engine(DATABASE_URL, connect_args=connection_options, pool_pre_ping=True)


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


TENANT_MODELS = (Workload, Scan, PentestRun, PentestRequest, Team, TeamMember, Project)


class TenantSession(Session):
    """A new identity map for one authenticated tenant per request."""

    def __init__(self, bind, tenant_id: str, **kwargs):
        super().__init__(bind, **kwargs)
        self.tenant_id = tenant_id


@event.listens_for(TenantSession, "do_orm_execute")
def scope_query(state):
    if state.is_update or state.is_delete:
        raise RuntimeError("Bulk writes are not allowed in tenant sessions")
    if state.is_select:
        for model in TENANT_MODELS:
            state.statement = state.statement.options(with_loader_criteria(model, model.tenant_id == state.session.tenant_id, include_aliases=True))


@event.listens_for(TenantSession, "after_begin")
def database_tenant_context(session, transaction, connection):
    if connection.dialect.name == "postgresql":
        from sqlalchemy import text
        connection.execute(text("SELECT set_config('vigilai.tenant', :tenant, true)"), {"tenant": session.tenant_id})


@event.listens_for(TenantSession, "before_flush")
def scope_write(session, flush_context, instances):
    for record in list(session.new) + list(session.dirty) + list(session.deleted):
        if not isinstance(record, TENANT_MODELS):
            continue
        if record in session.new:
            record.tenant_id = session.tenant_id
        elif record.tenant_id != session.tenant_id:
            raise HTTPException(status_code=404, detail="Resource not found")
        for field, model in (("workload_id", Workload), ("team_id", Team)):
            related_id = getattr(record, field, None)
            if related_id and session.get(model, related_id) is None:
                raise HTTPException(status_code=404, detail="Related resource not found")
    if session.info.get("audit_actor") and not session.info.get("audited"):
        from .models import AuditEvent
        session.add(AuditEvent(tenant_id=session.tenant_id, actor=session.info["audit_actor"], action=session.info["audit_action"], resource=session.info["audit_path"]))
        session.info["audited"] = True


def get_session(request: Request) -> Generator[Session, None, None]:
    principal = getattr(request.state, "principal", None)
    if principal is None:
        # Tests that override authentication still run in the local tenant only.
        from .config import production
        if production():
            raise HTTPException(status_code=401, detail="Authentication required")
    with TenantSession(engine, principal.tenant_id if principal else "local") as session:
        if principal and request.method != "GET":
            session.info.update(audit_actor=principal.subject, audit_action=request.method, audit_path=request.url.path[:300])
        yield session

