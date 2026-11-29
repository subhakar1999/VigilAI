# VigilAI: local evaluation and Linux production

Two independent deployments are provided. The Windows evaluation commands, root `.env` and SQLite volume remain available. Production uses `deploy/production/compose.yml`, an ignored `.production/` directory, PostgreSQL and its own Docker project/volumes. Never reuse evaluation secrets or publish the evaluation Compose stack as production.

Production controls are implemented and exercised in an isolated Docker deployment. This is a single-host deployment, not a high-availability service or a guarantee of security. Complete the release checks below on your actual host before accepting customer data.

## Local evaluation

From the repository on Windows:

```powershell
.\Start-Local.cmd
# Optional real model/agent/workflow examples, in another terminal:
.\Start-AI-Examples.cmd
# Stop evaluation services while retaining saved records:
.\Stop-Local.cmd
```

Open `http://localhost:3000`. Evaluation uses the shared username/password in the root `.env`, synthetic fixtures and optional Ollama examples. It remains deliberately separate from production identities and data.

## Production prerequisites

For an Azure host, start with [deploy/azure/README.md](deploy/azure/README.md). Its Terraform configuration prepares an Ubuntu VM, SSH restrictions and public HTTP/HTTPS in Central India; then follow the same application setup and release checks below. Azure trial credit, region/quota and retained disk/IP charges must be checked separately. Local evaluation remains unchanged.

- A Linux server you administer, Docker Engine with Compose v2 supporting `up --wait`, Git and Python 3.11+.
- A DNS name pointing to that host. Permit inbound TCP 80/443 for Caddy HTTPS. Restrict SSH to administrators. PostgreSQL, API, worker and proxy publish no host ports.
- Public HTTPS agent endpoints that you own or are authorized to assess. Production deliberately rejects localhost, private/link-local addresses, embedded credentials, URL queries/fragments and non-443 target ports. Use evaluation for local agents. An authenticated-agent adapter is not provided; do not put API keys in target URLs.
- Encrypted host disks, controlled Docker access and encrypted off-host backup storage. Docker access is host-administrator access. Set capacity and limits from a load test appropriate to your expected tenants and scan sizes.

Run all following commands **on the Linux host**, from the repository root. Substitute your actual domain, contact, tenant and agent hostnames; example domains are placeholders.

## First deployment

```bash
git clone https://github.com/subhakar1999/VigilAI.git
cd VigilAI
# Check out a reviewed commit/tag before building; do not deploy an unreviewed working tree.
git checkout YOUR_REVIEWED_COMMIT

python3 scripts/production.py init \
  --domain app.your-domain.com \
  --email ops@your-domain.com \
  --agent-hosts agent.your-domain.com \
  --release YOUR_REVIEWED_COMMIT

python3 scripts/production.py build
python3 scripts/production.py migrate

# Prompts privately for the first owner's password and confirmation (14–256 characters).
python3 scripts/production.py admin create-tenant \
  --tenant acme --name 'Acme' --username owner@your-domain.com \
  --agent-hosts agent.your-domain.com \
  --worker-token-file /bootstrap/worker-token

python3 scripts/production.py check
python3 scripts/production.py up
python3 scripts/production.py smoke --username owner@your-domain.com
```

Open `https://app.your-domain.com`. Caddy obtains a public certificate after DNS and firewall configuration are correct. The smoke command verifies the real certificate chain; it does not disable TLS validation. Initial certificate issuance can take time—inspect logs before retrying.

`init` creates independent database passwords, settings and a proxy host list without displaying secrets or modifying local evaluation files. It refuses to overwrite an existing production configuration. The `.production` directory is mode 0700; selected secret files are readable inside explicitly authorized containers. They must remain protected by the enclosing directory, encrypted disks and host access controls. Compose secrets are local bind mounts, not an encrypted secret manager.

The migration runs with a privileged database administration credential. The running API uses a separate non-superuser role with DML permissions and forced row-level policies. Existing evaluation records, if a database is migrated manually, stay in the reserved `local` tenant; they are not automatically assigned to a customer. The normal production deployment creates an independent empty database.

## Start an existing production server from Windows

After completing the Linux first-deployment steps above, run this from Windows:

```powershell
.\Start-Production.cmd -Server deploy@your-server -RepositoryPath /srv/VigilAI
```

The Windows machine needs OpenSSH Client. The SSH account must be able to run Docker on the Linux host. Supply your actual SSH account/hostname and Linux checkout path. Existing SSH configuration and authentication are used; verify a new host's fingerprint when SSH asks.

For a non-default SSH port or key:

```powershell
.\Start-Production.cmd -Server deploy@your-server -RepositoryPath /srv/VigilAI -Port 2222 -IdentityFile "$env:USERPROFILE\.ssh\id_ed25519"
.\Start-Production.cmd -Help
```

The launcher calls the following Linux command on that host:

```bash
python3 scripts/production.py start
```

`start` checks Compose configuration and the existing worker credential, starts PostgreSQL, verifies the database revision and HTTPS configuration, then starts the production services, waits for readiness and reloads the gateway configuration. It does not initialize secrets, build images, create accounts or run migrations. Complete those explicit steps in the first-deployment/update instructions first. On failure it reports a nonzero exit status. A failed check can leave PostgreSQL running for diagnosis; it does not delete saved data. Additional tenant workers still use their separate `start-worker` commands.

The `.cmd` launcher does not start the production stack on Windows or change local evaluation services.

## Account administration

In production, use **Access & API keys** in the dashboard to create accounts, disable non-owner accounts, change your password, create service keys and revoke credentials. Password changes revoke every session for that account. Account disablement and key revocation apply on the next request. Sessions last eight hours; service keys expire after at most 90 days and their plaintext is returned only when created. Each account belongs to one tenant; usernames are globally unique. Public self-service signup is intentionally unavailable.

| Role | Allowed actions within its tenant |
| --- | --- |
| VIEWER | Read workloads, projects and teams |
| ANALYST | Viewer access plus source submission, endpoint onboarding and test triggering |
| MAINTAINER | Analyst access plus workload deletion and project creation/association |
| ADMIN / OWNER | Tenant administration, team/member management, accounts and service keys |
| WORKER service key | Lease tenant jobs, read a workload and submit fenced results/failures; cannot trigger tests or administer tenants |

Team membership roles remain descriptive; **account roles** enforce authorization. Disabling owners is restricted to prevent accidental lockout; owner offboarding requires a reviewed host-operator/database procedure. There is no MFA, SSO, email invitation/reset delivery or billing integration in this release.

Host administration is also available:

```bash
python3 scripts/production.py admin list-tenants
python3 scripts/production.py admin create-user \
  --tenant acme --username analyst@your-domain.com --role ANALYST
python3 scripts/production.py admin reset-password --username analyst@your-domain.com
```

Password input is prompted; do not pass passwords through command arguments, shell history or tracked files. Reset-password revokes all account sessions. Login attempts are limited persistently to 10 per normalized username and 200 per direct remote address per 15-minute window. The API does not trust client-supplied forwarded IPs. Put stronger volumetric/DDoS protection at your infrastructure edge if needed.

## Add another customer

```bash
python3 scripts/production.py admin create-tenant \
  --tenant bravo --name 'Bravo' --username owner@bravo-domain.com \
  --agent-hosts bravo-agent.your-domain.com \
  --worker-token-file /bootstrap/bravo-worker-token
python3 scripts/production.py start-worker --tenant bravo --token-file bravo-worker-token
```

Both global and tenant host approvals are required. Before using a new hostname, add it to `VIGILAI_ALLOWED_AGENT_HOSTS` in `.production/.env` **and** as an exact line in `.production/allowed-agents.txt`. Keep both lists consistent and restart the affected services:

```bash
python3 scripts/production.py stop
# Edit the two global lists, then update the tenant list:
python3 scripts/production.py migrate
python3 scripts/production.py admin set-agent-hosts \
  --tenant bravo --agent-hosts bravo-agent.your-domain.com
python3 scripts/production.py up
python3 scripts/production.py start-worker --tenant bravo --token-file bravo-worker-token
```

The additional hostname must already be globally approved when onboarding or submitting an endpoint. Stop/start additional tenant workers after changes; the production stop command stops all workers in its project, including extra one-off workers. Additional workers do not resume automatically through `up`; restart each with its recorded command.

There is one tenant-scoped queue consumer per worker credential. A queued lease includes a random fencing token so stale workers cannot complete a newer lease. Long runs must finish within the configured lease (30 minutes by default); adjust `VIGILAI_PENTEST_LEASE_TIMEOUT_SECONDS` and per-episode timeout together after load testing. Failed evidence does not become a pass.

## Rotate worker credentials

```bash
python3 scripts/production.py admin worker-key --tenant acme \
  --token-file /bootstrap/acme-next-worker-token
# Record the credential ID printed by that command.
# For the primary worker, set VIGILAI_WORKER_TOKEN_FILE in .production/.env
# to the absolute path of .production/acme-next-worker-token.
python3 scripts/production.py up
# Verify new worker polling, then revoke the previous credential ID:
python3 scripts/production.py admin revoke-key --id PREVIOUS_CREDENTIAL_ID
```

For an additional tenant worker, stop/remove only its named container before starting its replacement:

```bash
docker stop vigilai-production-worker-bravo
docker rm vigilai-production-worker-bravo
python3 scripts/production.py start-worker --tenant bravo --token-file bravo-next-worker-token
```

Never remove database volumes while rotating a key. Browser-created keys can be revoked through Access & API keys. Tenant administrators can read the latest 200 audit events through authenticated `GET /api/control/auth/audit`; export events to your organization's log retention system when required.

## Backups, restore and recovery

```bash
python3 scripts/production.py backup
python3 scripts/production.py list-backups
```

Backups are consistent PostgreSQL custom-format dumps under `.production/backups`, mode 0600. A local dump alone is not disaster recovery. Copy backups and production configuration/secrets to encrypted off-host storage, with separate access controls and a documented retention policy. Keep the reviewed application release with each backup. Configure a scheduler, for example a protected crontab on this host:

```cron
0 2 * * * cd /srv/VigilAI && /usr/bin/python3 scripts/production.py backup >> .production/backup.log 2>&1
```

Use your actual checkout path. Monitor the command's exit status, backup age, destination upload and free disk space; configure an alert with your monitoring service. Perform a restore rehearsal on another server before launch and regularly afterward.

To deliberately restore production, first take a fresh backup, announce downtime and ensure all tenant workers are stopped. The command below stops the app/worker services, replaces database contents transactionally, and leaves the app stopped:

```bash
python3 scripts/production.py backup
python3 scripts/production.py restore /absolute/path/to/reviewed.dump --confirm-restore
python3 scripts/production.py migrate
python3 scripts/production.py check
python3 scripts/production.py up
python3 scripts/production.py smoke --username owner@your-domain.com
# Restart each additional tenant worker and verify its polling.
```

Use the application release compatible with that backup. No destructive database downgrade is automated. Restoring also restores credential revocation state from the backup; rotate affected credentials and review audit history before reopening access. Host failure recovery additionally needs the saved secret files; database dumps do not contain the database role passwords or Caddy private keys.

## Updates, status and shutdown

```bash
python3 scripts/production.py status
python3 scripts/production.py logs

# Reviewed maintenance window:
python3 scripts/production.py backup
python3 scripts/production.py stop
git fetch origin
git checkout YOUR_NEXT_REVIEWED_COMMIT
# Set VIGILAI_RELEASE in .production/.env to that reviewed release.
python3 scripts/production.py build
python3 scripts/production.py migrate
python3 scripts/production.py check
python3 scripts/production.py up
python3 scripts/production.py smoke --username owner@your-domain.com
# Restart additional tenant workers.

# Stop production while retaining data and certificates:
python3 scripts/production.py stop
```

Record built image IDs/digests and retain the previous images. Python image builds use committed dependency constraints; Next.js uses `npm ci`. Base image tags still receive updates, so record exact images for rollback and review security updates deliberately. Review dependency advisories and scan release images in your delivery system. Do not assume a successful unit test establishes that a dependency or host is secure.

Monitor `/ready` from inside the service network for database readiness, container restarts, worker authentication/lease failures, queue latency, backup freshness, certificate expiry and host resource pressure. Structured request logs include request IDs and timing; mutation audits are stored in the same transaction as application writes. Logging output is bounded by Docker rotation. This repository does not provision an external alerting service.

After exporting required audit history and choosing your retention policy, an operator can prune audit events and expired credentials older than that policy and login counters older than a day:

```bash
python3 scripts/production.py admin prune --days 90
```

This removes old records across tenants; review retention obligations before scheduling it. Workload evidence is retained until the workload is explicitly deleted. Do not use real customer secrets or sensitive records in assessment fixtures.

## Release verification

From a workstation outside the production network, run the public gateway check against your staging domain. It verifies normal TLS trust, the HTTP-to-HTTPS redirect, security headers, and anonymous access to the console and its API. It runs on Windows or Linux and needs only Python.

```bash
python scripts/production.py public-check --origin https://staging.your-domain.com
```

Run `python3 scripts/production.py smoke --username YOUR_STAGING_OWNER` on the staging host to check database readiness, egress restrictions, authenticated access, secure session cookies and logout. Capture the date, deployed commit and check outcomes in your release notes. Keep the test password private.

The November 30 verification passed 56 Python tests, the source scan, PostgreSQL isolation, egress denial, backup restoration, HTTPS gateway checks with the test CA, and browser checks for sign-in and access controls. The last hosted run also passed the console build and type checks. Repeat the target-host checks before launch.

```bash
# Python/application/production command tests (install test dependencies per README first):
python3 -m pytest

cd packages/vigilai-console
npm ci
npm run typecheck
node --test tests/*.test.cjs
npm run build
cd ../..

# Isolated production PostgreSQL/RLS, network and backup/restore rehearsal:
python3 tests/production-containers.py
node tests/browser-production.cjs

# Stop only that test stack afterward; its test database is retained:
docker compose -p vigilai-production-verification \
  --env-file .verification-production-containers/.env \
  -f deploy/production/compose.yml \
  -f .verification-production-containers/override.yml stop
```

The isolated browser test uses known test accounts and a private local CA at `https://localhost:3443`; it disables certificate checks only inside that test browser. **Never expose the verification stack or reuse its test credentials for customers.** It does not validate public ACME issuance. Set `VIGILAI_CHROME_PATH` when Chrome is installed elsewhere.

Before opening production, verify the real domain/TLS, per-role and two-tenant behavior, egress denial, approved agent compatibility, backup/upload/restore, monitoring alerts, load, and rollback on the target infrastructure. Supported source/model checks remain bounded heuristic analysis; GGUF inspection, answer-quality evaluation, independent agent telemetry, provider webhooks/OAuth and signed AIBOM exports are not implemented. Do not advertise those as included security coverage.

Password work factors follow [OWASP password-storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). See [Docker's Compose secret documentation](https://docs.docker.com/compose/how-tos/use-secrets/) for the local secret-mount model.
