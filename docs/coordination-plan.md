# ADMOSA Coordination Plan

This plan describes how a four-person team (two backend developers, one frontend developer, one QA analyst) delivers and evolves the ADMOSA secure file-management platform. Estimates are planning points/relative effort, not commitments. The implemented repository already reflects this plan; delivery items marked **unverified** require an AWS account, GitHub remote, Docker environment, or browser/PDF tooling that is not available in the current workspace. See [technical manual](technical-manual.md), [operations runbook](operations.md), and [user manual](user-manual.md).

## 1. Team, cadence, and delivery assumptions

| Role | Primary responsibilities |
|---|---|
| Backend developer A (BE-A) | Accounts/authentication, authorization service, user/area administration, audit model/immutability |
| Backend developer B (BE-B) | Documents/upload/download/delete, storage adapter, audit integration, deployment scripts/CI support |
| Frontend developer (FE) | Templates, HTMX/Bootstrap interactions, forms/accessibility, error pages; later screenshots/manual UI verification |
| QA analyst (QA) | Test strategy, acceptance/role-matrix cases, integration/E2E verification, release gate, defect tracking |
| Shared | Architecture, security review, Terraform, CI/CD, documentation, live review preparation |

Cadence: two-week sprints, sprint planning/refinement, daily 15-minute blocker sync, mid/end-sprint demo and retrospective. Definition of ready: clear role/scope, acceptance criteria, dependency/API contract, test data, and security impact identified. The assumption is one shared product backlog and trunk-based, short-lived branches. A compressed evaluation schedule should preserve security/test/documentation gates even if fewer stories are completed per sprint.

## 2. Backlog by two-week sprint

Total estimated effort is about 160–170 points across five two-week sprints (about 10 weeks), with the last sprint containing release hardening and buffer. Dependencies and parallel work are called out below. Stories may be split but acceptance criteria remain required.

### Sprint 1 — Foundation, identity, and data model (est. 35 pts)

| ID | User story | Acceptance criteria | Est. | Owner / dependency |
|---|---|---|---:|---|
| US-01 | As a developer, I need a runnable Django project with pinned dependencies and repository conventions | Project starts with pinned Python/Django/PostgreSQL packages; settings split into base/local/test/production; env-driven configuration; migrations run; repository README/local setup exists; branch/commit/PR conventions documented | 5 | BE-A; enables all |
| US-02 | As a user, I need to sign in and out securely with email/password | Custom email user model; Argon2id hashing; login/logout screens; generic auth errors; failed attempts throttled (5/15 min per email+IP with Retry-After); Secure/HttpOnly/SameSite cookies in production; session rotation/8h age; disabled users denied immediately; auth audit hooks present | 8 | BE-A; depends US-01; FE login template in parallel |
| US-03 | As a developer, I need the role/area/file/audit schema and constraints | Models/migrations for Role, Area, User, ManagerArea, FileRecord, AuditEvent; case-insensitive unique email/area name; role/area and email constraints; file UUID/opaque key/size/type/deletion constraints; indexes; admin roles have no home area; migrations clean | 8 | BE-A; depends US-01; FE/QA review fixtures |
| US-04 | As a user, I need the application shell and role-aware navigation | Bootstrap/HTMX base, responsive navigation, messages, 403/404/500 templates, forms/error rendering, accessibility basics; nav hides unavailable actions; templates are not the security boundary | 5 | FE; depends US-01; BE provides URL contract |
| US-05 | As a team, we need automated checks and initial CI | Ruff format/check, Bandit, ShellCheck later, pytest configuration; CI workflow runs lint/tests against PostgreSQL service; no job succeeds with failures | 5 | BE-B/QA; depends US-01; runs through all sprints |
| US-06 | As an operator, I need seeded fictitious demo data | Idempotent `seed_demo` creates three areas and five users across all roles with secure env-supplied passwords; no committed passwords; admin/standard isolation fixture; command tested | 4 | BE-A; depends US-03; QA validates fixtures |

**Sprint 1 outcome/demo:** local login/logout as seeded users, migrations, test shell, CI draft. **Parallel:** FE builds shell against URL skeleton; BE-B starts S3 storage adapter/upload validation design and Terraform module skeleton; QA drafts role matrix and fixtures.

### Sprint 2 — Core file workflow and storage (est. 36 pts)

| ID | User story | Acceptance criteria | Est. | Owner / dependency |
|---|---|---|---:|---|
| US-07 | As an authorized user, I need server-validated uploads to private storage | Upload form/service; PDF/PNG/JPEG allowlist; max 20 MiB; extension+MIME+magic-byte validation; non-empty; sanitized display filename; UUID ID and backend-generated opaque S3 key; SSE upload; owner/area assigned server-side; failure handling without leaking bucket/key; audit upload event | 13 | BE-B; depends US-02/03; FE upload template parallel |
| US-08 | As a user, I need authorized listing, filename search, and pagination | Authorization filtering before search/count/pagination; newest-first list; case-insensitive trimmed filename search; 20 per page; deleted/out-of-scope excluded; only allowed actions rendered; HTMX-friendly partial updates | 8 | BE-A/BE-B + FE; depends US-03/04; auth policy core |
| US-09 | As a user, I need authenticated streaming downloads | Download route re-authorizes active user/non-deleted file; streams S3 bytes; attachment + nosniff + no-store; no S3 URL/key in response; generic 404 for missing/deleted/out-of-scope; audit success/denied without content/keys | 5 | BE-B; depends US-07/08 |
| US-10 | As a user, I need logical deletion of files I am allowed to delete | Delete confirmation modal; permission by role matrix; sets deleted_at/deleted_by; removes from all lists; direct old URL generic 404; S3 object retained; audit deletion/denied | 5 | BE-B + FE; depends US-08; role matrix from US-13 |
| US-11 | As a security owner, I need one tested authorization service | Central `AuthorizationService` for view/download/delete/audit/admin; reloads current user/active/file; owner-only for standard; area-manager can download standard area files but delete only own; manager current managed-area scope; admin all; generic 404; denied attempts audited for concrete files | 13 | BE-A; can start Sprint 1 late; blocks US-08/09/10/12/14; QA writes unit tests alongside |
| US-13 | As QA, I need an enforceable role/scope test matrix | Tests cover every role action, area-manager deletion restriction, manager multi-area scope, admin all, direct UUID/IDOR, disabled user and role/area change immediacy, deleted files, audit denied attempts | 8 | QA + BE-A; depends US-11/08; runs Sprint 2–3 |

**Sprint 2 outcome/demo:** backend upload/list/download/delete with moto S3 and seeded roles; minimal file UI; IDOR tests. **Parallel:** FE file templates/modal; QA integration suite; BE-B starts Compose Dockerfile; BE-A starts user administration services/forms.

### Sprint 3 — Administration and audit history (est. 36 pts)

| ID | User story | Acceptance criteria | Est. | Owner / dependency |
|---|---|---|---:|---|
| US-12 | As an auditor/manager/administrator, I need immutable, scoped audit history | All required action types recorded (login success/failure/logout, upload/download/delete, denied download/delete); actor email+area and file ID/name snapshots; IP/request ID/user agent; no passwords/session/contents; append-only model+PostgreSQL trigger; no edit/delete UI; admin sees all incl system events; manager sees own + managed-actor-area snapshot events; standard/area manager 403; action filter/pagination after authorization | 13 | BE-A + FE; depends US-02/11/08/09; QA tests immutability/filtering/paging |
| US-14 | As an administrator, I need user lifecycle management | User list/create/edit with pagination; exactly one role; role/area validation (standard/area manager require active home area; manager requires ≥1 area and no home; admin no home/managed); unique normalized email; Argon2id password with validators on create/change; activation/deactivation; self role/deactivation guard; last active admin guard; immediate effect on target; fresh-area checks against stale selection | 13 | BE-A + FE; depends US-03/11/02; QA tests guards/validation |
| US-15 | As an administrator, I need area lifecycle management | Area list/create/edit; trimmed case-insensitive unique names; active toggle; deactivation blocked while active standard users/area managers home there; inactive areas cannot be newly assigned (manager existing assignment handling documented); historical files/audit retained; no silent reassignment | 8 | BE-A + FE; depends US-03/11; QA tests block and reactivation |
| US-16 | As any user, I need understandable, non-leaking error handling | Validation/auth errors user-friendly; no stack traces/SQL/paths/keys; generic 404 for missing/deleted/out-of-scope; custom 403/404/500; CSRF failure handled; logs include safe request correlation | 5 | BE-B + FE + QA; depends US-04; can run parallel earlier |
| US-17 | As a security engineer, I need protection against abuse and headers | Request ID + JSON logging without sensitive fields; health endpoint checks DB+S3 and returns safe status; security headers/ CSP/HTTPS redirect controls; upload/proxy size limits; non-root image; Axes lockout behavior tested | 8 | BE-B; depends US-02/07; QA negative tests |

**Sprint 3 outcome/demo:** administrator creates/edits users/areas with guards; manager audit filter/pagination; immutable audit rejected mutation; standard/area manager 403. **Parallel:** BE-B can start container/Compose work while BE-A completes administration; FE builds admin/audit templates; QA automates role matrix and admin edge cases; Terraform starts with networking/storage module scaffolding.

### Sprint 4 — Deployment platform and operations (est. 36 pts)

| ID | User story | Acceptance criteria | Est. | Owner / dependency |
|---|---|---|---:|---|
| US-18 | As an operator, I need reproducible containers and Compose runtime | Multi-stage/slim Python 3.12.11 image, non-root UID 10001, pinned requirements, collectstatic at build, Gunicorn command, healthcheck-compatible; Compose `proxy/web/db` private network, persistent EBS volume, Caddy automatic HTTPS, size caps, read-only web/tmpfs; production env vars fail fast; no secrets in image/Compose/env example; config validation passes | 13 | BE-B; depends US-07/17; FE not required; can start Sprint 2 parallel |
| US-19 | As an operator, I need AWS infrastructure as code | Terraform bootstrap state bucket/lock table and demo environment modules for VPC/subnet/SG/EIP/EC2/S3/ECR/IAM/OIDC/SSM/CloudWatch; private encrypted versioned bucket with lifecycle; least-privilege roles; no static keys; pinned provider/Terraform; fmt/init/validate clean; inputs/outputs documented; prevent_destroy for critical data; cost estimate | 13 | BE-B/BE-A; depends US-18/env contract; can start Sprint 3 parallel; AWS apply needs credentials (unverified) |
| US-20 | As a developer, I need CI/CD that deploys only after gates | Workflows: lint/security scan/dependency audit/Django check/pytest/build/Trivy on PR/main; main-only deploy job with protected environment, OIDC, immutable ECR SHA tag, S3 deployment asset upload, SSM command + polling, public smoke test retries; Terraform workflow format/validate/plan; actionlint clean; no plaintext secrets | 10 | BE-B + QA; depends US-18/19/05; GitHub execution unverified without remote |
| US-21 | As an operator, I need safe host deployment, backup, restore, rollback | `deploy.sh` fetches four SSM secrets without echo, logs in to ECR, pulls immutable image, starts/waits db, runs pre-deployment backup, migrate, idempotent seed, compose up/health; rollback swaps recorded image; backup cron S3 SSE/lifecycle; restore to fresh DB only with validation; smoke script checks HTTPS/headers/health/auth redirect; ShellCheck clean | 8 | BE-B; depends US-18; smoke design QA review; live AWS run pending |

**Sprint 4 outcome/demo:** Docker build/config validation; Terraform validate; CI workflow static validation; scripts pass ShellCheck/syntax; deployment runbook and smoke script ready. **Parallel:** FE final UI polish; QA writes post-deploy checklist and prepare synthetic PDF/PNG/JPEG fixtures; BE-A begins architecture/technical manual; release owner requests AWS/GitHub/DNS credentials.

### Sprint 5 — Documentation, delivery, and acceptance (est. 24 pts + buffer)

| ID | User story | Acceptance criteria | Est. | Owner / dependency |
|---|---|---|---:|---|
| US-22 | As an evaluator, I need complete architecture and operations documentation | Technical manual with context/container/component/deployment/login/download diagrams, ER model, permission model, tech choices, ADR summaries, threat model, evolution scenarios, env vars, installation/deployment, cost assumptions; operations runbook covers backup/restore, file recovery, monitoring, health, log retention, HSTS, rollback, troubleshooting | 8 | BE-A + BE-B; depends implemented behavior/US-18–21; rendered PDF in `deliverables/` |
| US-23 | As a user/evaluator, I need user and verification documentation | README local setup/demo/test URL placeholders; user manual with access, demo accounts, role-specific upload/list/download/delete/audit/user/area instructions and local-demo screenshots; smoke-test checklist per role; coordination plan (this document); onboarding guide; PDFs rendered to `deliverables/` | 8 | FE (UI/user manual) + QA (smoke checklist) + BE-A; depends US-07–17; local screenshots/PDF generated; refresh public-environment captures after provisioning |
| US-24 | As a release owner, I need a verified deployment and sign-off | Provision bootstrap/demo with reviewed plans; create DNS + four SSM secrets; configure GitHub environment/OIDC; merge to main; pipeline deploys; automated smoke + manual role checklist pass; backup/restore drill recorded; HSTS enablement decision; evidence/screenshots/PDFs attached; environment remains available through evaluation | 8 | Shared; depends all; **blocked** locally by no AWS credentials/GitHub remote/Docker daemon (local screenshots/PDFs generated; public environment verification pending) |

**Sprint 5 outcome:** all Markdown/manual/checklist docs, local-demo screenshots, and rendered PDFs complete; full validation rerun; final AWS/GitHub/DNS/public-smoke tasks scheduled immediately when access is available. Keep a buffer for external delays (DNS/TLS, AWS quota/OIDC setup, certificate issuance, review feedback).

## 3. Dependencies, parallelization, and schedule risks

Dependency chain: US-01 → US-02/03 → US-11 (policy) → US-07/08/09/10/12/14/15 → deployment acceptance US-24. CI US-05 starts early and gates everything. Terraform US-19 and Compose US-18 can progress in parallel after the settings/storage/secrets contract is fixed. FE can build shell/upload/list/modal/admin screens against agreed URLs while BE services land; QA can derive manual cases from requirements immediately and automate as URLs/policies stabilize.

Main risks and responses:

| Risk | Likelihood/impact | Mitigation / trigger |
|---|---|---|
| AWS credentials, DNS, or GitHub OIDC not available | High / High | Start bootstrap/account validation in Sprint 3; use explicit owner and deadline; keep deployment artifacts validated offline; escalate if no access by Sprint 5 start |
| DNS/TLS certificate failure or `sslip.io` replacement | Medium / High | Real domain preferred; A record to EIP verified before HSTS; Caddy logs; temporary fallback documented; keep HSTS disabled until verified |
| Authorization/IDOR defect found late | Medium / Critical | Central policy + unit/integration matrix from Sprint 2; negative tests/audit denial; security review gates merge; no template-only enforcement |
| Secret leakage in config/logs/Terraform | Low / Critical | SSM SecureString + instance role, OIDC, no static keys; log redaction tests; secret review in PR checklist and deployment audit |
| Single-host failure or backup restore failure | Medium / High | Daily backups + 30-day retention; documented restore/cutover; restore drill; alarms; accept single-host limitation for demo and document RDS/HA evolution |
| Scope creep or frontend/back-end mismatch | Medium / Medium | Fixed acceptance criteria/URL contracts; sprint demos; defer non-essential enhancements (SPA, MFA, purge) to documented evolution scenarios |
| Docker/GitHub/AWS access unavailable in current workspace | High / Medium | Keep configs validated where possible; local screenshots/PDFs were rendered with a temporary Chromium pipeline; run container build/public smoke/E2E and refresh public screenshots in an environment with Docker, GitHub, AWS, and a browser before submission; do not claim unverified deployment |
| Review time/team member unavailable | Medium / Medium | Cross-review backend areas; QA owns reproducible checklist; maintain buffer in Sprint 5; pair on Terraform/CI |

If a critical story slips: freeze scope, prioritize security/authorization and deployability, reassign across backend pair, split story by deliverable slice, and record the decision in the ADR/coordination log. For a technical disagreement (for example microservices vs monolith): write the options/consequences in an ADR, timebox a spike, decide based on requirements/operational capacity, and document review triggers. In a live scenario where a critical story is delayed, show the dependency/risk board, cut non-critical remaining stories, negotiate a precise reduced scope/date, and protect the quality gate.

## 4. Contribution guide

### 4.1 Branching and commits

- Trunk-based development: protected `main` always deployable; short-lived branches `feature/<topic>`, `fix/<ticket>`, `docs/<topic>`, `chore/<topic>` (for example current `feature/foundation-auth-files-audit`). Rebase/merge `main` frequently, keep branches small, delete after merge.
- Commit convention: imperative, concise, optional scope: `feat(documents): validate upload signatures`, `fix(accounts): block stale inactive area`, `test(audit): cover managed-area visibility`, `docs(ops): document restore cutover`, `chore(ci): add dependency audit`. Do not commit secrets, populated `.env`, `terraform.tfvars`, plans, state, or generated credentials.
- Never force-push protected `main`; no direct commits to `main` once remote protection is enabled. Current local repo has no remote yet; when a remote is authorized, push feature branch and open PR(s) to create the required history.

### 4.2 Pull-request process

1. Open a PR (draft allowed) with summary, linked story/issue, risk/security notes, test commands/results, screenshots for UI, migration/rollback notes if applicable.
2. CI must pass: Ruff format/check, Bandit, pip-audit, ShellCheck, Django check, full pytest with PostgreSQL, image build/scan, Terraform fmt/validate, actionlint/config checks as applicable.
3. At least one reviewer (or a documented self-review with checklist when a one-person team) reviews diff for correctness, security, tests, and maintainability before merge. Use review comments to discuss defects and resolve threads.
4. For the live code-review exercise, an intentionally defective PR should be reviewed constructively: identify authorization/logic/security issues, explain impact and requested change, verify fixes and tests, approve only after checks/evidence. Do not merge with unresolved blocking findings.
5. Squash-merge or merge-commit per team decision with a conventional message; delete branch; ensure `main` deployment succeeds before further work.

### 4.3 Review checklist

- [ ] Authorization goes through `AuthorizationService`; no view/template-only security; current user/file state reloaded.
- [ ] Role matrix scope tested, including area-manager deletion restriction, multi-area managers, denied UUID access, immediate deactivation/role changes.
- [ ] Input validation is server-side; file size/type/extension/MIME/signature constraints intact; no client-controlled owner/area/S3 key.
- [ ] No direct/presigned S3 URLs; no secrets, passwords, session IDs, cookies, tokens, object keys, or file bytes in logs/audit/responses.
- [ ] Audit events appended with durable snapshots; no edit/delete path; denied attempts audited only for existing concrete files.
- [ ] CSRF on state-changing forms; HTTPS/cookie/header settings not weakened in production; production env required values fail fast.
- [ ] Migrations reversible/safe or forward plan documented; constraints/indexes/triggers correct; tests use fictitious data and cover edge cases.
- [ ] Error handling generic and understandable; no stack traces/internal paths; account/area guards preserved.
- [ ] Docs/runbook/smoke checklist updated; deployment/rollback impact considered; CI/checks green; no unrelated or generated/secret files in diff.

### 4.4 Definition of Done

A story is done when acceptance criteria are met; code and migration are reviewed/merged to `main`; relevant unit/integration tests exist and pass locally and in CI; security/negative cases covered; logs/audit behavior verified; configuration/docs updated; no known blocking defects; acceptance demonstrated/demoed to QA/product owner; deployment impact and rollback path recorded. A release is done only after production-like validation, automated smoke test, manual role checklist, and operations sign-off in the target environment.

## 5. Test strategy

| Level | Scope | Responsibility | Tooling/environment | Exit criteria |
|---|---|---|---|---|
| Unit | Authorization rules per role/file/audit scope; validation helpers (filename sanitization, signatures, 20 MiB); service guards (last admin, self-edit, area deactivation, user/area validation); audit append-only model guards; storage key generation | Backend owners; QA reviews cases | pytest, Django test DB, moto S3; fast, no external credentials | All branches of policy/service logic covered; failures deterministic |
| Integration | Django views/forms/urls with PostgreSQL and mocked S3: login/logout/throttle, session/disabled-user immediacy, upload/list/search/pagination, streaming download content/headers/no S3 URL, logical delete, IDOR generic 404, role matrix, manager multiple areas/audit scope, admin guards, audit filter/pagination/immutability, seed idempotence | Backend owners write; QA owns acceptance coverage/review | pytest-django with real PostgreSQL 16 service in CI; moto S3; fictitious data | Full suite green; role matrix and negative paths exercised; no secrets in responses/logs/audit |
| Static/config | Ruff format/lint, Bandit, pip-audit, Django system check, ShellCheck/bash syntax, actionlint, Terraform fmt/validate, Compose config parse, Caddy validate | Devs run locally; CI enforces | Local pinned tools/CI | Zero unresolved findings; tool versions reproducible |
| End-to-end/manual | Browser login, navigation, upload/download/delete/search/pagination for each role, admin user/area flows, audit screen, accessibility/responsive smoke, public HTTPS/TLS/headers/health; post-deploy smoke script | QA leads with FE/backend support; operator executes runbook | Real deployed environment/HTTPS + browser, synthetic PDF/PNG/JPG/renamed/oversize files; `scripts/smoke-test.sh` | [Role-based checklist](smoke-test-checklist.md) passed and recorded; screenshots captured |
| Security/ops | Container scan, dependency audit, secret review, CloudWatch/log checks, backup object/restore drill to fresh DB, rollback image exercise, alarm verification | QA + BE-B + release owner | CI Trivy; AWS environment | No critical/high finding unresolved; backup/restore evidence; alarms/logs observed; rollback understood |

**Test-environment deployment gate (all required):**

- [ ] Merged commit has green CI including tests, lint/security scans, image build/scan, config/Terraform checks.
- [ ] Terraform plan reviewed; DNS/SSM secrets/GitHub environment and OIDC configured; no secrets in repo/state/plans.
- [ ] Docker image/Compose runtime and backup/restore procedure verified in the target environment.
- [ ] Automated smoke test passes over valid HTTPS; HSTS off until verified; logs/CloudWatch/health show expected data.
- [ ] Manual role checklist passed or critical findings fixed; test data is fictitious; environment expected to remain available through evaluation.
- [ ] Rollback path recorded; deployment owner and monitoring window agreed.

Test data policy: only fictitious users/areas/documents; no real personal/company files; use synthetic fixtures; cleanup/restore plan for destructive tests; never test against production data with real credentials. CI uses placeholder secrets and moto/local endpoints.

## 6. Developer onboarding (target under 30 minutes)

### 6.1 Prerequisites

- Git, Python 3.12 (ideally 3.12.11), PostgreSQL 16 (or Docker for PostgreSQL), and `curl`. Docker is optional for tests but needed for container build/Compose. No AWS account is required for tests.
- Request repository access and read [README](../README.md), this plan, [technical manual](technical-manual.md), and [operations runbook](operations.md).

### 6.2 Fast path (10–20 minutes)

```bash
# 1. Clone and enter (replace URL with actual repo)
git clone <repo-url> admosa && cd admosa
git switch main && git pull

# 2. Virtual environment and pinned dev dependencies
python3.12 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r application/requirements-dev.txt

# 3. Start PostgreSQL 16 (example if Docker is available)
docker run --name admosa-test-db \
  -e POSTGRES_DB=admosa -e POSTGRES_USER=admosa \
  -e POSTGRES_PASSWORD=test-only-database-password \
  -p 5432:5432 -d postgres:16.4-bookworm

# 4. Configure test/development environment (never commit these)
export DJANGO_SETTINGS_MODULE=config.settings.test
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432
export POSTGRES_DB=admosa POSTGRES_USER=admosa
export POSTGRES_PASSWORD=test-only-database-password

# 5. Run tests and quality checks
cd application
pytest -q
cd ..
ruff format --check application && ruff check application

If you already have PostgreSQL, create a database/user and set those env vars; no Docker needed for pytest. This workspace's PostgreSQL example used port `55432` under `/home/david/.local/pgdata-admosa`, but any local PostgreSQL 16 works.

### 6.3 Run the app in a browser with local S3 mock (optional, 10 minutes)

With the same PostgreSQL env vars plus arbitrary non-secret credentials for moto:

```bash
# Terminal 1: local S3-compatible mock
moto_server -p 5000

# Terminal 2: create a local bucket once
python -c "import boto3; boto3.client('s3', endpoint_url='http://127.0.0.1:5000', region_name='eu-west-1', aws_access_key_id='testing', aws_secret_access_key='testing').create_bucket(Bucket='admosa-local', CreateBucketConfiguration={'LocationConstraint':'eu-west-1'})"

# In the app terminal (activate .venv, set Postgres env as above)
export DJANGO_SETTINGS_MODULE=config.settings.local
export AWS_REGION=eu-west-1 S3_BUCKET_NAME=admosa-local S3_ENDPOINT_URL=http://127.0.0.1:5000
export AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing
cd application
python manage.py migrate
DEMO_USER_PASSWORD='<fictitious local password>' \
DEMO_ADMIN_PASSWORD='<fictitious local password>' \
python manage.py seed_demo
python manage.py runserver
```

Open `http://127.0.0.1:8000/accounts/login/` and use `demo.standard@example.test` etc. with the passwords you supplied. Local settings have `DEBUG=True` and insecure defaults; never expose them publicly. If S3/moto is not running, auth and admin screens work but uploads/downloads and `/healthz` storage check fail — start moto and create the bucket.

### 6.4 Where to look and how to contribute

1. Read the current sprint stories/acceptance criteria above and check the board/PRs.
2. Pick a small story or bug; branch `feature/<topic>` from updated `main`; run focused tests while developing and full suite/linters before push.
3. Keep docs/runbook/smoke checklist in sync; never commit secrets, generated `.env`, Terraform state/plans/tfvars.
4. Open a PR with evidence; address review; merge only after checks pass and Definition of Done is met.

Fast troubleshooting: test DB connection refused → confirm PostgreSQL is running and host/port env match; `moto` missing bucket → create it with the command above; migrations/test DB residue → create a fresh test database (tests use a test DB, never point `POSTGRES_DB` at production); Caddy/Docker issues → see [operations troubleshooting](operations.md#13-troubleshooting). If blocked for more than 15 minutes, post the command, error, and environment in the team channel.
