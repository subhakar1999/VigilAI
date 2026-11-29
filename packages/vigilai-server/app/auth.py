"""Control-plane bearer token authentication."""
import hmac
import os

from fastapi import HTTPException, Request


def require_api_token(request: Request) -> None:
    from .config import production
    from .identity import Principal, authenticate, authorize
    if request.url.path in {"/health", "/ready"} or request.method == "OPTIONS":
        return
    if production():
        if request.url.path == "/api/v1/auth/login" and request.method == "POST":
            return
        authorization = request.headers.get("Authorization", "")
        principal = authenticate(authorization[7:] if authorization.startswith("Bearer ") else "")
        authorize(principal, request.method, request.url.path)
        request.state.principal = principal
        return
    expected = os.getenv("VIGILAI_API_TOKEN", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="Control plane API token is not configured")
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not hmac.compare_digest(authorization[7:].encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Valid API bearer token required", headers={"WWW-Authenticate": "Bearer"})
    request.state.principal = Principal("local", "local-operator", "OWNER")
