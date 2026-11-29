"""Explicit operating modes and fail-closed production configuration."""
import os
from urllib.parse import urlsplit


def production() -> bool:
    mode = os.getenv("VIGILAI_MODE", "local")
    if mode not in {"local", "production"}:
        raise RuntimeError("VIGILAI_MODE must be local or production")
    return mode == "production"


def validate_production(*, require_agent_egress: bool = True) -> None:
    if not production():
        return
    if not os.getenv("VIGILAI_DATABASE_URL", "").startswith("postgresql+psycopg://"):
        raise RuntimeError("Production requires PostgreSQL with the psycopg driver")
    origin = urlsplit(os.getenv("VIGILAI_PUBLIC_ORIGIN", ""))
    if origin.scheme != "https" or not origin.hostname or origin.path not in {"", "/"} or origin.username:
        raise RuntimeError("Production requires an HTTPS VIGILAI_PUBLIC_ORIGIN")
    if not require_agent_egress:
        return
    if os.getenv("VIGILAI_EGRESS_PROXY", "") != "http://egress:3128":
        raise RuntimeError("Production requires the isolated egress proxy")
    if not os.getenv("VIGILAI_ALLOWED_AGENT_HOSTS", "").strip():
        raise RuntimeError("Production requires explicit allowed agent hosts")
