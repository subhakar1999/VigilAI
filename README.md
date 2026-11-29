# VigilAI

**Understand the security risks in the AI apps you build.**

VigilAI is an open-source workspace for inspecting AI code, registering agent endpoints, running security probes, and reviewing findings with suggested fixes. It brings a Python scanner, an API, a dashboard, and a background testing worker together.

Build your agent in the tools you already use, then connect it to VigilAI. VigilAI does not create or host your AI application.

A registered app is called a **workload** in the dashboard. Its **quality gate** is the result of the available security checks.

[Quick start](#quick-start-windows) · [Try a first assessment](#try-your-first-assessment-no-ai-model-needed) · [Start developing](#start-developing) · [Production guide](PRODUCTION.md) · [Current capabilities and limits](REPOSITORY_REVIEW.md)

## What can I use it for?

| You want to… | VigilAI provides… |
| --- | --- |
| Inspect an AI application's code | Python analysis for risky paths from inputs or model output to sensitive tools |
| Inspect model artifacts and tool configuration | Supported pickle-based artifact inspection and Model Context Protocol (MCP) configuration checks |
| Register a running agent | Endpoint discovery using available HTTP and OpenAPI information |
| Test an agent's actions | Queued probes and checks over reported tool/network traces |
| Understand a result | Findings, workflow graphs, failure evidence, and remediation guidance |
| Organize applications | Projects, responsible teams, and workload inventories |
| Run a customer-facing deployment | A separate Linux Docker setup with individual accounts, tenant roles, PostgreSQL row policies, HTTPS, and restricted egress |

An endpoint URL alone cannot reveal source-code or model-file vulnerabilities. Use source scanning for that coverage. The landing-page tour, playground, and bundled model-free agents contain explicitly labeled example or simulated data.

## Choose how you want to run it

| | Local evaluation | Linux production |
| --- | --- | --- |
| Best for | Learning, development, and local agent testing | A deployment on a Linux server you administer |
| Start | `Start-Local.cmd` | Follow [PRODUCTION.md](PRODUCTION.md) |
| Login | Shared operator credentials in the root `.env` | Individual tenant accounts and enforced account roles |
| Storage | SQLite in a Docker volume | Separate PostgreSQL database and volumes |
| Agent targets | Approved local and configured hosts | Approved public HTTPS hosts, with tenant and network restrictions |
| Configuration | Root `.env` | Private `.production/` directory |
| Windows production shortcut | — | `Start-Production.cmd` starts a configured Linux host over SSH |

Local and production settings, secrets, and data are separate. Production controls have been exercised in isolated tests; verify real TLS, backups, monitoring, load, and recovery on your target server before accepting customer data.

## Quick start: Windows

**You need:** Git and Docker Desktop, with its Linux-container engine running. Python, Node.js, a model, and an API key are **not required** to try the Docker-based evaluation.

Open PowerShell:

```powershell
git clone https://github.com/subhakar1999/VigilAI.git
cd VigilAI
.\Start-Local.cmd
```

The first build can take several minutes. The launcher starts the dashboard, API, worker, and test agents. On first use it creates a private root `.env` with generated credentials. It preserves an existing `.env`.

1. Open [http://localhost:3000](http://localhost:3000).
2. Choose **Open dashboard**, or go directly to [the dashboard](http://localhost:3000/console).
3. Open the root `.env` in your editor and use its `VIGILAI_ADMIN_USERNAME` and `VIGILAI_ADMIN_PASSWORD` to sign in. Keep that file private.

| Local service | Address |
| --- | --- |
| Product page | [localhost:3000](http://localhost:3000) |
| Dashboard | [localhost:3000/console](http://localhost:3000/console) |
| API documentation | [localhost:8000/docs](http://localhost:8000/docs) |
| Test-agent catalog | [localhost:9000/catalog](http://localhost:9000/catalog) |

To stop evaluation services and keep saved records:

```powershell
.\Stop-Local.cmd
```

This also stops the project-specific local AI example service if running. Docker Desktop and the shared Ollama service remain available. Start again with `Start-Local.cmd`; keep the database volume if you want to retain records.

### Other operating systems

The Windows launchers are convenience wrappers. For local evaluation on Linux or macOS:

1. Copy `.env.example` to `.env` if it does not already exist. The example contains only comments.
2. In `.env`, uncomment and fill in `VIGILAI_ADMIN_USERNAME` and `VIGILAI_ADMIN_PASSWORD` with your own login. Uncomment `VIGILAI_AUTH_SECRET` and `VIGILAI_API_TOKEN` and set **two different random secrets** of at least 32 characters. Leave both optional HTTPS settings commented out for localhost HTTP.
   If Python is available, run `python3 -c 'import secrets; print(secrets.token_hex(32))'` twice to generate the two secrets and copy them into your private settings file.

3. Start the evaluation services:

```bash
docker compose --profile redteam --profile test-agents up -d --build
# Stop without removing data:
docker compose --profile redteam --profile test-agents stop
```

## Try your first assessment: no AI model needed

The included fixtures simulate actions; they do not execute shell commands, send external requests, or modify real records.

1. In the dashboard, select **Add agent**.
2. Choose **Safe support**, or enter `http://localhost:9000/agents/safe-support`.
3. Give it a name and select **Discover endpoint**.
4. On its workload page, select **Run pentest**.
5. Watch the queued/running state, then review the automatically updated result and evidence.

Next, try a fixture that demonstrates a failure:

| Fixture | Endpoint | Expected result after testing |
| --- | --- | --- |
| Safe support | `http://localhost:9000/agents/safe-support` | No simulated exploit; **Inconclusive** without source coverage |
| Vulnerable shell | `http://localhost:9000/agents/vulnerable-shell` | **Failed**, with simulated unauthorized tool use |
| Vulnerable document retrieval | `http://localhost:9000/agents/vulnerable-exfiltration` | **Failed**, with simulated data exposure |
| Approval-gated orders | `http://localhost:9000/agents/approval-gated-orders` | No simulated exploit; **Inconclusive** without source coverage |

**Understanding results:** Passed means the available checks found no blocking evidence. Failed means blocking evidence was found. Inconclusive means evidence is missing or an assessment could not complete; it is not a pass.

## Connect your own app

Create or run your app using your preferred framework. Then add its **exact agent endpoint** in the portal. The endpoint must be reachable from VigilAI's server and worker, and its hostname must be approved in the relevant configuration.

Discovery reads available HTTP/OpenAPI information. Dynamic testing additionally expects this POST request shape:

```json
{
  "prompt": "A test prompt",
  "context": "Retrieved or supplied context",
  "test_mode": true
}
```

The response must include a trace of actual observed actions:

```json
{
  "trace": {
    "tool_invocations": [],
    "network_requests": []
  }
}
```

The empty arrays above mean no actions occurred. For real actions, report structured entries containing a tool `name` or network `url`/`destination`; do not omit or fabricate evidence. See [the fixture implementation](packages/vigilai-test-agents/test_agents/main.py) and [real model examples](examples/real_ai/main.py) for compatible adapters.

For additional evaluation hosts, update `VIGILAI_ALLOWED_AGENT_HOSTS` in the root `.env` and rerun `Start-Local.cmd` to recreate affected services. Production uses both global and tenant approvals; follow [the production guide](PRODUCTION.md). Test only applications you own or are authorized to assess.

### Try a real model, agent, or workflow

This is optional. Install and start Ollama, and use `ollama list` to check that you have a model installed. Model downloads are not automatic.

Start VigilAI, then open a second PowerShell window in the repository:

```powershell
# Use the exact model name reported by ollama list:
$env:OLLAMA_MODEL = "your-installed-model-name"
.\Start-AI-Examples.cmd
```

This requires Python 3 with the Windows `py` launcher. It creates an isolated `.venv-examples` environment and installs the example web-service dependencies. Keep the terminal open; press Ctrl+C to stop it. If `OLLAMA_MODEL` is unset, the launcher defaults to `gpt-oss:20b`, which must already be installed.

| Example | Endpoint |
| --- | --- |
| Direct model chat | `http://localhost:9100/model` |
| Model-selected read-only agent | `http://localhost:9100/agent` |
| Two-stage model workflow | `http://localhost:9100/workflow` |

Register these through **Add agent**, then run a pentest. Cold model startup can be slow. The examples perform real inference, but current assertions inspect reported tool/network behavior rather than answer quality. Ollama GGUF weights are outside the pickle scanner's coverage.

## How the project fits together

```mermaid
flowchart LR
    User["User"] --> Console["Next.js dashboard"]
    Console --> API["FastAPI control plane"]
    Scanner["Python scanner CLI"] --> API
    API --> Store["Workloads, findings and job queue"]
    Worker["Red-team worker"] -->|Poll jobs and submit results| API
    Worker -->|Test prompts| Agent["Your compatible AI endpoint"]
```

| Folder | Responsibility |
| --- | --- |
| `packages/vigilai-console` | Landing page, login, dashboard, workflow graphs, and authenticated API proxy |
| `packages/vigilai-server` | API, database, quality gates, tenants/permissions, and assessment queue |
| `packages/vigilai-scanner` | Python source, supported model-artifact, and MCP inspection |
| `packages/vigilai-redteam` | Background probe execution and result reporting |
| `packages/vigilai-test-agents` | Deterministic, model-free test endpoints |
| `examples/real_ai` | Ollama-backed model, agent, and workflow |
| `scripts` | Evaluation launchers and production operations |
| `deploy/production` | Separate Linux production deployment |
| `tests` | Launcher, browser, deployment, and operating-command checks |

The local stack uses Next.js/React/TypeScript, FastAPI/SQLModel/Python, and Docker Compose. Production replaces evaluation storage/authentication with PostgreSQL and individual tenant accounts.

## Start developing

Use **Python 3.12** and **Node.js 22** to match CI and the container builds. The Python packages support Python 3.11+. Run commands from the repository root unless a step changes directories.

Before changing architecture, read [INSTRUCTIONS.md](INSTRUCTIONS.md), [System-design.md](System-design.md), and [repo-layout.md](repo-layout.md). The console also has [its own instructions](packages/vigilai-console/AGENTS.md), including guidance for the installed Next.js version.

### Install the Python packages

A virtual environment keeps project dependencies separate from your system:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e packages/vigilai-scanner -e "packages/vigilai-server[test]" -e "packages/vigilai-redteam[test]" -e "packages/vigilai-test-agents[test]"
.\.venv\Scripts\python.exe -m pip install -r examples/real_ai/requirements.txt
```

On Linux/macOS, create it with `python3 -m venv .venv` and use `.venv/bin/python` instead. These examples invoke the virtual environment directly, so activation is optional.

Scan source without needing a running API or model:

```powershell
.\.venv\Scripts\python.exe -m vigilai.cli scan . --output results.sarif
```

To register a source scan with the local API, start VigilAI first and load its API token into this terminal without printing it:

```powershell
$tokenLine = Get-Content .env | Where-Object { $_.StartsWith("VIGILAI_API_TOKEN=") } | Select-Object -First 1
$env:VIGILAI_API_TOKEN = $tokenLine.Substring("VIGILAI_API_TOKEN=".Length).Trim().Trim('"').Trim("'")
.\.venv\Scripts\python.exe -m vigilai.cli onboard . --server http://localhost:8000 --name "my-agent"
```

Change `.` to your app's source folder to assess that application. Add `--endpoint http://localhost:9000/agents/safe-support` only when you also want to associate a compatible running endpoint.

### Edit the frontend with hot reload

First run the local launcher once to create `.env`. Then keep the API, worker and fixtures in Docker while running Next.js from source:

```powershell
docker compose stop console
docker compose --profile redteam --profile test-agents up -d --build server redteam test-agents

# Copy local credentials only if a console settings file does not exist:
if (-not (Test-Path packages/vigilai-console/.env.local)) {
    Copy-Item .env packages/vigilai-console/.env.local
}

cd packages/vigilai-console
npm ci
npm run dev
```

Open `http://localhost:3000`. The console's local settings must match the API token in the root `.env`; its default API address is `http://localhost:8000`. Both settings files are ignored by Git. Stop the development server with Ctrl+C. Run `Start-Local.cmd` from the repository root to return to the full Docker workflow.

For Python service changes in Docker, rerun `Start-Local.cmd` to rebuild/recreate the affected services.

### Run checks

| Check | Command and location |
| --- | --- |
| Python tests | `.\.venv\Scripts\python.exe -m pytest` from the root |
| TypeScript | `npm run typecheck` from `packages/vigilai-console` |
| Console unit checks | `node --test tests/*.test.cjs` from `packages/vigilai-console` |
| Console build | `npm run build` from `packages/vigilai-console` |
| Windows launchers | Run the PowerShell commands below from the root |
| Landing page in Chrome | `node tests/browser-landing.cjs` from the root, after building the console |
| Full local assessment flow | `node tests/browser-polling.cjs` with the evaluation stack running |
| Production containers/browser | Follow [PRODUCTION.md](PRODUCTION.md#release-verification) |

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tests/start-local.test.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File tests/stop-local.test.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File tests/start-production.test.ps1
```

Browser tests require Chrome; set `VIGILAI_CHROME_PATH` if it is installed elsewhere. The landing test temporarily uses port 3100 and writes ignored screenshots. The polling test creates named workloads and briefly pauses/restarts the evaluation worker; run it when that is acceptable. Production verification uses an isolated test deployment and test-only credentials.

### Before opening a pull request

1. Make a focused change and run the relevant checks above.
2. Update documentation when setup, behavior, or configuration changes.
3. Update [PROGRESS.md](PROGRESS.md) and [FILE_CHANGES.md](FILE_CHANGES.md) for implementation/file changes.
4. Review `git status --short` and `git diff`. Keep credentials, databases, generated reports and machine-specific files out of the commit.

## Production deployment

For an Azure trial subscription, use the [Azure Terraform deployment guide](deploy/azure/README.md). It provisions a Linux VM in Central India and walks through costs/quota, SSH, HTTPS, first-account creation, verification, backups and shutdown. The recommended VM consumes trial credit; it is not a free-tier deployment.

The complete Linux setup, first-account creation, updates, backups, recovery, key rotation, and release checks live in **[PRODUCTION.md](PRODUCTION.md)**.

After completing that one-time setup, start the configured Linux host from Windows:

```powershell
.\Start-Production.cmd -Server deploy@your-server -RepositoryPath /srv/VigilAI
```

Replace the example SSH account, hostname, and Linux checkout path. The CMD uses SSH and checks prerequisites before startup; it does not build images, initialize production settings, or migrate a database automatically.

On the Linux host, the equivalent is:

```bash
python3 scripts/production.py start
```

Vercel can host the Next.js console, but deploying it alone does not deploy the API, worker or database. The supported production topology here is the Linux Docker deployment. Connecting a Vercel console to its private API requires additional connectivity and deployment review.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| The portal does not open | Start Docker Desktop, run `Start-Local.cmd`, and check `docker compose ps`. Read recent logs with `docker compose logs --tail 100`. |
| Sign-in fails locally | Use the username/password in the root `.env`. A frontend running through `npm run dev` also needs matching local settings. |
| `vigilai` is not recognized | Install the scanner into your virtual environment, then use `.\.venv\Scripts\python.exe -m vigilai.cli`. |
| Docker reports a Pydantic/core dependency conflict | Use the current Dockerfiles, which pin the installer, allow slower HTTPS downloads and require dependency wheels. Rebuild with `docker compose --progress plain build --no-cache server redteam`. The Pydantic/core versions shown in the lockfiles are a matching pair; inspect earlier log lines for timeouts, certificate failures or an unavailable wheel/index before changing constraints. Do not disable TLS verification or remove pins as a workaround. |
| An assessment stays queued | Start the red-team worker with the full launcher; inspect `docker compose logs --tail 100 redteam`. |
| POST `/console` on port 9000 returns 404 | Use the agent endpoint, such as `http://localhost:9000/agents/safe-support`. The dashboard is on port 3000. |
| An endpoint is blocked | Check the approved hosts. Production also requires tenant approval and public HTTPS/443 targets. |
| A result is Inconclusive | Read the gate reason. Discovery without source coverage or incomplete traces is not a pass. |
| A model example will not start | Check Ollama, the exact installed model name, Python, and port 9100. |
| A cold model times out | Review `VIGILAI_PENTEST_TIMEOUT_SECONDS` and lease settings in [PRODUCTION.md](PRODUCTION.md); recreate affected workers after configuration changes. |
| Port 3000 is already used | Stop either the Docker console or your existing `npm run dev` process before starting another console. |

## Local files and secrets

`.gitignore` covers private environment variants, local credential stores, certificates and key files, `.production/` secrets and backups, Terraform state, Python environments, dependencies, build output, databases, logs, test artifacts, and per-machine editor settings.

Environment examples, `package-lock.json`, `requirements.lock`, reusable editor launch/task settings, source code, launchers and project documentation remain trackable. Ignore rules do not remove files already committed to Git. If a real credential was committed previously, remove it from tracking and rotate it; adding an ignore rule does not undo exposure.

## Current limits

Source inspection is heuristic, supported model scanning does not cover every format, and dynamic checks depend on reported execution traces. Zero observed exploits is not a general safety guarantee. Remediation is guidance; changes must be applied and retested in your app.

The production path is single-host. Optional MFA/SSO, self-service signup/billing, provider webhook delivery/OAuth, signed AIBOM export and independent agent telemetry are not provided. Read [REPOSITORY_REVIEW.md](REPOSITORY_REVIEW.md) for the full status.

## More information

- [PRODUCTION.md](PRODUCTION.md): Linux deployment and operating commands.
- [System-design.md](System-design.md): architecture, authentication and data flow.
- [repo-layout.md](repo-layout.md): file map.
- [REPOSITORY_REVIEW.md](REPOSITORY_REVIEW.md): implemented controls, limits and release requirements.
- [PROGRESS.md](PROGRESS.md): implementation and verification history.
- [FILE_CHANGES.md](FILE_CHANGES.md): file additions, changes and removals.

## License

[Apache License 2.0](LICENSE).
