"""Internal Vercel API for accounts, inventory, and stored assessment reports."""
from contextlib import asynccontextmanager
import os
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.routing import APIRoute

from .auth import require_api_token
from .config import production, validate_production
from .database import engine
from .identity import router as identity_router
from .main import SessionDependency, app as docker_app, submit_scan
from .middleware import ProductionBoundary
from .migrations import check_revision
from .schemas import ScanResponse, ScanSubmission


def require_hosted_production() -> None:
    try:
        if not production():
            raise RuntimeError("Production mode is required")
        validate_production(require_agent_egress=False)
        if urlsplit(os.environ["VIGILAI_DATABASE_URL"]).username != "vigilai_app":
            raise RuntimeError("The Vercel API requires the restricted vigilai_app database role")
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503, "Vercel production settings are incomplete") from exc


@asynccontextmanager
async def lifespan(_: FastAPI):
    require_hosted_production()
    check_revision(engine)
    yield


# This deployment has no agent egress proxy. Register only routes that operate
# on the database. New control-plane routes require an explicit review here.
WORKSPACE_ROUTES = {
    "/health",
    "/ready",
    "/api/v1/workloads",
    "/api/v1/workloads/{workload_id}",
    "/api/v1/teams",
    "/api/v1/teams/{team_id}",
    "/api/v1/teams/{team_id}/members",
    "/api/v1/teams/{team_id}/members/{member_id}",
    "/api/v1/projects",
    "/api/v1/projects/{project_id}",
    "/api/v1/projects/{project_id}/workloads",
}

app = FastAPI(
    title="VigilAI Workspace API",
    lifespan=lifespan,
    dependencies=[Depends(require_hosted_production), Depends(require_api_token)],
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.add_middleware(ProductionBoundary)
app.include_router(identity_router)
app.include_router(APIRouter(routes=[
    route for route in docker_app.routes
    if isinstance(route, APIRoute) and route.path in WORKSPACE_ROUTES
]))


@app.post("/api/v1/scans/submit", status_code=201, response_model=ScanResponse)
def import_source_scan(payload: ScanSubmission, session: SessionDependency) -> ScanResponse:
    if payload.workload.endpoint_url:
        raise HTTPException(400, "Import a source scan without an agent endpoint on Vercel")
    return submit_scan(payload, session)
