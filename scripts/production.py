"""Linux Docker production operations. Keeps evaluation files and volumes separate."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".production"
COMPOSE = ROOT / "deploy/production/compose.yml"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def public_check(origin: str, *, check_http_redirect: bool = True) -> None:
    """Check the public gateway with system TLS trust and no credentials."""
    parts = urlsplit(origin)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.path not in {"", "/"} or parts.query or parts.fragment
            or not re.fullmatch(r"[a-zA-Z0-9.-]+(?::[0-9]+)?", parts.netloc)):
        raise ValueError("Provide an HTTPS origin such as https://app.example.com")
    origin = f"https://{parts.netloc.lower()}"
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(url: str):
        try:
            with client.open(url, timeout=10) as response:
                return response.status, response.headers
        except urllib.error.HTTPError as response:
            with response:
                return response.code, response.headers
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ValueError(f"Could not reach {url}: {error}") from error

    status, headers = request(origin + "/")
    if status != 200 or "text/html" not in headers.get("Content-Type", "").lower():
        raise ValueError(f"Expected an HTTPS landing page at {origin} (received HTTP {status})")
    hsts = headers.get("Strict-Transport-Security", "")
    csp = {directive.strip().lower() for directive in headers.get("Content-Security-Policy", "").split(";")}
    if not re.search(r"(?i)(?:^|;)\s*max-age\s*=\s*[1-9][0-9]*\s*(?:;|$)", hsts):
        raise ValueError("Expected an enabled Strict-Transport-Security policy")
    if "frame-ancestors 'none'" not in csp or headers.get("X-Frame-Options", "").upper() != "DENY":
        raise ValueError("Expected gateway headers that deny framing")
    if headers.get("X-Content-Type-Options", "").lower() != "nosniff":
        raise ValueError("Expected the gateway to disable content-type sniffing")

    status, _ = request(origin + "/login")
    if status != 200:
        raise ValueError(f"Expected the public sign-in page (received HTTP {status})")
    for protected in ("/console", "/api/control/workloads"):
        status, headers = request(origin + protected)
        target = urlsplit(urljoin(origin + protected, headers.get("Location", "")))
        login_redirect = (
            status in {302, 303, 307, 308} and f"{target.scheme}://{target.netloc}" == origin
            and target.path == "/login" and parse_qs(target.query).get("from") == [protected]
        )
        if not login_redirect and not (protected.startswith("/api/") and status in {401, 403}):
            raise ValueError(f"Unexpected anonymous response from {protected} (HTTP {status})")
    if check_http_redirect:
        status, headers = request(f"http://{parts.hostname}/")
        if status not in {301, 308} or headers.get("Location") != origin + "/":
            raise ValueError("The HTTP listener did not permanently redirect to the configured HTTPS origin")
    print(f"Public gateway checks passed for {origin}: TLS, security headers, and anonymous access boundaries.")


def run(*arguments: str, **kwargs):
    return subprocess.run(["docker", "compose", "-p", "vigilai-production", "--env-file", str(STATE / ".env"), "-f", str(COMPOSE), *arguments], cwd=ROOT, check=True, **kwargs)


def stop_workers() -> None:
    result = subprocess.run(["docker", "ps", "-q", "--filter", "label=com.docker.compose.project=vigilai-production", "--filter", "label=com.docker.compose.service=worker"], check=True, capture_output=True, text=True)
    identifiers = result.stdout.split()
    if identifiers:
        subprocess.run(["docker", "stop", *identifiers], check=True)


def initialize(domain: str, email: str, hosts: str, release: str) -> None:
    for hostname in [domain, *hosts.split(",")]:
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", hostname) or "." not in hostname or ".." in hostname:
            raise ValueError("Use explicit lowercase DNS hostnames, without ports, wildcards, URLs or trailing dots")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("A valid ACME contact email is required")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", release):
        raise ValueError("Invalid release tag")
    if STATE.exists() and any(STATE.iterdir()):
        raise ValueError("Production settings already exist; not overwriting secrets")
    STATE.mkdir(mode=0o700, exist_ok=True)
    os.chmod(STATE, 0o700)
    (STATE / "database-password").write_text(secrets.token_hex(32))
    (STATE / "application-password").write_text(secrets.token_hex(32))
    (STATE / "worker-token").touch(mode=0o600)
    (STATE / "allowed-agents.txt").write_text("\n".join(hosts.split(",")) + "\n")
    (STATE / ".env").write_text(f"VIGILAI_DOMAIN={domain}\nACME_EMAIL={email}\nVIGILAI_ALLOWED_AGENT_HOSTS={hosts}\nVIGILAI_STATE_DIR={STATE}\nVIGILAI_RELEASE={release}\n")
    os.chmod(STATE / ".env", 0o600)
    # The enclosing directory is 0700. Authorized container users must be able
    # to read individual bind-mounted Compose secrets regardless of host UID.
    os.chmod(STATE / "database-password", 0o444)
    os.chmod(STATE / "application-password", 0o444)
    os.chmod(STATE / "allowed-agents.txt", 0o444)
    print("Production settings created in .production; local evaluation files were untouched.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--domain", required=True)
    init.add_argument("--email", required=True)
    init.add_argument("--agent-hosts", required=True)
    init.add_argument("--release", required=True, help="Use the reviewed Git commit or release tag")
    for name in ("build", "start", "up", "stop", "status", "logs", "check", "migrate", "backup", "list-backups"):
        commands.add_parser(name)
    admin = commands.add_parser("admin")
    admin.add_argument("arguments", nargs=argparse.REMAINDER)
    restore = commands.add_parser("restore")
    restore.add_argument("file")
    restore.add_argument("--confirm-restore", action="store_true")
    smoke = commands.add_parser("smoke")
    smoke.add_argument("--username")
    public = commands.add_parser("public-check", help="Verify a deployed gateway from an external workstation")
    public.add_argument("--origin", required=True)
    worker = commands.add_parser("start-worker")
    worker.add_argument("--tenant", required=True)
    worker.add_argument("--token-file", required=True, help="Name of the token file inside .production")
    args = parser.parse_args()
    if args.command == "public-check":
        public_check(args.origin)
        return
    if os.name != "posix":
        parser.error("Production operations run on the target Linux server. Use Start-Local.cmd for Windows evaluation.")
    if args.command == "init":
        initialize(args.domain, args.email, args.agent_hosts, args.release)
        return
    if not (STATE / ".env").is_file():
        parser.error("Run init on the Linux server first")
    if args.command == "build":
        run("build", "--pull")
    elif args.command == "check":
        run("config", "--quiet")
        run("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.manage", "check")
        run("run", "--rm", "--no-deps", "--entrypoint", "caddy", "gateway", "validate", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
    elif args.command == "migrate":
        run("up", "-d", "--wait", "postgres")
        run("run", "--rm", "migrate")
    elif args.command == "admin":
        run("run", "--rm", "--no-deps", "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{STATE}:/bootstrap", "migrate", "python", "-m", "app.manage", *args.arguments)
        for token in STATE.glob("*token*"):
            if token.is_file() and token.stat().st_size:
                os.chmod(token, 0o444)
    elif args.command in {"start", "up"}:
        token_file = STATE / "worker-token"
        settings = dict(line.split("=", 1) for line in (STATE / ".env").read_text().splitlines() if "=" in line)
        if settings.get("VIGILAI_WORKER_TOKEN_FILE"):
            token_file = Path(settings["VIGILAI_WORKER_TOKEN_FILE"])
        if not token_file.is_file() or not token_file.stat().st_size:
            parser.error("Create the first tenant and worker key before starting the stack")
        if args.command == "start":
            run("config", "--quiet")
            run("up", "-d", "--wait", "postgres")
            run("run", "--rm", "--no-deps", "migrate", "python", "-m", "app.manage", "check")
            run("run", "--rm", "--no-deps", "--entrypoint", "caddy", "gateway", "validate", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
        run("up", "-d", "--wait")
        run("exec", "-T", "gateway", "caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
        print("Production services started. Open https://" + settings["VIGILAI_DOMAIN"])
    elif args.command == "stop":
        stop_workers()
        run("stop")
    elif args.command == "status":
        run("ps", "-a")
    elif args.command == "logs":
        run("logs", "--tail", "100", "-f", "server", "worker", "gateway", "egress")
    elif args.command == "backup":
        directory = STATE / "backups"
        directory.mkdir(mode=0o700, exist_ok=True)
        destination = directory / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".dump")
        with destination.open("xb") as output:
            try:
                run("exec", "-T", "postgres", "pg_dump", "-U", "vigilai_admin", "-d", "vigilai", "--format=custom", stdout=output)
            except Exception:
                destination.unlink(missing_ok=True)
                raise
        os.chmod(destination, 0o600)
        print(f"Database backup saved: {destination}. Copy it to encrypted off-host storage.")
    elif args.command == "list-backups":
        for backup in sorted((STATE / "backups").glob("*.dump")):
            print(backup.name)
    elif args.command == "restore":
        backup = Path(args.file).resolve()
        if not args.confirm_restore or not backup.is_file():
            parser.error("Restoring replaces database contents. Supply an existing backup and --confirm-restore.")
        stop_workers()
        run("stop", "gateway", "console", "worker", "server")
        with backup.open("rb") as source:
            run("exec", "-T", "postgres", "pg_restore", "-U", "vigilai_admin", "-d", "vigilai", "--clean", "--if-exists", "--no-owner", "--single-transaction", stdin=source)
        print("Restored. Run migrate, check and up, then smoke. Other tenant workers must remain stopped until verified.")
    elif args.command == "start-worker":
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", args.tenant):
            parser.error("Invalid tenant slug")
        token_path = (STATE / args.token_file).resolve()
        if token_path.parent != STATE.resolve() or not token_path.is_file() or not token_path.stat().st_size:
            parser.error("Use an existing nonempty token file directly inside .production")
        os.chmod(token_path, 0o444)
        environment = {**os.environ, "VIGILAI_WORKER_TOKEN_FILE": str(token_path)}
        run("run", "-d", "--no-deps", "--name", f"vigilai-production-worker-{args.tenant}", "worker", env=environment)
    elif args.command == "smoke":
        settings = dict(line.split("=", 1) for line in (STATE / ".env").read_text().splitlines() if "=" in line)
        origin = "https://" + settings["VIGILAI_DOMAIN"]
        assert urllib.request.urlopen(origin, timeout=15).status == 200
        run("exec", "-T", "server", "python", "-c", "import urllib.request; assert urllib.request.urlopen('http://localhost:8000/ready', timeout=5).status == 200; print('Database readiness passed')")
        # A direct external socket must fail: only the egress proxy has an external network.
        run("exec", "-T", "server", "python", "-c", "import socket; s=socket.socket(); s.settimeout(3); result=s.connect_ex(('1.1.1.1',443)); assert result != 0, 'Direct internet egress unexpectedly succeeded'; print('Direct egress is blocked')")
        run("exec", "-T", "server", "python", "-c", "import httpx; r=httpx.get('http://169.254.169.254/',proxy='http://egress:3128',timeout=5,trust_env=False); assert r.status_code == 403; print('Metadata proxy access denied')")
        if args.username:
            password = getpass.getpass("Account password for HTTPS smoke check: ")
            jar = http.cookiejar.CookieJar()
            client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            login = urllib.request.Request(origin + "/api/auth/login", data=json.dumps({"username": args.username, "password": password}).encode(), headers={"Content-Type": "application/json", "Origin": origin})
            result = client.open(login, timeout=20)
            cookie = result.headers.get("Set-Cookie", "").lower()
            assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie
            assert client.open(origin + "/api/control/workloads", timeout=20).status == 200
            client.open(urllib.request.Request(origin + "/api/auth/logout", data=b"{}", headers={"Origin": origin}), timeout=15)
            print("HTTPS sign-in, secure cookie, tenant API and logout passed.")
        print("Smoke checks passed. Cross-tenant tests and an off-host restore rehearsal remain release requirements.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"Production command failed: {error}", file=sys.stderr)
        sys.exit(1)
