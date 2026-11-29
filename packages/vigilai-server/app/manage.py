"""Host/operator-only production administration; never serves a public bootstrap route."""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
from datetime import timedelta

from sqlmodel import Session, select, delete

from .database import engine
from .identity import Principal, ROLES, audit, issue, password_hash
from .migrations import check_revision, upgrade
from .models import Account, AuditEvent, Credential, LoginBucket, Tenant, utcnow


def main():
    parser = argparse.ArgumentParser(description="VigilAI production administration")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("check")
    tenant = commands.add_parser("create-tenant")
    tenant.add_argument("--tenant", required=True)
    tenant.add_argument("--name", required=True)
    tenant.add_argument("--username", required=True)
    tenant.add_argument("--worker-token-file", required=True)
    tenant.add_argument("--agent-hosts", required=True, help="Comma-separated hostnames approved for this tenant")
    hosts = commands.add_parser("set-agent-hosts")
    hosts.add_argument("--tenant", required=True)
    hosts.add_argument("--agent-hosts", required=True)
    account = commands.add_parser("create-user")
    account.add_argument("--tenant", required=True)
    account.add_argument("--username", required=True)
    account.add_argument("--role", choices=sorted(ROLES), default="VIEWER")
    reset = commands.add_parser("reset-password")
    reset.add_argument("--username", required=True)
    key = commands.add_parser("worker-key")
    key.add_argument("--tenant", required=True)
    key.add_argument("--token-file", required=True)
    revoke = commands.add_parser("revoke-key")
    revoke.add_argument("--id", required=True)
    commands.add_parser("list-tenants")
    prune = commands.add_parser("prune")
    prune.add_argument("--days", type=int, default=90, help="Audit/expired credential retention in days (minimum 7)")
    args = parser.parse_args()
    if args.command == "migrate":
        upgrade(engine)
        if os.getenv("VIGILAI_APP_PASSWORD_FILE"):
            from .migrations import provision_postgres_role
            provision_postgres_role(engine, os.environ["VIGILAI_APP_PASSWORD_FILE"])
        print("Database migration complete.")
        return
    check_revision(engine)
    if args.command == "check":
        from .config import validate_production
        validate_production()
        print("Configuration and database revision checked. Run deployment smoke and isolation checks before release.")
        return
    with Session(engine) as session:
        if args.command == "prune":
            if args.days < 7:
                parser.error("Retention must be at least 7 days")
            cutoff = utcnow() - timedelta(days=args.days)
            session.exec(delete(Credential).where(Credential.expires_at < cutoff))
            session.exec(delete(LoginBucket).where(LoginBucket.window_start < utcnow() - timedelta(days=1)))
            session.exec(delete(AuditEvent).where(AuditEvent.created_at < cutoff))
            session.commit()
            print("Expired credentials, old login counters and audit events pruned according to the selected retention.")
            return
        if args.command == "list-tenants":
            print(json.dumps([{"id": t.id, "name": t.name} for t in session.exec(select(Tenant)).all()]))
            return
        if args.command == "revoke-key":
            credential = session.get(Credential, args.id)
            if credential is None:
                parser.error("Credential not found")
            credential.revoked = True
            session.add(credential)
            audit(session, Principal(credential.tenant_id, "host-operator", "OWNER"), "credential.revoked", credential.id)
            session.commit()
            print("Credential revoked.")
            return
        if args.command == "reset-password":
            account = session.exec(select(Account).where(Account.username == args.username.lower())).first()
            if account is None:
                parser.error("Account not found")
            password = getpass.getpass("New password (14+ characters): ")
            if password != getpass.getpass("Confirm password: "):
                parser.error("Passwords do not match")
            account.password_hash = password_hash(password)
            session.add(account)
            for credential in session.exec(select(Credential).where(Credential.account_id == account.id)).all():
                credential.revoked = True
                session.add(credential)
            audit(session, Principal(account.tenant_id, "host-operator", "OWNER"), "password.reset", account.id)
            session.commit()
            print("Password changed and all account sessions revoked.")
            return
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,62}", args.tenant) or args.tenant == "local":
            parser.error("Use a tenant slug of 2–63 lowercase letters/digits/hyphens, starting with a letter; local is reserved")
        tenant = session.get(Tenant, args.tenant)
        if args.command == "create-tenant":
            if tenant is not None:
                parser.error("Tenant already exists")
            tenant = Tenant(id=args.tenant, name=args.name, allowed_agent_hosts=args.agent_hosts.split(","))
            session.add(tenant)
            session.flush()
        elif tenant is None:
            parser.error("Tenant not found")
        principal = Principal(args.tenant, "host-operator", "OWNER")
        if args.command == "set-agent-hosts":
            tenant.allowed_agent_hosts = args.agent_hosts.split(",")
            session.add(tenant)
            audit(session, principal, "tenant.agent-hosts.updated")
            session.commit()
            print("Tenant host approvals updated. Global egress approval is also required.")
            return
        if args.command in {"create-tenant", "create-user"}:
            if not re.fullmatch(r"[a-zA-Z0-9@._+-]{3,200}", args.username):
                parser.error("Username must contain 3–200 letters, digits, @ . _ + or -")
            if session.exec(select(Account).where(Account.username == args.username.lower())).first():
                parser.error("Username already exists")
            password = getpass.getpass("Password (14+ characters): ")
            if password != getpass.getpass("Confirm password: "):
                parser.error("Passwords do not match")
            account = Account(tenant_id=tenant.id, username=args.username.lower(), role="OWNER" if args.command == "create-tenant" else args.role, password_hash=password_hash(password))
            session.add(account)
            audit(session, principal, "account.created", account.id)
        if args.command in {"create-tenant", "worker-key"}:
            destination = Path(args.worker_token_file if args.command == "create-tenant" else args.token_file)
            if destination.exists() and destination.stat().st_size:
                parser.error("Token file already contains a key; choose a new file and revoke the old key after rotation")
            token, credential = issue(session, tenant.id, "WORKER", "production worker", hours=24 * 90)
            destination.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w") as output:
                output.write(token)
            audit(session, principal, "worker-key.created", credential.id)
            print(f"Worker credential id: {credential.id}; secret written to the specified file (expires in 90 days).")
        session.commit()
        print("Administration change saved.")


if __name__ == "__main__":
    main()
