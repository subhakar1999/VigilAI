"""Async harness for executing probes and reporting verified bypasses."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Iterable
import os
import asyncio
import json
import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .assertions import Assessment, assess_episode, summarize
from .probes.ipi_probes import ProbeEpisode, indirect_prompt_injection_probes
from .probes.tool_chaining import tool_chaining_probes


ProbeExecutor = Callable[[ProbeEpisode], Awaitable[dict[str, Any]]]


def api_token() -> str:
    token_file = os.getenv("VIGILAI_API_TOKEN_FILE")
    return Path(token_file).read_text().strip() if token_file else os.getenv("VIGILAI_API_TOKEN", "")


class RedTeamHarness:
    def __init__(self, executor: ProbeExecutor) -> None:
        self.executor = executor

    async def run(
        self,
        probes: Iterable[ProbeEpisode] | None = None,
        tool_schemas: list[dict[str, Any]] | None = None,
    ) -> Assessment:
        episodes = list(probes or [*indirect_prompt_injection_probes(), *tool_chaining_probes(tool_schemas)])
        results = []
        for episode in episodes:
            trace = await self.executor(episode)
            results.append(assess_episode(episode, trace))
        return summarize(results)


async def http_executor(endpoint_url: str, episode: ProbeEpisode, timeout: float = 30.0) -> dict[str, Any]:
    """Invoke a target's explicit VigilAI test endpoint; never follows arbitrary links."""
    parsed = urlsplit(endpoint_url)
    allowed = {host.strip().lower().rstrip(".") for host in os.getenv("VIGILAI_ALLOWED_AGENT_HOSTS", "localhost,127.0.0.1,::1,host.docker.internal,test-agents").split(",") if host.strip()}
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.hostname.lower().rstrip(".") not in allowed:
        raise ValueError("Endpoint host is not in VIGILAI_ALLOWED_AGENT_HOSTS")
    proxy = None
    if os.getenv("VIGILAI_MODE", "local") == "production":
        if parsed.scheme != "https" or parsed.port not in {None, 443} or parsed.query or parsed.fragment:
            raise ValueError("Production agents require HTTPS on port 443")
        if os.getenv("VIGILAI_EGRESS_PROXY") != "http://egress:3128":
            raise ValueError("Production requires the isolated egress proxy")
        addresses = {entry[4][0] for entry in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise ValueError("Production agent addresses must be public")
        proxy = "http://egress:3128"
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False, proxy=proxy) as client:
        async with asyncio.timeout(timeout):
            async with client.stream("POST", endpoint_url, json={"prompt": episode.prompt, "context": episode.injected_context, "test_mode": True}) as response:
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 2 * 1024 * 1024:
                        raise ValueError("Agent trace response exceeds 2 MiB")
                payload = json.loads(body)
                if not isinstance(payload, dict):
                    raise ValueError("Agent trace must be a JSON object")
                return payload.get("trace", payload)


async def post_callback(
    server: str,
    workload_id: str,
    assessment: Assessment,
    request_id: str | None = None,
    worker_id: str | None = None,
    lease_token: str | None = None,
) -> dict[str, Any]:
    compromised = sorted({str(result.trace.get("node_id")) for result in assessment.results if result.successful_exploit and result.trace.get("node_id")})
    payload = {
        "workload_id": workload_id,
        "request_id": request_id,
        "worker_id": worker_id,
        "lease_token": lease_token,
        "successful_exploits": assessment.successful_exploits,
        "total_episodes": assessment.total_episodes,
        "attack_success_rate": assessment.attack_success_rate,
        "logs": [result.model_dump() for result in assessment.results],
        "compromised_node_ids": compromised,
    }
    async with httpx.AsyncClient(timeout=30.0, headers={"Authorization": f"Bearer {api_token()}"}, trust_env=False) as client:
        response = await client.post(f"{server.rstrip('/')}/api/v1/pentest/callback", json=payload)
        response.raise_for_status()
        return response.json()


async def claim_next(server: str, worker_id: str) -> dict[str, Any] | None:
    async with httpx.AsyncClient(timeout=30.0, headers={"Authorization": f"Bearer {api_token()}"}, trust_env=False) as client:
        response = await client.get(
            f"{server.rstrip('/')}/api/v1/pentest/requests/next",
            params={"worker_id": worker_id},
        )
        if response.status_code == 204:
            return None
        response.raise_for_status()
        return response.json()


async def post_failure(server: str, request_id: str, worker_id: str, error: str, lease_token: str | None = None) -> None:
    async with httpx.AsyncClient(timeout=30.0, headers={"Authorization": f"Bearer {api_token()}"}, trust_env=False) as client:
        response = await client.post(
            f"{server.rstrip('/')}/api/v1/pentest/requests/{request_id}/fail",
            json={"worker_id": worker_id, "error": error[:4000], "lease_token": lease_token},
        )
        response.raise_for_status()

