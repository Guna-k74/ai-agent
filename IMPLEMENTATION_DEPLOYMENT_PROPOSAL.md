# ITACHI JARVIS: Implementation and Deployment Proposal

Status: evidence-based proposal for the current repository

## 1. Executive summary

The repository contains a small Python/FastAPI personal AI assistant backend.
It currently provides:

- A public health endpoint.
- A bearer-authenticated chat endpoint backed by an OpenAI-compatible
  `chat/completions` HTTP API.
- SQLite conversation history with the latest 20 messages sent to the model.
- A persistent task queue with priorities, dependencies, schedules, retries,
  pause/resume/cancel controls, and execution events.
- A background task worker running inside the API process.
- A model-generated task planner that validates generated steps before use.

The current application is suitable for a single-user or small-team,
single-instance deployment. It is not yet suitable for horizontally scaled
production because its task worker is in-process and the repository contains
no migration system, deployment automation, observability, or frontend.

This proposal does not change application source code. The repository and
request make the proposal document itself clear, but they do not establish an
approved source-code implementation or production deployment. Source changes
and production deployment therefore remain separate approvals.

## 2. Evidence inspected

The following project data was inspected:

- Repository structure and Git state.
- [`README.md`](README.md).
- [`requirements.txt`](requirements.txt).
- [`.env.example`](.env.example).
- [`.gitignore`](.gitignore).
- [`backend/main.py`](backend/main.py).
- [`backend/core/config.py`](backend/core/config.py).
- [`backend/core/model_manager.py`](backend/core/model_manager.py).
- [`backend/api/auth.py`](backend/api/auth.py).
- [`backend/api/chat.py`](backend/api/chat.py).
- [`backend/api/tasks.py`](backend/api/tasks.py).
- [`backend/memory/conversation_store.py`](backend/memory/conversation_store.py).
- [`backend/tasks/models.py`](backend/tasks/models.py).
- [`backend/tasks/planner.py`](backend/tasks/planner.py).
- [`backend/tasks/task_engine.py`](backend/tasks/task_engine.py).
- [`backend/tasks/task_store.py`](backend/tasks/task_store.py).
- All tests under [`backend/tests/`](backend/tests/).

Current Git evidence:

- Branch: `master`.
- Git history: no commits; `master` is an unborn branch.
- Tracked files: none.
- Working tree: `.env.example`, `.gitignore`, `README.md`, `backend/`,
  `requirements.txt`, and the database directory are untracked.
- Remotes: none at inspection time.
- A remote URL was subsequently supplied by the repository owner:
  `https://github.com/Guna-k74/ai-agent.git`.

The repository owner explicitly requested pushing the work to that remote.
This proposal creates a focused branch and commits only this proposal file.
Existing untracked project files remain untouched and are not added to this
proposal commit.

## 3. Existing application behavior

### 3.1 Application lifecycle

[`backend/main.py`](backend/main.py) creates a FastAPI application and:

1. Creates and initializes `ConversationStore`.
2. Creates and initializes `TaskStore`.
3. Creates `TaskEngine`.
4. Starts the in-process task worker.
5. Closes the worker and stores when the application shuts down.

The health endpoint is `GET /health` and returns:

```json
{
  "status": "ok",
  "service": "itachi-jarvis",
  "phase": 2
}
```

### 3.2 Chat

`POST /api/chat` requires `Authorization: Bearer <ITACHI_API_KEY>`.

Request:

```json
{
  "message": "Hello",
  "conversation_id": "optional-conversation-id"
}
```

Behavior:

1. A conversation is created or reused.
2. The latest 20 stored messages are loaded.
3. A system prompt, history, and the new user message are sent to the configured
   OpenAI-compatible model endpoint.
4. The user and assistant messages are persisted.
5. The response contains `conversation_id`, `response`, and `model`.

The model request is an HTTP POST to
`<AI_API_BASE>/chat/completions` with a bearer token and JSON payload.

### 3.3 Task queue

The task API is under `/api/tasks` and requires the same static bearer key.

Supported operations:

- `POST /api/tasks`: create a task.
- `GET /api/tasks`: list tasks, optionally filtered by status.
- `GET /api/tasks/{id}`: retrieve a task.
- `GET /api/tasks/{id}/events`: retrieve execution events.
- `POST /api/tasks/{id}/run`: run a queued task immediately.
- `POST /api/tasks/{id}/pause`: pause a queued/running task.
- `POST /api/tasks/{id}/resume`: resume a paused task.
- `POST /api/tasks/{id}/cancel`: cancel a task.
- `POST /api/tasks/plan`: ask the configured model to produce a task plan.

Tasks support:

- One to 50 ordered steps.
- `echo` and `delay` handlers only.
- Priority from -10 through 10.
- Up to 50 dependencies.
- Optional schedule.
- One through five attempts.
- `equals` or `contains` verification.

The task worker claims due queued tasks, checks dependencies, increments the
attempt count, executes steps, and records status/results/events in SQLite.

### 3.4 Data storage

The application uses one SQLite database path for both conversation and task
data. The default is `database/itachi.db`. Each store opens a separate
connection, enables foreign keys and WAL mode, and uses a thread lock.

The database is ignored by Git. The repository does contain an untracked
`database/itachi.db`, but this proposal does not inspect or publish its
contents.

## 4. Frameworks, libraries, services, and models

### 4.1 Direct dependencies

The exact dependency constraints in [`requirements.txt`](requirements.txt) are:

| Technology | Constraint | Evidence / use |
|---|---:|---|
| FastAPI | `>=0.115,<1` | API routes, request validation, lifespan, auth dependencies |
| Uvicorn | `>=0.34,<1` with standard extras | ASGI server and local start command |
| HTTPX | `>=0.28,<1` | Async outbound model requests |
| Pydantic Settings | `>=2.7,<3` | Environment loading and typed settings |
| pytest | `>=8.3,<10` | Test runner |
| pytest-asyncio | `>=0.25,<1` | Async test support |

Pydantic itself is a transitive dependency of FastAPI. The repository does
not declare a direct Pydantic version.

The validated environment currently contains:

- Python 3.15.1.
- FastAPI 0.168.0.
- Starlette 1.10.0.
- HTTPX 0.29.0.
- pytest 8.4.2.
- pytest-asyncio 0.26.0.

The repository does not declare a supported Python version or a
`requires-python` setting. Python 3.15.1 is the current validation environment,
not a project-wide compatibility promise.

### 4.2 Model and service configuration

The model is configured in [`backend/core/config.py`](backend/core/config.py)
and [`.env.example`](.env.example):

- `AI_API_BASE=https://api.openai.com/v1`
- `AI_API_KEY=<unset>`
- `AI_MODEL=gpt-4o-mini`
- `AI_EXTERNAL_DATA_CONSENT=false`
- `AI_TIMEOUT_SECONDS=60`

The application uses `gpt-4o-mini` as the configured model name and sends
OpenAI-compatible requests to `https://api.openai.com/v1/chat/completions`.
The repository does not contain an API key or a provider account.

The model is not a local model. The default provider is external. The code
blocks external use unless `AI_EXTERNAL_DATA_CONSENT=true`. The consent gate
is based on hostname: localhost and loopback addresses are treated as local;
all other hosts are external.

No model is configured if `AI_API_KEY` is absent. In that case chat and task
planning return configuration errors.

### 4.3 Recommended model options

The existing `gpt-4o-mini` setting is appropriate for low-cost general chat and
structured task planning. Its exact price, availability, context limit, and
rate limits are provider-controlled and not present in this repository, so
they must be verified before deployment.

Alternative options:

- **OpenAI-compatible hosted model:** Keep `gpt-4o-mini` or select another
  provider model if it supports JSON-oriented chat completions. This is the
  lowest-change option.
- **Local Ollama-compatible endpoint:** Use a local endpoint such as
  `http://127.0.0.1:11434/v1` and a local model. This avoids external data
  transfer but requires model storage and host RAM/GPU. The code only supports
  an OpenAI-compatible `chat/completions` endpoint.
- **Other hosted OpenAI-compatible provider:** Configure `AI_API_BASE`,
  `AI_API_KEY`, and `AI_MODEL`. Verify model naming and API compatibility.

The repository should not select a model automatically. The operator must
choose and verify the provider, model, cost, data policy, and consent.

## 5. Functional specification

### 5.1 Required behavior

- `/health` remains public and reports application availability.
- `/api/*` endpoints require a valid static bearer key.
- Chat requests accept 1-10,000 characters.
- Chat supports an optional conversation ID up to 128 characters.
- Conversation history is persisted and capped at 20 messages for model input.
- Model errors are surfaced as 502 responses; missing model configuration is
  surfaced as 503.
- Task instructions accept 1-10,000 characters.
- Task steps are validated before persistence.
- Only `echo` and `delay` handlers are executable.
- Delay values must be finite, non-negative, and no greater than 60 seconds.
- Task results and events are persisted.
- Scheduled tasks wait until due.
- Dependencies must succeed before a task is claimed.
- Task retries are capped by `max_attempts`.
- Paused tasks resume as queued tasks.
- Completed tasks cannot be cancelled.

### 5.2 Technical specification

- ASGI framework: FastAPI.
- Server: Uvicorn.
- API data models: Pydantic.
- Configuration: Pydantic Settings with `.env` loading.
- Outbound HTTP: HTTPX async client.
- Persistence: SQLite with WAL.
- Worker: one `asyncio` task inside the API process.
- Authentication: static bearer key, constant-time comparison.
- API prefix: `/api`.
- Default bind: `127.0.0.1:8000`.
- Default database: project-root `database/itachi.db`.
- Default model: `gpt-4o-mini`.

### 5.3 Prerequisites

- Python runtime. The exact supported version is not declared; current
  validation uses Python 3.15.1.
- `pip` and ability to create a virtual environment.
- A writable project/database directory.
- A valid model API key for chat/planning, unless a local compatible endpoint
  is used.
- A strong `ITACHI_API_KEY`.
- Network access to the configured model provider, if external.

### 5.4 Environment variables

| Variable | Current default/example | Required? | Purpose |
|---|---|---|---|
| `ITACHI_HOST` | `127.0.0.1` | No | Local server bind host |
| `ITACHI_PORT` | `8000` | No | Local server port |
| `ITACHI_API_KEY` | empty | Yes for `/api/*` | Static bearer API key |
| `DATABASE_PATH` | `database/itachi.db` | No | SQLite database path |
| `AI_API_BASE` | `https://api.openai.com/v1` | No | OpenAI-compatible API base |
| `AI_API_KEY` | empty | Yes for model use | Provider bearer key |
| `AI_EXTERNAL_DATA_CONSENT` | `false` | Yes for external providers | Explicit external-data consent |
| `AI_MODEL` | `gpt-4o-mini` | No | Model name sent to provider |
| `AI_TIMEOUT_SECONDS` | `60` | No | Outbound model timeout |

The code reads `.env` from the project root. Environment variables override
the `.env` file through Pydantic Settings.

### 5.5 API access

The API is local by default. All `/api` endpoints require:

```http
Authorization: Bearer <ITACHI_API_KEY>
```

`GET /health` remains public.

The API does not implement:

- User accounts or per-user authorization.
- OAuth or OIDC.
- API key rotation.
- Rate limits.
- CORS policy.
- Request ID or distributed tracing.
- A web frontend.

### 5.6 Hardware and operating system

Current repository evidence:

- Development validation occurred on Windows.
- The repository has no container, deployment manifest, or hardware spec.
- SQLite and one in-process worker are the only storage/compute components.

Estimated minimum for low-volume single-instance deployment:

- 1 vCPU.
- 1 GB RAM.
- 10 GB persistent storage, with growth monitored.
- Linux is recommended for deployment because it supports standard
  container/VM operations and least-privilege service management.

This is a recommendation, not a measured project requirement. A local model
would require substantially more RAM and potentially GPU storage/compute.

### 5.7 Cost estimates

Known costs:

- Application software: no paid software is declared.
- Hosting: unknown because no provider or region is selected.
- Model usage: unknown because provider account, model version, request volume,
  token volume, and rate plan are not specified.
- Domain/TLS: unknown because no domain or provider is selected.

For planning, use:

- A low-cost 1-vCPU VM or equivalent container for the application.
- A provider cost calculator for the selected host.
- Provider billing for model token usage.
- A small persistent disk for SQLite and backups.

Do not estimate a monthly total without the target provider, region, traffic,
model usage, and retention policy.

## 6. Proposed implementation plan

### Phase 0: approval and baseline

1. Confirm the target environment, domain, provider, model, and data handling.
2. Confirm whether the application is a private single-user service or a
   shared service.
3. Pin a supported Python version in project configuration.
4. Record the currently passing test baseline.

### Phase 1: production hardening

1. Add explicit Python version and dependency lock/constraints.
2. Add a dedicated production settings validation path. Fail startup when
   `ITACHI_API_KEY` is empty or when external model use lacks consent.
3. Add structured logging, request IDs, and safe error logging.
4. Add `/health/live` and `/health/ready` semantics if orchestration requires
   them. Keep `/health` compatible.
5. Add database migration/versioning.
6. Add graceful shutdown and startup checks.
7. Add request limits/rate limiting if exposed beyond a trusted network.
8. Add tests for startup configuration, database failure, model failure,
   task dependency cycles, and concurrent task claiming.

### Phase 2: deployment packaging

1. Add a minimal container image or deployment manifest only after selecting
   the deployment target.
2. Add a non-root runtime user and a writable persistent database mount.
3. Add a reverse proxy or platform TLS termination.
4. Add secrets injection from the host/platform secret manager.
5. Add a single-worker production command.

### Phase 3: operations

1. Add CI for tests, compile checks, dependency checks, and container scan.
2. Add metrics and alerts for availability, model failures, task failures,
   queue age, database size, and disk capacity.
3. Add backup and restore procedures.
4. Add a rollback procedure and deployment smoke test.

### Phase 4: scale decision

Only after traffic and reliability requirements are known:

- For multiple replicas, replace the in-process worker with a separate worker
  process/service or a durable queue.
- Move SQLite to a managed database only if the application is adapted for
  concurrent database semantics and migrations.
- Add distributed locking or lease-based task claiming.
- Add per-user authentication and authorization.

## 7. Architecture

### Current architecture

```text
Client
  -> FastAPI/Uvicorn
     -> Bearer-key auth
     -> Chat API -> ConversationStore -> SQLite
                    -> ModelManager -> HTTPX -> external/local model
     -> Task API -> TaskStore -> SQLite
                  -> TaskEngine -> in-process asyncio worker
                                  -> echo/delay handlers
     -> Health endpoint
```

### Recommended single-instance architecture

```text
Internet / trusted client
  -> DNS -> HTTPS reverse proxy/load balancer
  -> one FastAPI/Uvicorn process
     -> SQLite on persistent storage
     -> one in-process task worker
     -> configured model provider
```

Use one application replica and one worker. Do not run multiple Uvicorn workers
or replicas against the same SQLite file until task claiming and worker
coordination are redesigned.

## 8. Risks and mitigations

| Risk | Evidence | Mitigation |
|---|---|---|
| Single-process worker | `TaskEngine` starts one `asyncio` task in application lifespan | Run one replica/worker; do not scale horizontally |
| SQLite concurrent scaling limits | One database file is shared by conversation/task stores | Keep one instance; use persistent storage; back up |
| Static bearer key | `ITACHI_API_KEY` is one shared key | Use a strong secret; restrict network; rotate manually |
| External data transfer | Chat history and task instructions are sent to model provider | Require consent; choose provider/data policy; avoid sensitive data |
| No schema migrations | Tables are created with `CREATE TABLE IF NOT EXISTS` | Add migration/version checks before schema changes |
| No rate limit | API routes have no throttling | Put behind trusted proxy/rate limit or add application limiter |
| No observability | No metrics/tracing/logging configuration | Add structured logs, metrics, alerts |
| Worker pause semantics | Running tasks pause only between steps | Document; do not expect interruption of a delay |
| Dependency cycles | The queue can wait forever for cyclic dependencies | Validate dependency graph or detect cycles |
| Task state races | SQLite and process locks are local | Keep one process; add atomic claim/lease for future scale |
| Secret exposure | `.env` is ignored, but example values are not secrets | Use secret manager; never commit `.env` |
| Python support unknown | No `requires-python` declaration | Pin/test an exact runtime before deployment |
| Dependency range drift | Requirements are ranges, not locked | Generate and commit an audited lock for deployment |

## 9. Assumptions and unresolved questions

Assumptions:

- The application is intended as a private or small-team backend.
- A single-instance deployment is acceptable for the initial production
  release.
- SQLite persistence is acceptable for the initial workload.
- `gpt-4o-mini` or another OpenAI-compatible model is acceptable.
- The repository owner will approve any source or production deployment change.

Unresolved questions:

1. Which hosting provider, region, and account will be used?
2. What domain and DNS provider will be used?
3. Which Python version is officially supported?
4. Is the intended model provider OpenAI or another compatible provider?
5. What are the provider's model, cost, rate limit, and data-retention terms?
6. Is the service private, public, or shared by multiple users?
7. What is the expected request/task volume and retention period?
8. Is an external database required for the initial deployment?
9. What backup, recovery-point, and recovery-time objectives apply?
10. What monitoring and alert destination is approved?
11. Is a frontend expected in this repository?
12. Is production deployment explicitly approved?

## 10. Build, test, and verification

### 10.1 Local setup

Windows:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Linux:

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `ITACHI_API_KEY` and, for model use, `AI_API_KEY`. Set
`AI_EXTERNAL_DATA_CONSENT=true` only after approving external data transfer.

### 10.2 Build/check commands

The project is interpreted Python and has no compile/build command:

```powershell
python -m compileall -q backend
python -m pip check
```

### 10.3 Test commands

```powershell
python -m pytest -q backend/tests
```

Additional recommended checks before deployment:

```powershell
python -m pytest -q backend/tests
python -m compileall -q backend
python -m pip check
git diff --check
```

### 10.4 Runtime verification

Start locally:

```powershell
python -m backend.main
```

Verify:

```powershell
curl http://127.0.0.1:8000/health
```

With a configured API key:

```powershell
curl -H "Authorization: Bearer <ITACHI_API_KEY>" `
  -H "Content-Type: application/json" `
  -d "{\"message\":\"Hello\"}" `
  http://127.0.0.1:8000/api/chat
```

Do not place real secrets in command history or logs.

## 11. Deployment plan

### 11.1 Recommended initial target

Use a single Linux VM or equivalent single-container host with:

- One Uvicorn process.
- One in-process task worker.
- A persistent SQLite file.
- A reverse proxy or platform HTTPS endpoint.
- Secret injection for `ITACHI_API_KEY` and `AI_API_KEY`.
- Scheduled backups of the SQLite database.

Do not use multiple Uvicorn workers or multiple replicas for the initial
deployment.

### 11.2 Hosting options

| Option | Fit | Notes |
|---|---|---|
| Linux VM (Azure VM, AWS EC2, GCP Compute Engine, or equivalent) | Recommended | Full control, simple SQLite persistence, one-process architecture |
| Managed container platform with a persistent volume | Suitable | Requires volume/ephemeral-storage behavior verification |
| Platform-as-a-Service with persistent disk | Suitable | Verify SQLite file persistence and single-instance constraints |
| Serverless function platform | Not recommended | In-process worker lifecycle and SQLite persistence do not fit |
| Multiple-container/managed database deployment | Not current-fit | Requires worker/claim redesign and database migration |

Provider-specific setup is unknown and must be approved before implementation.

### 11.3 Required infrastructure

- Linux host or container runtime.
- Python runtime matching the pinned supported version.
- Persistent writable database directory.
- Outbound HTTPS access to the model provider.
- Reverse proxy/load balancer or platform HTTPS endpoint.
- DNS domain, if public.
- Secret manager or host-level secret injection.
- Backup storage.
- Monitoring/log destination.

### 11.4 Environment setup

Production environment:

```text
ITACHI_HOST=0.0.0.0
ITACHI_PORT=8000
ITACHI_API_KEY=<secret>
DATABASE_PATH=/var/lib/itachi-jarvis/itachi.db
AI_API_BASE=<approved-provider-base>
AI_API_KEY=<secret>
AI_EXTERNAL_DATA_CONSENT=<approved-true-or-false>
AI_MODEL=<approved-model>
AI_TIMEOUT_SECONDS=60
```

The exact host path, provider base, model, and timeout should be selected
before deployment. The sample values above are not an instruction to enable
external data transfer.

### 11.5 Build and start commands

No build artifact is currently generated. The current production-style command
should be:

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
```

The process manager or platform must keep one worker and restart on failure.
Do not use `--workers 2` or higher.

### 11.6 Secrets management

- Store `ITACHI_API_KEY` and `AI_API_KEY` in the host/platform secret manager.
- Inject secrets as environment variables at runtime.
- Do not place secrets in Git, container layers, build logs, or chat logs.
- Keep `.env` local and ignored.
- Rotate the static API key on compromise or planned schedule.
- Restrict model-provider key permissions to the needed API.

### 11.7 Database and storage

- Mount persistent storage at the configured database directory.
- Use a single SQLite database file.
- Ensure the service account can create and write database files.
- Enable backup of the database and WAL/SHM files as a consistent snapshot.
- Test restore before production.
- Monitor disk usage and database growth.

For SQLite backups, prefer a filesystem snapshot or SQLite backup procedure
that is consistent with an active database. The repository does not currently
provide a backup script.

### 11.8 Domain and HTTPS

- Acquire/confirm the domain.
- Create DNS records only after the target host/IP is known.
- Terminate TLS at a reverse proxy or platform endpoint.
- Redirect HTTP to HTTPS.
- Restrict administrative access.
- Keep `/health` accessible to the platform health check.

### 11.9 CI/CD

No CI/CD configuration exists. A future pipeline should:

1. Check out the branch.
2. Set up the pinned Python version.
3. Install dependencies.
4. Run `python -m pytest -q backend/tests`.
5. Run `python -m compileall -q backend`.
6. Run `python -m pip check`.
7. Run `git diff --check`.
8. Build and scan the deployment artifact.
9. Deploy to a staging environment.
10. Run smoke checks.
11. Require approval before production deployment.

Do not deploy on a test failure.

### 11.10 Monitoring

At minimum:

- Process/alive status.
- HTTP 5xx rate.
- `/health` status.
- Model request failures.
- Task failure/retry rate.
- Queue age and queue depth.
- Database file size and free disk.
- Application error logs.
- Provider/model quota/rate-limit status.

Alerts should be sent to an approved destination. No destination is configured.

### 11.11 Rollback

1. Keep the previous immutable artifact and configuration.
2. Stop the new release.
3. Restore the previous artifact/configuration.
4. Verify database compatibility; do not roll back a database schema without a
   tested migration/restore plan.
5. Run health and API smoke checks.
6. Restore a database backup only if the rollback requires it and the restore
   was tested.

### 11.12 Post-deployment checks

1. Confirm `/health` returns 200.
2. Confirm unauthenticated `/api` requests return 401.
3. Confirm an invalid API key returns 401.
4. Confirm a valid key can create and retrieve a task.
5. Confirm an `echo` task succeeds and records events.
6. Confirm model chat works only with approved configuration.
7. Confirm database persistence across process restart.
8. Confirm task worker resumes queued tasks after restart.
9. Confirm disk usage and backup completion.
10. Confirm logs and alerts are visible.

## 12. Proposed repository changes

The current repository and request make only a proposal document clear.
Therefore, this task changes no application source code.

Before any source implementation:

- Obtain approval for the target architecture and deployment provider.
- Decide Python support and dependency locking.
- Decide model provider and external-data consent.
- Decide whether to add a container, CI workflow, migrations, observability,
  or a frontend.

Any future implementation should be submitted as a separate focused change
with tests and deployment evidence.

## 13. Verification evidence for this proposal

The proposal is based on the repository data listed above. The following
checks should be run after the proposal is committed:

- `python -m pytest -q backend/tests`
- `python -m compileall -q backend`
- `python -m pip check`
- `git diff --check`

The actual results are reported separately in the task completion report.
