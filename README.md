# ADMOSA Secure File Management Platform

A server-rendered Django application for role- and area-scoped file management. It provides email/password authentication, file upload, search, pagination, authorized streaming downloads, logical deletion, append-only audit history, and administrator-only user/area administration.

The repository includes the application, automated tests, production container image, Docker Compose runtime, Terraform infrastructure, GitHub Actions CI/CD, and operational scripts.

## Security and behavior highlights

- **Server-side authorization on every request.** `core.authorization.AuthorizationService` is the policy layer; templates only reflect decisions and are never the security boundary.
- **Current-state permissions.** Users, roles, areas, managed-area assignments, and active status are reloaded so changes apply on the next protected request.
- **Four roles.** `STANDARD_USER`, `AREA_MANAGER`, `MANAGER`, and `ADMINISTRATOR` with the permission matrix in [admosa-project-documents/01-requirements.md](admosa-project-documents/01-requirements.md).
- **File allowlist.** PDF, PNG, and JPEG up to 20 MB. Filename, extension, declared MIME type, size, and magic bytes are checked server-side.
- **Private object storage.** File bytes live in a private, encrypted, versioned S3 bucket. Objects use backend-generated UUID keys; browser downloads stream through Django after authorization. No S3 URL or presigned URL reaches the browser.
- **Logical deletion.** Deleting sets metadata only; S3 objects remain for the demo. Deleted files return the same generic 404 as nonexistent/out-of-scope file IDs.
- **Append-only audit history.** Audit rows are protected by a PostgreSQL trigger against update/delete and include durable actor/file snapshots. Standard users and area managers cannot view audit history.
- **Authentication controls.** Argon2id password hashing, database-backed sessions, Secure/HttpOnly/SameSite=Lax cookies in production, login session rotation, 8-hour sessions, and `django-axes` throttling (5 failures per 15 minutes per normalized email and source IP).
- **Administration guards.** Administrators cannot change their own role or deactivate themselves; the last active administrator cannot be deactivated or demoted; active home-area users and area managers block area deactivation.
- **Operational controls.** Unauthenticated `/healthz` checks Django, PostgreSQL, and S3; structured JSON logs and request IDs go to stdout; CloudWatch receives container, proxy, bootstrap, and backup logs.

## Architecture at a glance

```text
Internet
  │  TCP 80 / 443
  ▼
Caddy container (TLS, HTTP→HTTPS, request-size cap)
  │ private Docker network
  ▼
Django + Gunicorn + WhiteNoise (non-root, read-only container)
  │                         │
  │ SQL                     │ HTTPS via EC2 instance role
  ▼                         ▼
PostgreSQL container     Private S3 bucket
  │
  └── persistent EBS-backed Docker volume

EC2 single host: Docker Compose, CloudWatch Agent, SSM Agent, daily backup cron
Terraform: VPC, public subnet, security group, EIP, EC2, S3, ECR, IAM/OIDC,
           CloudWatch log groups and alarms, SSM-managed instance
CI/CD: GitHub Actions → checks/tests/scan → OIDC → ECR → SSM → smoke test
```

The single-instance demo is intentionally not highly available. See [docs/technical-manual.md](docs/technical-manual.md) for diagrams, the ER model, threat model, ADRs, environment variables, cost assumptions, and evolution scenarios.

## Repository layout

```text
application/                 Django project and tests
  accounts/                  Custom user model, authentication, user administration
  organization/              Areas and manager-area assignments
  documents/                 File metadata, S3 storage adapter, file services/views
  audit/                     Append-only audit events and role-scoped viewing
  core/                      Authorization policy, health, logging, middleware, seed command
  config/                    Settings: base, local, test, production
  templates/ static/         Django templates, HTMX partials, CSS/JS
  Dockerfile                 Production image (Python 3.12.16, non-root UID 10001)
  requirements*.txt          Pinned runtime and development dependencies
deploy/                      Docker Compose, local/AWS overrides, Caddyfile, env example
scripts/                     Host deployment, rollback, backup, restore, smoke scripts
infrastructure/
  bootstrap/                 Remote Terraform state bucket and DynamoDB lock table
  modules/                   networking, compute, storage, identity, monitoring
  environments/demo/         Demo environment wiring and example config
.github/workflows/           CI and Terraform/plan workflows
docs/                        Operations runbook, smoke checklist, manuals, screenshots/
deliverables/                Rendered PDF manuals and coordination plan
admosa-project-documents/    Requirements, architecture proposal, ADR log, specification
```

## Local setup

### Prerequisites

- Python 3.12 (pinned container runtime: `3.12.16`)
- PostgreSQL 16 (pinned container runtime: `16.4`)
- Docker is optional for local unit/integration tests; it is required for container builds and Compose.
- No AWS account is required for the automated test suite; S3 is mocked with `moto`.

### Environment file

Create the local env file from the example and adjust values as needed. `deploy/.env` is ignored by Git and is only for local development; AWS runtime configuration comes from `/opt/admosa/config.env` and SSM Parameter Store.

```bash
cp deploy/.env.example deploy/.env
```

### Automated checks

```bash
# From the repository root
python3.12 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r application/requirements-dev.txt

# Start local PostgreSQL 16 through the local Compose override (published on 127.0.0.1:5432):
docker compose --env-file deploy/.env \
  -f deploy/compose.yaml -f deploy/compose.local.yaml up -d db

set -a
source deploy/.env
set +a
export DJANGO_SETTINGS_MODULE=config.settings.test

cd application
pytest -q
```

Quality commands from the repository root:

```bash
ruff format --check application
ruff check application
bandit -q -r application \
  -x application/accounts/tests,application/organization/tests,application/documents/tests,application/audit/tests,application/core/tests,application/conftest.py
shellcheck -x scripts/*.sh
pip-audit -r application/requirements.txt --progress-spinner off
cd application && python manage.py check
```

### Run the application locally

The local Compose override starts PostgreSQL 16, a local moto S3-compatible service, bucket initialization, Django/Gunicorn (`web`), and Caddy HTTPS (`proxy`). All local configuration comes from `deploy/.env`:

```bash
docker compose --env-file deploy/.env \
  -f deploy/compose.yaml -f deploy/compose.local.yaml up --build -d --wait

docker compose --env-file deploy/.env \
  -f deploy/compose.yaml -f deploy/compose.local.yaml run --rm --no-deps web \
  python manage.py migrate --noinput
docker compose --env-file deploy/.env \
  -f deploy/compose.yaml -f deploy/compose.local.yaml run --rm --no-deps web \
  python manage.py seed_demo
```

Open `https://localhost/accounts/login/`. Caddy uses its local internal CA, so the browser may warn until you trust that CA; `curl -k` is suitable for local checks. Authentication and admin views work without S3; upload, download, and `/healthz` use the local moto S3 service.

For a host development server instead, keep `db` and `moto` running from the local Compose stack, source `deploy/.env`, and run `python manage.py runserver` from `application/` (`DJANGO_SETTINGS_MODULE=config.settings.local` in the env file) on `http://127.0.0.1:8000`. Local settings intentionally use `DEBUG=True` and development defaults; never expose them publicly.

## Demo data

`python manage.py seed_demo` is idempotent and runs after migrations on every deployment. Passwords come only from deployment secrets; they are never committed.

| Email | Role | Home area | Managed areas | Password secret |
|---|---|---|---|---|
| `demo.standard@example.test` | Standard user | Operations | — | `DEMO_USER_PASSWORD` |
| `demo.areamanager@example.test` | Area manager | Operations | — | `DEMO_USER_PASSWORD` |
| `demo.finance@example.test` | Standard user | Finance | — | `DEMO_USER_PASSWORD` |
| `demo.manager@example.test` | Manager | None | Operations, Finance | `DEMO_USER_PASSWORD` |
| `demo.admin@example.test` | Administrator | None | — | `DEMO_ADMIN_PASSWORD` |

Areas created by the seed: **Operations**, **Finance**, **Research**. Use fictitious documents only.

## Configuration overview

Production settings (`config.settings.production`) require these environment variables. Compose fails fast if a required variable is missing.

| Variable | Purpose | Source in demo deployment |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` | Compose |
| `DJANGO_SECRET_KEY` | Django cryptographic secret | SSM SecureString `django_secret_key` |
| `DJANGO_ALLOWED_HOSTS` | Public hostname(s) | Host non-secret `config.env` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | HTTPS origin(s) | Host non-secret `config.env` |
| `POSTGRES_DB`, `POSTGRES_USER` | Database name/user | Host non-secret `config.env` |
| `POSTGRES_PASSWORD` | Database password | SSM SecureString `postgres_password` |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Docker database endpoint | Compose (`db:5432`) |
| `AWS_REGION` | AWS region (`us-east-2`) | Host `config.env` |
| `S3_BUCKET_NAME` | Private file/backup/deployment bucket | Host `config.env` |
| `S3_ENDPOINT_URL` | Optional S3-compatible endpoint (blank in AWS) | Host `config.env` |
| `DEMO_USER_PASSWORD` | Seed password for non-admin demo users | SSM SecureString `demo_user_password` |
| `DEMO_ADMIN_PASSWORD` | Seed password for demo administrator | SSM SecureString `demo_admin_password` |
| `DJANGO_SECURE_HSTS_SECONDS` | HSTS max-age; default `0` until HTTPS is verified; the verified demo host uses `3600` | Host `config.env` |

The host-side `config.env` contains no secrets and is created with mode `0644`; secrets are fetched at deployment time from SSM Parameter Store using the EC2 instance role. See [deploy/.env.example](deploy/.env.example) for local Compose placeholders.

## Compose environments

`deploy/compose.yaml` defines `db`, `web`, and `proxy`. Environment-specific overrides keep local and AWS behavior separate:

- **Local development:** add `deploy/compose.local.yaml`, which starts `moto` plus `s3-init`, publishes PostgreSQL and moto on `127.0.0.1`, and points `web` at the local S3 endpoint. Configuration comes from `deploy/.env`.
- **AWS deployment:** add `deploy/compose.aws.yaml`, which configures `awslogs`; `web` uses the private S3 bucket through the EC2 instance role and actual runtime values are provided by `/opt/admosa/config.env` and SSM. `deploy/.env` is not deployed or used on the host.

Validate either composition from the repository root:

```bash
docker compose --env-file deploy/.env \
  -f deploy/compose.yaml -f deploy/compose.local.yaml config

docker compose --env-file deploy/.env \
  -f deploy/compose.yaml -f deploy/compose.aws.yaml config
```

## AWS deployment

Deployment is documented end-to-end in [docs/operations.md](docs/operations.md):

1. Apply `infrastructure/bootstrap` to create the encrypted, versioned Terraform state bucket and DynamoDB lock table.
2. Configure DNS (or set `use_sslip_domain = true` for a temporary `sslip.io` hostname), then apply `infrastructure/environments/demo` (`us-east-2`, Terraform `1.9.8`, AWS provider `5.82.2`).
3. Create the four SSM SecureString parameters under `/admosa/demo/`.
4. Configure GitHub repository/environment variables and enable the `main` branch deployment.
5. Merge to `main`; the pipeline runs checks, builds and pushes an immutable SHA image, sends a deployment command through SSM, runs pre-deployment backup, migrations, `seed_demo`, health checks, and the public smoke test.

After deployment, verify with:

```bash
scripts/smoke-test.sh https://<your-domain>
```

Then execute the manual role-based checklist in [docs/smoke-test-checklist.md](docs/smoke-test-checklist.md).

## Verification status

Verification completed for the deployed demo (`us-east-2`, `https://13-185-243-149.sslip.io`):

- `pytest -q`: **85 passed** (PostgreSQL 16 + `moto` S3; authorization, authentication, file validation/access, audit immutability, user/area administration, and seed tests)
- `ruff format --check application`, `ruff check application`, `bandit` (application code, tests excluded), `pip-audit --local`, `shellcheck -x scripts/*.sh`, `actionlint`, Terraform `fmt`/`init -backend=false`/`validate`, Compose config parsing, and Caddy validation passed; Caddy reports the documented advisory warning for the explicit `X-Forwarded-For` overwrite
- Docker image build and local Compose runtime passed; Trivy reported no fixable HIGH/CRITICAL CVEs for `python:3.12.16-slim-bookworm`
- GitHub Actions CI/CD and the full deployment succeeded on commit `db7be96` (run `52206766368`): checks, immutable ECR image push, S3 deployment-asset upload, OIDC role assumption, SSM rollout, and public smoke test
- Public HTTPS verification passed: valid Let's Encrypt certificate through March 28, 2027, HTTP→HTTPS redirect, security headers, HSTS `max-age=3600`, and healthy database/web/proxy containers
- Authenticated login checks passed for the administrator and standard demo accounts using the rotated credentials stored in SSM; the automated suite covers wrong-password, CSRF, and authorization behavior
- Operational checks passed: CloudWatch log streams receive web/proxy events, all four CloudWatch alarms are `OK`, the latest S3 backup is present, and `restore-db.sh` restored that backup into a disposable database (`5` users, `3` areas) without touching the active database
- Local UI screenshot smoke with Chromium verified login, upload validation, role-scoped listings, delete modal, audit, and users/areas screens
- PDF rendering of the three manuals was regenerated under `deliverables/` after the deployment documentation update
- The full manual role checklist in [docs/smoke-test-checklist.md](docs/smoke-test-checklist.md) remains available for ongoing acceptance and release-to-release verification; public-environment screenshots were not recaptured

## Documentation

- [docs/operations.md](docs/operations.md) — AWS provisioning, DNS/TLS, secrets, deployment, backup/restore, rollback, monitoring, HSTS enablement, troubleshooting
- [docs/smoke-test-checklist.md](docs/smoke-test-checklist.md) — role-based post-deploy verification checklist
- [docs/technical-manual.md](docs/technical-manual.md) — architecture, diagrams, data model, permission model, threat model, ADRs, environment, cost assumptions, evolution
- [docs/user-manual.md](docs/user-manual.md) — evaluator and role-based usage instructions with screenshots captured from the local synthetic demo
- [docs/coordination-plan.md](docs/coordination-plan.md) — work plan, contribution guide, test strategy, onboarding guide
- [deliverables/](deliverables/) — rendered PDFs of the technical manual, user manual, and coordination plan, plus the local-demo screenshots under [docs/screenshots/](docs/screenshots/)
- `admosa-project-documents/` — source requirements, architecture proposal, ADR log (ADR-001 through ADR-015), and application specification

## Demo assumptions and limitations

- Single EC2 host, single-AZ VPC, and PostgreSQL container on the same host; no high availability or horizontal scaling.
- Daily logical database backup target is 24-hour RPO; backups are retained 30 days. EBS persistence is not a backup.
- No automatic file/audit purge or S3 object deletion; logical deletion and audit rows are retained indefinitely for the demo.
- No malware scanning pipeline; file-type and content-signature validation only.
- Caddy uses automatic HTTPS; a purchased domain is preferred. `sslip.io` is an explicitly temporary fallback enabled with `use_sslip_domain = true`, which derives the hostname from the Elastic IP in one Terraform apply.
- HSTS stays disabled in Terraform templates until HTTPS/certificate issuance is externally verified, then can be enabled through host configuration; the verified demo host is enabled at `max-age=3600`.
- CloudWatch alarms have no notification actions unless `alarm_actions` is supplied with an SNS topic ARN.
- CI/CD workflows execute on `main` and were verified end-to-end against GitHub Actions, ECR, and the AWS demo account.
- The three manuals are delivered as Markdown and rendered PDFs in `deliverables/`; screenshots were captured from the local synthetic demo, not a public deployment. Refresh public-environment screenshots if desired; the temporary Playwright/Chromium render tooling is not a project dependency.
