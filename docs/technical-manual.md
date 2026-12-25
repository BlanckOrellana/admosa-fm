# ADMOSA Technical Manual

This manual describes the implemented architecture, data model, authorization model, security controls, decisions, operating assumptions, and evolution path for the ADMOSA secure file-management platform. It reflects the code in this repository; it does not claim that AWS resources or a public environment have been provisioned.

## 1. Scope, assumptions, and source documents

- System: single-tenant demonstration web application for role- and area-scoped file management.
- Runtime: Django 5.2.20 on Python 3.12.11, PostgreSQL 16.4, Caddy 2.8.4, Docker Compose 2.29.7 runtime image, Terraform 1.9.8 / AWS provider 5.82.2 for `eu-west-1`.
- Source requirements: [requirements](../admosa-project-documents/01-requirements.md), [architecture proposal](../admosa-project-documents/03-architecture-proposal.md), [ADR log](../admosa-project-documents/04-architecture-decision-log.md), and [application specification](../admosa-project-documents/05-application-specification.md).
- Operating procedures: [operations runbook](operations.md). Role-based acceptance steps: [smoke-test checklist](smoke-test-checklist.md).

Assumptions confirmed in the implementation:

| Topic | Implemented choice |
|---|---|
| Allowed file types | PDF (`application/pdf`), PNG (`image/png`), JPEG (`image/jpeg`), 1 byte–20 MiB |
| Area deactivation | Blocked while any active user or area manager has that home area |
| Audit visibility | Administrator sees all events, including system events with no actor; manager sees own events plus actors whose area-at-event snapshot is in a currently managed area; no screen access for standard users or area managers |
| Audit retention | Application rows are retained indefinitely in the demo; CloudWatch logs retain 30 days; backup objects expire after 30 days |
| Deleted file objects | Logically deleted in PostgreSQL; S3 object versions remain for the demo; no purge job is included |
| Hostname | Real domain preferred; temporary `sslip.io` fallback documented in the runbook |
| DNS / TLS | Operator creates an A record to the Elastic IP; Caddy obtains Let's Encrypt certificates |
| Secrets | Four SSM SecureString parameters fetched by the EC2 role at deployment time |
| Demo data | Seeded users and areas are fictitious; see [README](../README.md#demo-data) |

## 2. Technology choices

| Layer | Implementation | Rationale |
|---|---|---|
| Web/backend | Django 5.2.20, server-rendered templates + HTMX + Bootstrap | Integrated auth, sessions, CSRF, ORM, migrations, forms; no separate SPA build/runtime needed for CRUD-style screens |
| Database | PostgreSQL 16.4 container, EBS-backed volume | Relational constraints, transactions, indexes, audit trigger, straightforward path to RDS |
| Object storage | Private versioned S3 bucket, server-side encrypted | Durable byte storage independent of container filesystem; no public or presigned URLs |
| WSGI server | Gunicorn 27.0.1, 3 workers, 2 threads | Bounded worker model behind Caddy; non-root read-only container |
| Static files | WhiteNoise 6.12.0 compressed static storage | Serves collected static assets from the application without a separate CDN tier |
| Reverse proxy/TLS | Caddy 2.8.4 | Automatic HTTPS, HTTP→HTTPS redirect, header normalization, request-size cap |
| Login throttling | django-axes 9.1.1 on database-backed cache/session model | Per normalized email + client IP lockout, 5 failures / 15-minute cooloff, HTTP 429 |
| AWS client | boto3 1.45.8 | Private S3 operations with instance role credentials |
| Infrastructure | Terraform with `hashicorp/aws` 5.82.2 | Reproducible VPC, EC2, EIP, S3, ECR, IAM, OIDC, CloudWatch, SSM |
| Containers | Docker image Python 3.12.11, UID 10001; Compose | Reproducible packaging and single-host orchestration |
| CI/CD | GitHub Actions, OIDC, ECR, S3, SSM | No static cloud keys; main-only deployment after checks/tests/build/scan |

## 3. Architecture diagrams

### 3.1 System context

```mermaid
flowchart LR
    U[Standard users / area managers]:::person
    M[Managers]:::person
    A[Administrators]:::person
    S[ADMOSA web platform<br/>Django + Caddy on EC2]:::system
    LE[Let's Encrypt]:::external
    S3[Amazon S3<br/>private files, backups, deployment assets]:::external
    CW[CloudWatch logs, metrics, alarms]:::external
    SSM[AWS Systems Manager / SSM Parameter Store]:::external
    GH[GitHub Actions + ECR]:::external

    U -->|HTTPS| S
    M -->|HTTPS| S
    A -->|HTTPS| S
    S -->|ACME challenge| LE
    S -->|private HTTPS API| S3
    S -->|logs, metrics| CW
    S -->|managed instance, secret retrieval| SSM
    GH -->|immutable image + deployment command| SSM
    GH -->|push image / upload deployment assets| S3
    GH -.->|ECR image pull by instance role| S

    classDef person fill:#e8f1ff,stroke:#3178c6
    classDef system fill:#e7f7ec,stroke:#2f9e44
    classDef external fill:#f5f5f5,stroke:#777
```

### 3.2 Container view

```mermaid
flowchart TB
    B[Browser<br/>HTTPS session cookie + CSRF token]
    subgraph HOST[Single EC2 host - Docker Compose]
        P[proxy<br/>Caddy 2.8.4<br/>ports 80/443]
        W[web<br/>Django + Gunicorn + WhiteNoise<br/>UID 10001, internal:8000]
        D[db<br/>PostgreSQL 16.4<br/>internal:5432]
        V[(EBS-backed Docker volume<br/>PostgreSQL data)]
        CA[CloudWatch Agent<br/>host metrics + logs]
    end
    S3[(Private S3 bucket)]
    CW[(CloudWatch)]

    B -->|HTTP/HTTPS| P
    P -->|HTTP + X-Forwarded-*| W
    W -->|SQL| D
    D --- V
    W -->|HTTPS, instance role| S3
    W -->|JSON logs| P
    P -->|JSON access/TLS logs| CW
    W -->|JSON logs via awslogs| CW
    CA -->|metric namespace ADMOSA/admosa-demo + logs| CW
```

Containers use a private Compose network. Only `proxy` publishes ports; `web` and `db` are not reachable from the internet. The `web` root filesystem is read-only with `/tmp` tmpfs; its healthcheck sends the configured production `Host` and `X-Forwarded-Proto: https` through Caddy-aware Django settings.

### 3.3 Backend components

```mermaid
flowchart LR
    MW[core.middleware<br/>RequestIDMiddleware, ActiveUserMiddleware,<br/>SecurityHeadersMiddleware]
    AUTHN[accounts<br/>login/logout views, auth service,<br/>Axes throttle, User model]
    AUTHZ[core.authorization<br/>AuthorizationService<br/>central policy layer]
    FILES[documents<br/>views, forms, FileService,<br/>StorageService]
    ORG[organization<br/>Area, ManagerArea,<br/>admin views/forms/services]
    USERS[accounts admin<br/>UserAdministrationService,<br/>views/forms]
    AUDIT[audit<br/>AuditService + AuditEvent,<br/>read-only views]
    DB[(PostgreSQL)]
    ST[(S3)]

    MW --> AUTHN
    MW --> FILES
    MW --> ORG
    MW --> USERS
    MW --> AUDIT
    AUTHN --> AUTHZ
    AUTHN --> AUDIT
    FILES --> AUTHZ
    FILES --> AUDIT
    FILES --> ST
    ORG --> AUTHZ
    USERS --> AUTHZ
    AUDIT --> AUTHZ
    AUTHN --> DB
    FILES --> DB
    ORG --> DB
    USERS --> DB
    AUDIT --> DB
```

Responsibilities:

- `core`: authorization policy, request IDs, JSON logging, security headers, health endpoint (`/healthz`), active-user enforcement, demo seed command.
- `accounts`: custom email user model, Argon2id authentication, login/logout, administrator user-management views/services.
- `organization`: `Area` and `ManagerArea` models plus area administration, including the active-assignment deactivation guard.
- `documents`: `FileRecord` metadata, upload validation, S3 adapter, search/pagination, authenticated streaming download, logical deletion.
- `audit`: append-only `AuditEvent` model/service and role-scoped filtering/pagination; model guards plus PostgreSQL trigger protect against updates/deletes.

### 3.4 Deployment

```mermaid
flowchart TB
    subgraph AWS[AWS account - eu-west-1]
        GH[GitHub Actions<br/>OIDC assumed deploy role]
        ECR[ECR repository<br/>immutable SHA image tags]
        subgraph VPC[VPC + public subnet]
            SG[Security Group<br/>inbound 80/443 only]
            EC2[Ubuntu 24.04 EC2 + EIP<br/>SSM Agent, CloudWatch Agent,<br/>Docker Compose, daily backup cron]
            subgraph COMPOSE[Docker Compose]
                C[Caddy proxy]
                APP[Django web]
                PG[(PostgreSQL)]
            end
            EC2 --- COMPOSE
        end
        S3[Private S3 bucket<br/>objects/, database-backups/, deployment/]
        SSM[SSM Parameter Store<br/>four SecureString values]
        CW[CloudWatch log groups + alarms]
        IAM[EC2 instance role<br/>S3, SSM, ECR pull, CloudWatch, multipart backup]
        OIDC[GitHub OIDC provider]
    end


    GH -->|push immutable image| ECR
    GH -->|upload deployment assets| S3
    GH -->|SendCommand to instance| SSM
    GH -->|assume role| OIDC
    APP -->|pull image| ECR
    APP -->|read secrets| SSM
    APP -->|objects/backups/deployment| S3
    APP -->|logs/metrics| CW
    EC2 --- IAM
    SG --- EC2
    GH -->|public HTTPS smoke test| EC2
```

The VPC has one public subnet, an internet gateway, and an S3 gateway endpoint. The EC2 host has an Elastic IP and no inbound SSH/database/application ports. GitHub assumes a deployment role via OIDC and sends `/opt/admosa/deploy/scripts/deploy.sh <sha>` through SSM; deployment pulls the immutable image, backs up the database, runs migrations and `seed_demo`, then starts/checks Compose.

### 3.5 Login sequence

```mermaid
sequenceDiagram
    actor User
    participant Proxy as Caddy
    participant View as accounts.login_view
    participant Axes as django-axes
    participant Auth as Authenticate service
    participant DB as PostgreSQL
    participant Audit as AuditService
    participant Session as Django session

    User->>Proxy: GET /accounts/login/
    Proxy->>View: forward request
    View-->>User: login form + CSRF cookie
    User->>Proxy: POST email/password/CSRF
    Proxy->>View: forwarded POST
    View->>Axes: check failure lockout for email + client IP
    alt Locked out
        Axes-->>View: lockout
        View-->>User: HTTP 429 + Retry-After
    else Allowed
        View->>Auth: validate email/password against active user
        Auth->>DB: fetch normalized email + Argon2id verify
        alt Invalid credentials or inactive user
            Auth-->>View: failure
            View->>Audit: LOGIN_FAILURE (no actor if unknown, safe metadata)
            View-->>User: generic invalid-credentials error
        else Valid
            Auth-->>View: user
            View->>Session: cycle session key, log in, set auth session
            View->>Audit: LOGIN_SUCCESS with actor/area snapshot
            View-->>User: 302 /files/
        end
    end
```

Passwords, session IDs, and cookie values are never logged or audited. Failed-login audit events omit the attempted password and do not reveal whether the email exists.

### 3.6 File download sequence

```mermaid
sequenceDiagram
    actor User
    participant Proxy as Caddy
    participant View as documents.file_download
    participant Authz as AuthorizationService
    participant DB as PostgreSQL
    participant Storage as StorageService (boto3)
    participant S3 as Private S3 bucket
    participant Audit as AuditService

    User->>Proxy: GET /files/{uuid}/download/
    Proxy->>View: forward request with session
    View->>Authz: can_download_file(current_user, file_record)
    Authz->>DB: reload active user + active non-deleted file
    alt Not allowed or file missing/deleted
        Authz-->>View: False
        View->>Audit: DENIED_FILE_DOWNLOAD when a concrete file exists
        View-->>User: generic 404
    else Allowed
        Authz-->>View: True
        View->>Storage: get_object(s3_object_key) via instance role
        Storage->>S3: GetObject (private HTTPS)
        S3-->>Storage: streaming body + metadata
        Storage-->>View: streaming response
        View->>Audit: FILE_DOWNLOAD with actor + file snapshot
        View-->>User: streamed attachment, nosniff, no-store, no S3 URL
    end
```

## 4. Data model

```mermaid
erDiagram
    AREA {
        bigint id PK
        varchar name UK
        bool is_active
        datetime created_at
        datetime updated_at
    }
    USER {
        bigint id PK
        varchar email UK
        varchar role
        bigint area_id FK "nullable; required for STANDARD_USER/AREA_MANAGER"
        bool is_active
        datetime date_joined
    }
    MANAGER_AREA {
        bigint id PK
        bigint manager_id FK
        bigint area_id FK
        datetime created_at
    }
    FILE_RECORD {
        uuid id PK
        bigint owner_id FK
        bigint area_at_upload_id FK "nullable for manager/admin uploads"
        varchar original_filename
        varchar s3_object_key UK
        varchar content_type
        bigint size_bytes
        datetime uploaded_at
        datetime deleted_at "nullable"
        bigint deleted_by_id FK "nullable"
    }
    AUDIT_EVENT {
        bigint id PK
        datetime occurred_at
        varchar action_type
        varchar outcome
        varchar reason_code
        bigint actor_user_id FK "nullable"
        varchar actor_email_snapshot
        bigint actor_area_id_snapshot
        varchar actor_area_name_snapshot
        uuid target_file_id
        varchar file_name_snapshot
        inet source_ip
        uuid request_id
        text user_agent
    }
    DJANGO_SESSION {
        varchar session_key PK
        text session_data
        datetime expire_date
    }

    AREA ||--o{ USER : "home area"
    AREA ||--o{ MANAGER_AREA : "assigned to"
    USER ||--o{ MANAGER_AREA : "manages"
    USER ||--o{ FILE_RECORD : owns
    AREA ||--o{ FILE_RECORD : "area at upload"
    USER ||--o{ AUDIT_EVENT : actor
```

Key constraints and invariants:

- Email is unique case-insensitively and stored normalized (trimmed/lowercase).
- Standard users and area managers require one active home area; managers and administrators have no home area and managers must have at least one area for normal operational use (validated in application services).
- Active users assigned to an inactive area are rejected; active home-area assignments block area deactivation.
- File rows are keyed by random UUID application IDs; the browser never chooses the S3 key (`objects/YYYY/MM/<file_uuid>` generated by the backend).
- `area_at_upload` is immutable and records the owner's area at upload time; an administrator- or manager-uploaded file has no area. A manager's own upload remains visible/deletable through ownership even without an area.
- Size/content-type/deletion consistency and email/role/area consistency are database check constraints; deletion sets `deleted_at` and `deleted_by` together.
- Audit events are append-only at the ORM/service layer and protected by a PostgreSQL trigger against `UPDATE`/`DELETE`. Snapshots preserve actor email/area and file ID/name after later changes or logical deletion. There are no foreign-key cascades that erase history.

## 5. Authorization and permission model

`core.authorization.AuthorizationService` is the only policy layer. Callers route all list/download/delete/audit/admin decisions through it; templates only hide unavailable controls.

| Action | Standard user | Area manager | Manager | Administrator |
|---|---|---|---|---|
| Upload | Own area active | Own area active (including own and standard-user context) | Any active role; own file has no area | Any; own file has no area |
| View/download | Own files | Own files + standard users' files in own area at upload | Own files + files whose upload area is currently managed | All non-deleted files |
| Delete | Own files | Own files only (not standard users' files) | Own files + files in managed areas (including area managers' files) | All non-deleted files |
| Audit | No access (403) | No access (403) | Own events + events whose actor-area snapshot is in currently managed areas | All events, including system events |
| Manage users/areas | No (403) | No (403) | No (403) | Yes |

Definitions and enforcement details:

- Role and scope are reloaded from PostgreSQL on each protected request (`_current_user`), including active flag and current home area; disabled users are rejected immediately even with an existing session.
- File authorization reloads the file row and excludes logically deleted files (`_current_file`); a missing, deleted, or out-of-scope UUID produces the same generic 404, avoiding existence leakage.
- List/search/count/pagination queries first apply the authorized queryset, then search and paginate.
- Manager visibility uses current `ManagerArea` assignments and the file's immutable upload-time area snapshot.
- Area managers can view/download standard users' files in their home area but can delete only files they own.
- Audit filtering is applied before action-type filtering and pagination.
- Administrator self-protection: cannot change own role or deactivate self; the last active administrator cannot be deactivated or demoted. Service logic validates these in one transaction.
- User management validates fresh areas for standard users/area managers, rejects stale/inactive area assignment, normalizes role-specific fields, and enforces duplicate-email and manager-area requirements.
- Area deactivation checks active standard users and area managers assigned to the area and updates the active flag atomically with validation.

## 6. Upload validation, storage, and deletion

Upload path (`documents.FileService` + `StorageService`):

1. Require an authenticated active user with upload permission.
2. Validate presence, non-empty size, and `<= 20 MiB` before accepting.
3. Sanitize the display filename (strip path components/control characters) while keeping only metadata.
4. Enforce extension allowlist (`.pdf`, `.png`, `.jpg`, `.jpeg`) consistent with declared MIME type and server-side magic-byte signature (`%PDF-`, PNG signature, JPEG SOI/markers); reject mismatches with safe user-facing errors.
5. Derive owner and `area_at_upload` server-side from the current user; clients cannot set them.
6. Generate UUID file ID and opaque S3 object key; upload with SSE (`AES256`) to the private bucket; persist metadata and audit `FILE_UPLOAD`.
7. On storage failure after object creation, the service records a safe failure outcome, avoids exposing keys, and does not silently authorize a broken record (orphan objects are logged without sensitive details).

Download streams S3 object bytes through Django (`StreamingHttpResponse`) after authorization; response headers prevent sniffing/caching and use an attachment disposition. No S3 endpoint, bucket name, object key, or presigned URL is returned to the browser.

Deletion is logical only: sets `deleted_at`/`deleted_by`, records `FILE_DELETE`, and leaves the S3 object and its versions in place. Deleted files disappear from all listings and return generic 404 on direct access. S3 lifecycle rules cover database backups and noncurrent versions; file objects intentionally have no delete lifecycle in the demo.

## 7. Security controls and threat model

| Threat | Impact | Prevention / mitigation | Residual risk and operations |
|---|---|---|---|
| Unauthorized access to another user's files or IDOR via UUID manipulation | Confidentiality breach | Server-side `AuthorizationService` on every request; reload active user/file; generic 404 for nonexistent/deleted/out-of-scope; UUID4 IDs; no direct S3 URLs; audit denied attempts | Privileged DB/EC2 operator can bypass app; restrict SSM/IAM/database access and rotate credentials |
| Session theft or misuse | Account takeover | HTTPS only, Secure/HttpOnly/SameSite=Lax cookies, session rotation at login, 8-hour expiry, CSRF on state changes, immediate deactivation check, logout clears session | Malware/compromised browser; no MFA in demo; use short-lived access and secure operator workstation |
| Brute-force login | Credential compromise / denial of service | Argon2id hashing, generic errors, django-axes 5 failures/15-min lockout per email+IP with Retry-After, failed-login audit | Distributed botnets/IP rotation can bypass per-IP limit; add MFA/WAF/central rate limiting for production |
| Malicious file upload / polyglot | Stored malware, content sniffing, resource exhaustion | Narrow PDF/PNG/JPEG allowlist, extension+declared MIME+magic-byte checks, 20 MiB and proxy size caps, generated storage keys, attachment download + nosniff, no inline rendering | Files may still contain exploits for client PDF/image readers; scan with AV/CDR before opening or add quarantine pipeline |
| Public or unintended S3 access | Data disclosure / deletion | Block Public Access, owner-enforced ACLs, TLS-only bucket policy, explicit IAM actions for instance role and backup role, private deployment assets, no public/presigned URLs; bucket policy denies non-app roles to `objects/*` | Misconfigured future IAM policy or operator credentials; review Terraform/IAM changes and use CloudTrail monitoring |
| Credential/secret leakage | Full compromise of app/DB/AWS | No secrets in Git/Terraform/user data/config.env/Compose; SSM SecureString fetched at deploy via instance role; GitHub OIDC instead of static keys; `# nosec` only for non-deploy DEBUG fallback; log redaction avoids cookies/passwords/keys | Operator SSM/session access and environment process memory; use least privilege, approvals, secret rotation, and avoid dumping env |
| Audit history tampering or loss | Loss of accountability | Append-only service/ORM guards, PostgreSQL trigger blocking UPDATE/DELETE, snapshot fields, restricted audit screen, managed DB backups | DB owner can disable trigger; DB/EC2 compromise is high impact; restrict privileged accounts and monitor schema/trigger changes |
| Exposed database/administrative ports | Direct DB compromise / pivot | Security group inbound only 80/443; DB and web internal-only; no SSH ingress; administration via SSM; EBS volume not public | Misconfigured SG change; enforce Terraform review and no manual SG edits |
| Resource exhaustion / DoS | Outage / cost spike | Caddy request-size limits, 20 MiB upload cap, Gunicorn bounded workers/timeouts, read-only web container, memory limits, CloudWatch alarms, tmpfs 256 MiB | Single host is a SPOF; volumetric DDoS needs CloudFront/WAF/ALB at production scale |
| Backup loss or restore failure | Data loss / extended outage | Daily `pg_dump` to S3 `database-backups/`, 30-day lifecycle, versioning, SSE, restricted bucket policy, documented restore to fresh DB and cutover | Up to 24-hour RPO; EBS not a backup; practice restore drills and monitor backup logs/cron |
| Supply-chain or dependency compromise | Code execution or data theft | Pinned requirements, container digest-like pin for Python image, pip-audit, Bandit, Trivy in CI, immutable ECR SHA tags, dependency updates reviewed | Base image/dependency zero-days between scans; use Dependabot and rebuild cadence |

Health endpoint `/healthz` is unauthenticated, returns only `{"status": "ok|error", "checks": {"database": "ok|error", "storage": "ok|error"}}` with HTTP 200/503, and performs `SELECT 1` plus S3 HeadBucket. It exposes no versions, paths, or credentials.

Security headers: Caddy/Django set CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, cross-origin opener policy, and (when enabled after verification) HSTS. HTTPS redirect is enforced in production; Caddy overwrites forwarded host/proto/for headers so clients cannot spoof the trusted proxy inputs.

## 8. Architecture decision records (summary)

The full context, options, and consequences are in the [ADR log](../admosa-project-documents/04-architecture-decision-log.md). Key decisions:

| ADR | Decision | Main alternatives | Consequences |
|---|---|---|---|
| Modular monolith + Django | One Django project split into `accounts`, `organization`, `documents`, `audit`, `core`; server-rendered templates + HTMX + Bootstrap | Microservices, serverless, SPA/React/FastAPI | Simpler deployment/testing; shared scaling/failure domain; boundary can split later if independent ownership/scaling emerges |
| Database | PostgreSQL container as system of record; migrations in Git; RDS evolution path | MySQL, SQLite, document DB | Strong constraints/transactions for RBAC, files, audit; operator must back up and maintain the container in the demo |
| File storage | Private versioned encrypted S3; backend-generated opaque keys; metadata in PostgreSQL; stream through Django; logical deletion | Local disk/EBS for files, direct S3/presigned URLs, database blobs | Durable bytes and no public URL leakage; extra network hop and app bandwidth; S3 costs/operations; object retention policy needed |
| Session and authentication | Django DB-backed sessions, Argon2id, secure cookies, CSRF, django-axes throttling | JWT/stateless, server-side Redis cache sessions, custom auth | Immediate revocation/deactivation and simple browser auth; DB session lookup per request; distributed throttling not explicit beyond DB/shared cache in production future |
| Authorization | Central `AuthorizationService`, current-state reload on every request, immutable upload-time area snapshots, generic 404 | Role checks in views/templates, permission caching in session, Django groups/permissions alone | Consistent auditable policy and immediate role/area changes; central service becomes a hot path and needs strong tests; caching could be added carefully with invalidation |
| Deployment | Single EC2 + Docker Compose + EIP, Terraform, SSM, GitHub OIDC, immutable ECR SHA tags, pre-deploy backup | ECS/Fargate, Kubernetes, multi-AZ ASG/RDS, static keys/SSH deploy | Low cost and simple operations for demo; single host SPOF and 24h RPO; scales by moving RDS/ALB/ECS and CI image promotion |
| Audit immutability | Append-only model guards + PostgreSQL trigger + snapshots; restricted screen | Application-only logging, mutable table, external WORM storage | Strong in-app protection and readability after changes; privileged DB owner retains override risk; long-term archive/WORM is evolution |

## 9. Operations summary

The complete runbook is [docs/operations.md](operations.md). Key facts:

- **Backup:** EC2 cron runs `backup-db.sh` daily; `pg_dump` custom format is uploaded under `database-backups/`; 30-day lifecycle; manual run available. RPO ≤ 24 hours; EBS volume is not a backup.
- **Restore/cutover:** `restore-db.sh` requires a backup key and fresh lowercase target database, verifies archive, and does not drop/overwrite live DB. Operator verifies, optionally updates `POSTGRES_DB` in non-secret `config.env`, and redeploys; rollback is image-based, not migration reversal.
- **Monitoring:** CloudWatch log groups `/admosa/demo/web`, `/admosa/demo/proxy`, `/admosa/demo/host`, 30-day retention; alarms for instance status, CPU >80%, disk >85%, memory >85%; optional SNS actions; metric namespace `ADMOSA/admosa-demo`.
- **Health:** `/healthz` checks PostgreSQL + S3; Docker web healthcheck uses production Host/HTTPS headers per usual route; Caddy and logs cover TLS/proxy.
- **HSTS:** stays disabled (`DJANGO_SECURE_HSTS_SECONDS=0`) until DNS, certificate, HTTPS, and smoke tests are verified; enable with a conservative max-age then redeploy/verify.
- **Secrets:** four SSM SecureString values; host `config.env` is non-secret and mode 0644; no secret in Terraform state/user data/Git/Compose. SSM access and IAM permissions must be restricted.
- **Rollback:** `rollback.sh` swaps recorded current/previous immutable image tags and runs Compose; migrations are forward-only, so restore/cutover is used when schema compatibility is in doubt.
- **Cost assumptions:** one `t3.small` on-demand, 30 GB gp3, public IPv4, modest S3/CloudWatch/ECR/DynamoDB usage: roughly **$27–40/month** excluding domain, taxes, support, and large data transfer; see runbook for itemization.

## 10. Environment variables

Production Compose requires these (secrets only from SSM at deploy time; host config values in non-secret `/opt/admosa/config.env`):

| Variable | Required | Purpose / example |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.production` |
| `DJANGO_SECRET_KEY` | Yes | Django secret from SSM `django_secret_key`; never commit |
| `DJANGO_ALLOWED_HOSTS` | Yes | Comma-separated public host(s), e.g. `files.example.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Yes | Comma-separated HTTPS origins, e.g. `https://files.example.com` |
| `POSTGRES_DB` | Yes | Database name, e.g. `admosa` |
| `POSTGRES_USER` | Yes | Database user, e.g. `admosa` |
| `POSTGRES_PASSWORD` | Yes | SSM `postgres_password` |
| `POSTGRES_HOST` | Yes | `db` in Compose |
| `POSTGRES_PORT` | Yes | `5432` in Compose |
| `AWS_REGION` | Yes | `eu-west-1` |
| `S3_BUCKET_NAME` | Yes | Private bucket name from Terraform output |
| `S3_ENDPOINT_URL` | No | Blank on AWS; optional S3-compatible endpoint for local use |
| `DEMO_USER_PASSWORD` | Yes (seed) | SSM `demo_user_password`; seed only, no committed default |
| `DEMO_ADMIN_PASSWORD` | Yes (seed) | SSM `demo_admin_password` |
| `DJANGO_SECURE_HSTS_SECONDS` | No (default 0) | Enable only after HTTPS verification |
| `APP_IMAGE` | Yes (Compose) | Immutable ECR image URI/tag; local development example `admosa-web:local` |
| `DOMAIN` | Yes (proxy) | Public hostname used by Caddy for TLS/HTTP redirect |
| `DJANGO_DEBUG` | No | Must be false/unset in production |
| `DJANGO_LOG_LEVEL` | No | Default `INFO`; structured JSON to stdout |
| `POSTGRES_CONN_MAX_AGE` | No | Default `60` seconds |

Local Compose uses [deploy/.env.example](../deploy/.env.example) with placeholder secrets and is not for public deployment. Terraform variables (`domain`, `bucket_name`, `github_repository`, `ssm_parameter_prefix`, optional SNS etc.) are documented in [infrastructure/environments/demo/terraform.tfvars.example](../infrastructure/environments/demo/terraform.tfvars.example) and the operations runbook.

## 11. Installation and deployment

Local test setup and development server instructions are in [README](../README.md#local-setup). Summary:

1. Install Python 3.12.11-compatible environment and PostgreSQL 16; `pip install -r application/requirements-dev.txt`; set PostgreSQL env vars and `DJANGO_SETTINGS_MODULE=config.settings.test`; from `application/`, run `pytest -q`.
2. Build image with `docker build -f application/Dockerfile -t admosa-web:local .`; Compose templates in `deploy/`; local env via `deploy/.env` (never commit).
3. AWS: bootstrap remote state (Terraform 1.9.8), configure DNS A record, apply `infrastructure/environments/demo`, create the four SSM SecureString values, configure GitHub OIDC/environment variables, merge to `main`; pipeline builds/scans/pushes immutable image, deploys via SSM with pre-deployment backup and migrations/seed, and runs smoke test.
4. Keep public test environment available through evaluation; do not run `terraform destroy` until explicitly authorized. No public environment or AWS deployment has been verified from this workspace.

## 12. Evolution scenarios

1. **10× users and 1 TB stored files:** Move PostgreSQL to Amazon RDS (Multi-AZ, automated backups/PITR) and run multiple application instances behind an ALB or ECS service; store sessions in a shared backend (Redis/ElastiCache); move static assets to CloudFront/S3; add async processing (SQS/Celery) for AV scanning, metadata extraction, purge, and audit export; use S3 lifecycle/Intelligent-Tiering and multipart uploads; partition/hot-index audit tables while keeping append-only semantics and archival to S3 Object Lock; add centralized metrics/tracing (CloudWatch/OpenTelemetry) and WAF/rate limiting. The authorization service and upload-time area snapshot remain the invariant domain model; module boundaries let read-heavy listing or audit reporting scale separately.
2. **Microsoft Entra ID corporate login:** Replace password login with OAuth 2.0/OIDC authorization-code + PKCE (e.g. `mozilla-django-oidc` or a maintained equivalent), map Entra groups/claims to `Role` and areas through an explicit provisioning/sync process or administrator-approved mapping, keep local Django users for service demo accounts only if required, enforce MFA/conditional access at the IdP, and remove local password storage for federated users. Keep `AuthorizationService` as the application policy layer; sessions remain server-side, and immediate deactivation comes from the IdP plus local user active checks. Audit both IdP authentication events and application events, retaining snapshots and avoiding token storage in logs.
3. **Retention and automatic purge of logically deleted files:** Define per-area/global retention policy, retention start at `deleted_at`, legal hold/exception workflow, and approved actor/audit trail. Add a scheduled worker/Step Functions/Lambda job that queries expired logically deleted records, deletes/versions S3 objects idempotently with least-privilege IAM, marks purged state or removes metadata under an approved retention record, and writes purge audit events. Preserve audit history and file snapshots; coordinate backup retention so old backups do not outlive policy unexpectedly; add dry-run/reporting, metrics/alarms, and tests for partial failures. The current demo preserves S3 objects and has no purge workflow.

## 13. Verification status and limitations

- Automated checks verified locally (see README for up-to-date counts): PostgreSQL integration tests with mocked S3 (`moto`), authorization/role matrix, upload validation/20 MiB limit, streaming downloads without S3 URLs, logical delete, disabled-user/session behavior, audit immutability/filter/pagination, administrator/area rules, seed idempotence; Ruff, Bandit, pip-audit local, ShellCheck, actionlint, Caddy config validation, Compose config parsing, and Terraform `init -backend=false`/`validate` for bootstrap and demo.
- Screenshots in `docs/screenshots/` and the three PDFs in `deliverables/` were generated from the local application with synthetic demo data using a temporary Chromium/Playwright render pipeline; that tooling is not a project dependency. The public environment must refresh screenshots if required after deployment.
- Not tested locally because unavailable here: Docker image build/container runtime, real Compose startup, Terraform plan/apply, AWS provisioning, ACME issuance, public HTTPS smoke test, GitHub Actions execution, SSM deployment, CloudWatch Agent/alarms live, and a real restore drill. No public environment URL exists from this workspace.
- No environment has been provisioned and no real secrets or evaluation data exist in the repository. Any public deployment requires operator review of Terraform plans, DNS, SSM secrets, GitHub environment protections, and the manual [smoke-test checklist](smoke-test-checklist.md).
