# VigilAI repository review

Updated: 2026-11-30. This records implementation, verification evidence and the remaining public-launch gates.

## Operating modes

- **Local evaluation:** existing Windows launch/stop commands, root .env, shared operator login, SQLite, model-free fixtures and optional Ollama examples.
- **Linux production:** separate Compose project, settings, secrets and PostgreSQL volumes. See [PRODUCTION.md](PRODUCTION.md) for all operating commands.

## Implemented controls

| Area | Implementation |
| --- | --- |
| Identity | Individual tenant accounts; PBKDF2-HMAC-SHA256 password hashes with 600,000 iterations; host bootstrap and administrator account creation; password change/reset. |
| Sessions and service keys | Opaque random credentials stored as digests; expiry, account disablement and revocation; separate WORKER, ANALYST and VIEWER service keys. Production rejects the evaluation shared login/token. |
| Tenant isolation | Request-scoped ORM filtering/write checks plus forced PostgreSQL row policies and transaction-local tenant context. A separate non-superuser runtime role has no RLS bypass or schema privileges. Tenant foreign-resource links are checked. |
| Permissions | VIEWER, ANALYST, MAINTAINER, ADMIN and OWNER account checks; restricted worker credentials. Team membership metadata remains descriptive. |
| Authentication abuse | Persistent atomic login counters for normalized account and direct remote address; no reliance on untrusted forwarded client IPs. |
| Network egress | Production public HTTPS/443 targets only, global and tenant hostname approvals, private-address DNS rejection, internal Docker networks and a dedicated filtering egress proxy. Local evaluation retains its local-agent workflow. |
| Jobs | Tenant-scoped leases, random fencing tokens, stale lease recovery, bounded episode execution, bounded trace responses and explicit incomplete/failed evidence. |
| Deployment | Separate Linux Compose services; HTTPS gateway; unpublished API/database/proxy ports; resource limits, read-only application filesystems and unprivileged application containers. |
| Data and operations | Explicit migration/revision check, distinct migration/runtime DB credentials, backup/restore commands, readiness, request IDs/timing, transactional mutation audits, bounded Docker logs and key rotation commands. |
| Console | Production login, credential forwarding, bounded requests, access/key management and password change. Shared local evaluation remains available. |
| Scanner | Consistent pruned traversal excludes environments, production secrets and verification artifacts. Pickle archive metadata has an aggregate inspection bound. |
| Dependencies and CI | Committed Linux server/worker dependency constraints, npm ci, unit and contract suites, and isolated production container and browser checks. Python CI now includes the checkout on the import path and only uploads SARIF when a report exists. |
| Product explanation | Responsive landing page, features, use cases, guide and realistic coverage disclosures. Generated CI uses supported commands; webhook payloads are explicitly illustrative. |

## Verification and deployment acceptance

Application tests, production-mode API tests, isolated PostgreSQL row policies, direct/proxy egress denial, HTTPS browser accounts/roles, secure cookies and custom-format backup restoration have been exercised locally. See PROGRESS.md for final counts and retained verification state.

The isolated test uses test-only credentials, its own Compose project and an internal test certificate authority. Public DNS/ACME issuance, a remote Linux host, off-host backup delivery, alert delivery, load targets and recovery/rollback on that actual host have **not** been verified here. The target-host smoke and release procedures in PRODUCTION.md remain required.

### Public-launch gates

| Gate | Evidence or remaining work |
| --- | --- |
| Hosted CI | [Run for `03eaa99`](https://github.com/subhakar1999/VigilAI/actions/runs/46296746525) passed the console, launcher, Terraform and isolated production jobs. Python test collection failed before the scan, and SARIF upload then failed because the report was absent. A new hosted run must pass on the release commit. |
| Staging and TLS | Run `production.py public-check --origin https://staging.your-domain.com` from outside the host and run `smoke` on the host. Record real certificate validation, redirects, security headers and sign-in. |
| Realistic access controls | Recheck two tenants and the least-privileged roles on staging using synthetic records. Verify session and key revocation, denied cross-tenant access and expected egress restrictions. |
| Operational recovery | Demonstrate monitored HTTPS and queue health, working alert delivery, encrypted off-host backups, restore on a clean host and a rollback rehearsal. Record owners and results. |
| Delivery | GitHub Actions validates the repository and an isolated stack. Staging and production promotion currently use the operator commands in `PRODUCTION.md`. Verify the chosen delivery process on staging before public release. |

The initial release scope is an operator-provisioned workspace. Decide whether public signup, automated recovery, MFA/SSO or high availability are requirements for your audience before treating them as launch features. Supported product limits below should be reflected in the public documentation.

## Product limits and optional integrations

- This is a single-host deployment; high availability, cross-region failover and managed external monitoring are not provisioned.
- Public signup, billing, email invitation/reset delivery, MFA and SSO/OIDC are not implemented. Account provisioning and recovery use the dashboard/host commands.
- Provider webhooks, repository OAuth/import, signed AIBOM export and dynamic CI orchestration remain unavailable. No demonstration control pretends to deliver them.
- Model analysis covers supported pickle-related formats, not Ollama GGUF weights; source analysis is heuristic and bounded.
- Dynamic assertions use reported tool/network traces. They do not independently observe every agent action, assess answer quality or establish comprehensive resistance to prompt injection.
- Authenticated target adapters are not provided. Production targets cannot carry credentials in URLs. Private/local agents stay in evaluation unless a separately reviewed private-agent architecture is implemented.
- Existing evaluation records are not automatically reassigned to a production tenant.
- Host owners must protect secrets, encrypt storage/backups, monitor alerts/capacity, review dependencies and rehearse restore/rollback before launch.
