"""Isolated PostgreSQL/RLS, production HTTPS console and egress verification.

Requires Docker. Creates a separate Compose project and test-only database.
Leaves its test database available for inspection; never deletes volumes.
"""
from pathlib import Path
import json
import os
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".verification-production-containers"
STATE.mkdir(exist_ok=True)
for name in ("database-password", "application-password"):
    if not (STATE / name).exists():
        (STATE / name).write_text(secrets.token_hex(32))
(STATE / "worker-token").touch(exist_ok=True)
(STATE / "allowed-agents.txt").write_text("example.com\n")
(STATE / "Caddyfile").write_text((ROOT / "deploy/production/Caddyfile").read_text().replace("{$VIGILAI_DOMAIN} {", "localhost {\n    tls internal"))
(STATE / ".env").write_text(f"VIGILAI_DOMAIN=localhost:3443\nACME_EMAIL=test@example.com\nVIGILAI_ALLOWED_AGENT_HOSTS=example.com\nVIGILAI_STATE_DIR={STATE.as_posix()}\nVIGILAI_RELEASE=verify-20261111\n")
(STATE / "override.yml").write_text(f"services:\n  gateway:\n    ports: !override [\"127.0.0.1:3443:443\"]\n    volumes:\n      - {STATE.as_posix()}/Caddyfile:/etc/caddy/Caddyfile:ro\n")
BASE = ["docker", "compose", "-p", "vigilai-production-verification", "--env-file", str(STATE / ".env"), "-f", str(ROOT / "deploy/production/compose.yml"), "-f", str(STATE / "override.yml")]


def run(*args, capture=False):
    return subprocess.run([*BASE, *args], cwd=ROOT, check=True, text=True, stdout=subprocess.PIPE if capture else None)


def main():
    run("config", "--quiet")
    run("build", "server", "worker", "console", "egress")
    run("up", "-d", "--wait", "postgres", "egress")
    run("run", "--rm", "migrate")
    cli_username = "cli-" + secrets.token_hex(5)
    subprocess.run([*BASE, "run", "--rm", "-T", "--no-deps", "migrate", "python", "-m", "app.manage", "create-tenant", "--tenant", cli_username, "--name", "CLI verification", "--username", cli_username, "--agent-hosts", "example.com", "--worker-token-file", "/tmp/cli-worker-token"], input="CLI-test-password-DoNotUse99\nCLI-test-password-DoNotUse99\n", text=True, capture_output=True, check=True)
    print("PASS: operator tenant bootstrap and private password input.")
    seed = '''
import json
from sqlmodel import Session, select
from app.database import engine
from app.identity import password_hash, issue
from app.models import Tenant, Account
result = {}
with Session(engine) as s:
 for slug in ('alpha','bravo'):
  if not s.get(Tenant,slug): s.add(Tenant(id=slug,name=slug,allowed_agent_hosts=['example.com']))
 s.flush()
 for username,tenant,role in [('owner-a','alpha','OWNER'),('owner-b','bravo','OWNER'),('viewer-a','alpha','VIEWER')]:
  a=s.exec(select(Account).where(Account.username==username)).first()
  if not a: a=Account(username=username,tenant_id=tenant,role=role,password_hash=password_hash('Container-test-password-DoNotUse99')); s.add(a); s.flush()
  token,_=issue(s,tenant,role,'test',a.id); result[username]=token
 worker,_=issue(s,'alpha','WORKER','test worker'); result['worker']=worker
 s.commit()
print(json.dumps(result))
'''
    result = run("run", "--rm", "--no-deps", "migrate", "python", "-c", seed, capture=True)
    tokens = json.loads(result.stdout.strip().splitlines()[-1])
    (STATE / "worker-token").write_text(tokens["worker"])
    run("up", "-d", "--wait", "server", "console", "worker", "gateway")
    run("exec", "-T", "gateway", "caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile")
    ca = STATE / "test-ca.pem"
    ca.write_text(run("exec", "-T", "gateway", "cat", "/data/caddy/pki/authorities/local/root.crt", capture=True).stdout)
    # Trust the isolated stack's own CA in this process and keep hostname validation enabled.
    subprocess.run([
        sys.executable, "-c",
        "from production import public_check; public_check('https://localhost:3443', check_http_redirect=False)",
    ], cwd=ROOT / "scripts", env={**os.environ, "SSL_CERT_FILE": str(ca)}, check=True)
    # Test inside the running production server using its restricted DB role.
    check = '''
import asyncio, json, os, socket
import httpx
from sqlalchemy import text
from sqlmodel import Session
from app.database import engine, TenantSession
from app.models import Workload
tokens=json.loads(os.environ['TEST_TOKENS'])
with Session(engine) as s:
 assert s.execute(text('SELECT current_user')).scalar()=='vigilai_app'
 assert not s.execute(text("SELECT rolbypassrls OR rolsuper FROM pg_roles WHERE rolname=current_user")).scalar()
 assert s.execute(text('SELECT count(*) FROM workload')).scalar()==0
with TenantSession(engine,'alpha') as s:
 w=Workload(name='rls-check',source_path='agent.py'); s.add(w); s.commit(); item=w.id
with engine.connect() as c:
 assert c.execute(text('SELECT count(*) FROM workload')).scalar()==0
with TenantSession(engine,'bravo') as s: assert s.get(Workload,item) is None
async def checks():
 async with httpx.AsyncClient(base_url='http://localhost:8000',trust_env=False,timeout=10) as client:
  auth=lambda n:{'Authorization':'Bearer '+tokens[n]}
  assert (await client.get('/api/v1/workloads')).status_code==401
  assert len((await client.get('/api/v1/workloads',headers=auth('owner-a'))).json())>=1
  assert (await client.get('/api/v1/workloads/'+item,headers=auth('owner-b'))).status_code==404
  assert (await client.delete('/api/v1/workloads/'+item,headers=auth('viewer-a'))).status_code==403
asyncio.run(checks())
sock=socket.socket(); sock.settimeout(2); assert sock.connect_ex(('1.1.1.1',443))!=0; sock.close()
response=httpx.get('http://169.254.169.254/',proxy='http://egress:3128',trust_env=False,timeout=5)
assert response.status_code==403
print('PASS: restricted PostgreSQL role, raw SQL row isolation, scoped writes, production auth/RBAC, blocked direct egress and denied metadata proxy request.')
'''
    # Pass test secrets on stdin rather than process arguments or terminal output.
    wrapper = "import os,sys; os.environ['TEST_TOKENS']=sys.stdin.readline(); exec(sys.stdin.read())"
    subprocess.run([*BASE, "exec", "-T", "server", "python", "-c", wrapper], input=json.dumps(tokens) + "\n" + check, text=True, check=True)
    backup = STATE / "restore-verification.dump"
    with backup.open("wb") as output:
        subprocess.run([*BASE, "exec", "-T", "postgres", "pg_dump", "-U", "vigilai_admin", "-d", "vigilai", "--format=custom"], stdout=output, check=True)
    restored = "vigilai_restore_verify_" + secrets.token_hex(4)
    run("exec", "-T", "postgres", "createdb", "-U", "vigilai_admin", restored)
    with backup.open("rb") as source:
        subprocess.run([*BASE, "exec", "-T", "postgres", "pg_restore", "-U", "vigilai_admin", "-d", restored, "--no-owner", "--single-transaction"], stdin=source, check=True)
    count = run("exec", "-T", "postgres", "psql", "-U", "vigilai_admin", "-d", restored, "-tAc", "SELECT count(*) FROM account", capture=True)
    assert int(count.stdout.strip()) >= 3
    print("PASS: custom-format PostgreSQL backup restored into a separate test database with account records intact.")
    print("HTTPS verification endpoint: https://localhost:3443 (test-only internal CA).")
    print("Run tests/browser-production.cjs while this test stack is running, then stop it with the printed command.")
    print("Stop command: docker compose -p vigilai-production-verification --env-file .verification-production-containers/.env -f deploy/production/compose.yml -f .verification-production-containers/override.yml stop")


if __name__ == "__main__":
    main()
