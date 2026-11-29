"""Explicit outbound target policy for agent endpoint discovery."""
import os
import ipaddress
import socket
from urllib.parse import urlsplit


def require_allowed_endpoint(url: str) -> None:
    parsed = urlsplit(url)
    allowed = {host.strip().lower().rstrip(".") for host in os.getenv("VIGILAI_ALLOWED_AGENT_HOSTS", "localhost,127.0.0.1,::1,host.docker.internal,test-agents").split(",") if host.strip()}
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.hostname.lower().rstrip(".") not in allowed:
        raise ValueError("Endpoint host is not in VIGILAI_ALLOWED_AGENT_HOSTS")
    if os.getenv("VIGILAI_MODE", "local") == "production":
        if parsed.scheme != "https" or parsed.port not in {None, 443} or parsed.query or parsed.fragment:
            raise ValueError("Production agents require HTTPS on port 443")
        try:
            addresses = {entry[4][0] for entry in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)}
        except OSError as exc:
            raise ValueError("Agent DNS resolution failed") from exc
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise ValueError("Production agent addresses must be public; private, loopback and metadata networks are forbidden")


def egress_proxy() -> str | None:
    if os.getenv("VIGILAI_MODE", "local") != "production":
        return None
    if os.getenv("VIGILAI_EGRESS_PROXY") != "http://egress:3128":
        raise ValueError("Production endpoint traffic requires the isolated egress proxy")
    return "http://egress:3128"
