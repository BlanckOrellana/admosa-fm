# ADMOSA Secure File Management Platform

## Architecture Decision Log (ADR)

**Purpose:** Record the architectural decisions, alternatives,
rationale, consequences, and review triggers for the demonstration
platform.\
**Status convention:** Proposed decisions are the implementation
baseline until validated during implementation. Update the status and
rationale when an implementation change is approved.

------------------------------------------------------------------------

## ADR-001 --- Use a modular monolith rather than microservices

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The project is a short technical evaluation with a limited and
well-defined domain: users, roles, areas, files, and audit history. It
must be deployed reproducibly and be accessible through a public test
environment. The evaluation values architectural judgment and explicitly
cautions against both underengineering and overengineering.

### Options evaluated

1.  Modular monolith.
2.  Microservices separated by identity, file management, audit, and
    administration.
3.  Serverless functions for individual operations.

### Decision

Use one Django application organized into domain modules (`accounts`,
`organization`, `documents`, `audit`, and `core`). Deploy it as one
application container.

### Rationale

-   The domain is cohesive and has strong transactional relationships.
-   A single deployment reduces operational and networking complexity.
-   Django provides integrated authentication, sessions, ORM, forms, and
    migrations.
-   Module boundaries preserve maintainability without
    distributed-system overhead.
-   The design can be split later if scaling or independent deployment
    needs justify it.

### Consequences

Positive: - Simple local development and Docker Compose. - Easier
debugging and end-to-end testing. - Fewer network boundaries and
secrets. - Faster implementation.

Negative: - Application modules share one deployment and runtime. -
Scaling individual modules independently is not possible. - A defect or
resource-heavy operation can affect the whole application.

### Review triggers

Reconsider if different domains require independent release cycles,
separate scaling profiles, or independent ownership by different teams.

------------------------------------------------------------------------

## ADR-002 --- Use Python and Django for the backend and application authentication

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The application requires email/password authentication, secure password
storage, session management, user administration, relational
persistence, migrations, forms, and custom role/area authorization. The
implementation should avoid unnecessary backend complexity.

### Options evaluated

1.  Python + Django.
2.  Python + FastAPI with separately selected ORM, migration, session,
    and authentication packages.
3.  Python + Flask with manually assembled extensions.
4.  Java + Spring Boot / Spring Security.

### Decision

Use Python and Django. Use Django's built-in authentication, password
hashing, database-backed sessions, CSRF middleware, ORM, and migrations.
Create a custom user model before the first migration. Implement
business-specific RBAC in a separate authorization service.

### Rationale

Django reduces integration work by providing the majority of common
web-application infrastructure. FastAPI is excellent for API-first
systems but would require more component selection for this
server-rendered application. Flask provides less integrated
functionality. Spring Boot is capable and robust but introduces more
framework and implementation structure than this demo needs.

### Consequences

Positive: - Authentication and session handling are framework
capabilities, not custom code. - Fewer libraries and moving parts. -
Fast CRUD and administration development. - Good fit for PostgreSQL and
server-rendered templates.

Negative: - The team must understand Django conventions and security
configuration. - Django's built-in groups/permissions do not implement
the business area hierarchy automatically. - Django core does not
provide complete login throttling; add and configure a suitable control.

### Review triggers

Reconsider if the project becomes a high-throughput API platform,
requires a separate frontend client ecosystem, or the team has a strong
operational reason to standardize on another backend framework.

------------------------------------------------------------------------

## ADR-003 --- Use Django templates with HTMX and Bootstrap instead of a SPA

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The interface consists primarily of login, dashboards, forms, tables,
search, pagination, file operations, and administration screens. A rich
client-side application is not required. The project should avoid a
separate frontend toolchain and Node.js runtime where possible.

### Options evaluated

1.  Django templates + vanilla JavaScript + CSS.
2.  Django templates + HTMX + Bootstrap.
3.  Django REST API + React.
4.  Django REST API + Angular.
5.  FastAPI + separate frontend framework.

### Decision

Use Django server-rendered templates, HTMX for partial-page
interactions, and Bootstrap for responsive styling. Use vanilla
JavaScript only for small interactions not already covered by HTML,
HTMX, or Bootstrap.

### Rationale

HTMX provides request-driven partial updates while leaving rendering and
business behavior on the server. Bootstrap accelerates consistent UI
development. The application does not need complex client-side state
management or a separate SPA deployment.

### Consequences

Positive: - No independent frontend build/deploy pipeline. - No required
Node.js runtime. - Simpler authentication because the browser uses
same-origin Django sessions. - Less API serialization and client-side
state code. - Good fit for CRUD-oriented business screens.

Negative: - Server renders HTML fragments. - Highly interactive
client-side experiences may be less convenient. - UI and backend are
more closely coupled than in a separate SPA.

### Review triggers

Reconsider if the product gains complex client-side workflows, offline
behavior, mobile clients, or multiple independent consumers of a public
API.

------------------------------------------------------------------------

## ADR-004 --- Use PostgreSQL as the relational system of record

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The data model includes users, roles, areas, manager-to-area
assignments, file metadata, and audit events. Relationships and
consistent updates are important. Django has mature PostgreSQL support.

### Options evaluated

1.  PostgreSQL.
2.  MySQL/MariaDB.
3.  SQLite.
4.  NoSQL document database.

### Decision

Use PostgreSQL. Run it in a dedicated Docker Compose container with a
persistent EBS-backed volume for the demo. Use migrations committed to
source control. Consider Amazon RDS PostgreSQL for production evolution.

### Rationale

PostgreSQL provides relational constraints, transactions, indexes, and
mature operational tooling. SQLite is not a suitable target for the
public multi-user deployment. A document database is not a natural fit
for the relational access model.

### Consequences

Positive: - Strong relational modeling. - Transactional updates for
metadata and audit. - Well-supported by Django. - Straightforward
evolution to RDS.

Negative: - The demo operator is responsible for database container
maintenance and backups. - Database and application share one EC2 host's
compute and failure domain. - A persistent volume is not a backup.

### Review triggers

Move to RDS when managed backups, point-in-time recovery, independent
scaling, multi-AZ availability, or reduced database operational burden
justify the cost.

------------------------------------------------------------------------

## ADR-005 --- Store file bytes in a private S3 bucket

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The requirements specify controlled file storage, no physical paths or
direct URLs exposed to the client, and application-mediated downloads.
Files should not be tied to the lifecycle or disk capacity of the
application container.

### Options evaluated

1.  Store files on EC2 local/EBS filesystem.
2.  Store file bytes in Amazon S3.
3.  Use a managed network file system.

### Decision

Store file bytes in Amazon S3. Store metadata and authorization
attributes in PostgreSQL. Use an opaque S3 object key generated by the
backend. Keep the bucket private and block all public access. The Django
backend accesses S3 through `boto3` using the EC2 instance role.

### Rationale

S3 provides durable object storage, independent capacity, IAM-based
access, and a natural growth path to large storage volumes. It avoids
tying user files to a single EC2 disk. It also supports a clear
separation between metadata/authorization and file content.

### Consequences

Positive: - File storage is decoupled from compute. - Capacity can grow
independently. - IAM can narrowly authorize the application. - Future
retention, versioning, and lifecycle features are possible.

Negative: - S3 integration and error handling are required. - Database
and S3 writes cannot be committed in one atomic transaction. - Requests
incur AWS storage/API/data-transfer costs. - Backend streaming consumes
application network and some compute resources.

### Security requirements

-   Block Public Access.
-   Encrypt objects.
-   Require TLS.
-   Scope IAM permissions to the bucket/prefix.
-   Do not return presigned URLs or direct object URLs to the browser.
-   Never trust client-supplied object keys.

### Review triggers

Revisit download architecture if throughput or geographic distribution
requires a CDN or direct transfer optimization. Any alternative must
preserve the specification's authorization and no-direct-URL
requirements or be explicitly approved as a changed requirement.

------------------------------------------------------------------------

## ADR-006 --- Use database-backed Django sessions, not JWT as the primary browser session

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation requires session invalidation on logout and user
deactivation. It also requires role, area, and managed-area changes to
take effect on the next action without requiring a new login. The
browser and Django application can be hosted on the same origin.

### Options evaluated

1.  Django database-backed sessions with secure cookies.
2.  JWT access/refresh tokens.
3.  External identity/session provider.
4.  Server-side sessions in a separate cache.

### Decision

Use Django's server-side database-backed session framework. Store only
the session identifier in a Secure, HttpOnly cookie with an appropriate
SameSite setting. Rotate the session on login and destroy it on logout.
Check current active status and authorization from the database on every
protected request.

### Rationale

Server-side sessions are straightforward for a same-origin
server-rendered application. They are easy to invalidate and avoid stale
role/area claims embedded in long-lived tokens. Django supplies the
session framework.

### Consequences

Positive: - Straightforward logout and session invalidation. - Current
authorization can be evaluated on each request. - No browser token
storage or refresh-token implementation. - Same-origin CSRF controls are
well understood.

Negative: - Session storage is a database dependency. - A future
multi-instance deployment must use shared session storage. - Per-request
account/permission checks add database reads; optimize only after
measuring.

### Security notes

Use CSRF middleware, HTTPS-only cookies, Secure, HttpOnly, SameSite,
sensible expiry, and login throttling. Checking `is_active` on every
protected request is mandatory. Optional session-row cleanup is
additional hygiene, not the security boundary.

### Review triggers

Reconsider the session storage topology when moving to multiple
application instances or integrating corporate SSO. Do not switch to JWT
solely for fashion or perceived modernity.

------------------------------------------------------------------------

## ADR-007 --- Implement centralized application RBAC with area-aware policy checks

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The role matrix has nuanced rules that combine role, file ownership,
area-at-upload, and a manager's many-to-many area assignments. The
frontend must not be trusted. Permission changes must apply on the next
action.

### Options evaluated

1.  Role checks scattered through views and templates.
2.  Django Groups/Permissions alone.
3.  Centralized application authorization service with explicit
    policies.
4.  External policy engine.

### Decision

Implement a centralized authorization service/policy module. It
evaluates current user and file state from PostgreSQL and is called by
every protected view/service operation. Use Django's built-in
permissions only for coarse framework/admin capabilities where useful.

### Rationale

The business policy is more specific than generic role-based
permissions. Centralization prevents inconsistent checks and makes the
policy unit-testable. An external policy engine would be unnecessary for
four fixed roles and this demo's scope.

### Consequences

Positive: - One auditable place for access rules. - Easier unit and
integration testing. - UI visibility can reuse policy results without
becoming the security boundary. - New roles can be introduced with fewer
scattered changes.

Negative: - The authorization service must be carefully designed and
kept current. - Query scoping and object-level checks both need
attention. - Incorrect central logic can affect many operations, so
tests are critical.

### Required policy specifics

-   Standard user: own files only.
-   Area manager: own files plus standard-user files in own area; delete
    own files only.
-   Manager: own files plus files in managed areas, including area
    managers; view/download/delete within scope.
-   Administrator: all files.
-   Manager audit: own and users in managed areas.
-   Administrator audit: all.
-   Disabled user: no protected access.
-   File area: immutable area at upload time.

### Review triggers

Revisit if authorization becomes attribute-rich, policy changes
frequently by tenant/customer, or an external policy engine becomes
operationally justified.

------------------------------------------------------------------------

## ADR-008 --- Use logical deletion and preserve file/audit metadata

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation explicitly requires logical deletion: a file becomes
unavailable, but its record and information about who deleted it and
when must remain. Audit history must remain readable after related users
or files change or are deleted.

### Options evaluated

1.  Physically delete S3 object and database row.
2.  Soft-delete database metadata and retain S3 object.
3.  Move objects to a separate archive bucket immediately.

### Decision

Use soft deletion in PostgreSQL (`deleted_at`, `deleted_by`) and retain
the S3 object in the demo. Exclude logically deleted files from all
application lists and downloads. Preserve durable snapshots in audit
records. Do not implement automatic purge in the initial scope.

### Rationale

This directly meets the evaluation requirement and preserves evidence.
It also provides a clean foundation for a future retention period and
purge job.

### Consequences

Positive: - Deleted files cannot be accessed through the application. -
File and audit history remain available. - Future retention/purge can be
added as a separate process.

Negative: - S3 storage continues to be consumed by deleted files. -
Administrative recovery/retention policy must be defined. - Versioning
can increase retained storage further.

### Review triggers

Introduce a purge process when a retention period is defined. Physical
purge must coordinate S3 deletion and database/audit state; S3 lifecycle
rules alone do not know the database's logical deletion status.

------------------------------------------------------------------------

## ADR-009 --- Deploy a single EC2 host with Docker Compose for the demo

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation requires an internet-accessible HTTPS test environment
that remains available during review. The application is small, and the
project is time-bounded. A proportionate deployment is preferred over a
complex production platform.

### Options evaluated

1.  Single EC2 instance with Docker Compose.
2.  ECS Fargate.
3.  EKS/Kubernetes.
4.  App Runner or another managed application platform.
5.  EC2 with multiple application instances and load balancer.

### Decision

Use one Ubuntu EC2 instance running Caddy, Django/Gunicorn, and
PostgreSQL through Docker Compose. Only Caddy publishes ports 80 and
443. Keep database and application ports internal to Docker networking.
Use SSM for administration; do not expose SSH.

### Rationale

This is simple, transparent, inexpensive relative to multi-service
options, and easy to explain. Docker Compose satisfies containerization
and reproducibility requirements. Terraform can recreate the AWS host
and dependencies.

### Consequences

Positive: - Few AWS resources. - Simple deployment and
troubleshooting. - Low operational complexity. - Easy to demonstrate
networking and least privilege.

Negative: - Single point of failure. - App and database share compute
and host failure domain. - No horizontal scaling. - Host patching, disk,
database backups, and container health are operator responsibilities.

### Network controls

-   Public subnet and Internet Gateway.
-   Inbound TCP 443 and TCP 80 only.
-   No public TCP 22, 5432, or application port.
-   SSM Session Manager for administrative access.
-   S3 Gateway VPC Endpoint for S3 traffic.
-   Caddy handles HTTPS and forwards to Django on the private Docker
    network.

### Review triggers

Move to ALB + ECS/Fargate and RDS when availability, scaling,
operational isolation, or production requirements justify the additional
services.

------------------------------------------------------------------------

## ADR-010 --- Use Terraform for AWS infrastructure and remote state

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation requires a reproducible environment and expects
infrastructure and deployment decisions to be documented. Manual
console-only provisioning would be difficult to recreate and review.

### Options evaluated

1.  Manual AWS Console provisioning.
2.  AWS CloudFormation/CDK.
3.  Terraform.
4.  Configuration-management scripts alone.

### Decision

Use Terraform with pinned provider/tool versions and an S3 remote backend
with encryption, versioning, and DynamoDB state locking. Bootstrap the
state bucket and lock table separately. Organize code into a small number
of meaningful modules.

### Rationale

Terraform is explicit, reviewable, repeatable, and aligns with the
candidate's desired implementation approach. It allows infrastructure
changes to be reviewed through plan output and version control.

### Consequences

Positive: - Reproducible infrastructure. - Reviewable changes. - Clear
resource dependencies and outputs. - Easier teardown/recreation when
appropriate.

Negative: - State is sensitive and requires access controls and
backup/versioning. - Bootstrap and backend configuration require care. -
Terraform does not deploy application code by itself.

### Security notes

Do not commit state, plan files, credentials, or populated secrets. Use
an appropriate AWS identity locally and OIDC from GitHub Actions.
Restrict the deployment role.

### Review triggers

Reconsider module boundaries as the infrastructure grows. Do not
over-modularize a small demo.

------------------------------------------------------------------------

## ADR-011 --- Use GitHub Actions, OIDC, ECR, and SSM for CI/CD

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation requires a pipeline that compiles, runs static analysis
and tests, and deploys automatically to the test environment only if all
checks pass. It also expects a containerized application.

### Options evaluated

1.  Manual SSH deployment.
2.  GitHub Actions with stored AWS access keys.
3.  GitHub Actions with OIDC, ECR, and SSM.
4.  Self-hosted CI runner on EC2.

### Decision

Use GitHub Actions. Run checks on pull requests. After merge to the
protected main branch and successful checks, build and tag the
application image, assume a narrowly scoped AWS role through OIDC, push
to ECR, and invoke SSM to deploy on EC2.

### Rationale

OIDC avoids long-lived AWS keys in GitHub. ECR provides a managed image
registry. SSM avoids opening SSH and provides a controlled way to
execute deployment commands. The workflow is auditable and fits the
single-host architecture.

### Consequences

Positive: - Automated and repeatable deployments. - No SSH ingress. - No
permanent AWS keys in repository secrets. - Versioned images and
rollback reference.

Negative: - Requires OIDC trust configuration and IAM role scoping. -
Deployment commands and host state must be maintained. - A failed
migration or container startup needs a documented recovery path.

### Review triggers

Move to an orchestrator-native deployment strategy if the application
moves to ECS/EKS or multiple hosts.

------------------------------------------------------------------------

## ADR-012 --- Use CloudWatch for demo logs and basic monitoring

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation requires structured logs with request identifiers, health
checks, and operational monitoring. The runtime is hosted on AWS.

### Options evaluated

1.  Local-only Docker logs.
2.  CloudWatch Logs and basic metrics/alarms.
3.  Third-party observability platform.
4.  Full OpenTelemetry collector and distributed tracing stack.

### Decision

Use structured JSON application logs and CloudWatch Logs. Configure log
forwarding from the EC2 host/containers using the CloudWatch Agent or an
appropriate supported driver. Configure log retention and a small set of
useful infrastructure alarms.

### Rationale

CloudWatch integrates naturally with EC2 and AWS IAM and avoids
introducing another platform for a small demo. Structured logs and
request IDs are sufficient for the evaluation's observability
requirements.

### Consequences

Positive: - Centralized logs accessible without SSH. - AWS-native
permissions. - Simple operational story.

Negative: - Log ingestion and retention incur cost. - Advanced
distributed tracing is not included. - The single-host app has limited
metrics unless additional instrumentation is added.

### Security notes

Never log credentials, session IDs, cookies, tokens, authorization
headers, or file content. Restrict log access and set retention.

### Review triggers

Add OpenTelemetry or a dedicated observability platform if the
architecture grows to multiple services or requires deeper tracing and
service-level objectives.

------------------------------------------------------------------------

## ADR-013 --- Keep all file downloads application-mediated

**Status:** Accepted\
**Date:** 2026-12-24

### Context

The evaluation states that no direct file URL may be exposed and every
download must pass through the application. This also ensures that
current authorization is checked at download time.

### Options evaluated

1.  Return S3 presigned URLs.
2.  Stream S3 objects through Django after authorization.
3.  Use a CDN with signed URLs/cookies.

### Decision

Stream S3 objects through Django after checking authentication, active
status, logical deletion, and current file authorization. Do not return
presigned URLs in the demo.

### Rationale

This directly meets the source requirement and ensures the application
evaluates access on every download. It avoids a URL that remains usable
after a permission change or account deactivation.

### Consequences

Positive: - Strong alignment with the requirement. - Centralized
auditing. - Current authorization at download time.

Negative: - Application bandwidth and resources are used for file
transfer. - Large concurrent downloads may become a scaling
bottleneck. - Streaming implementation must handle client disconnects
and S3 errors.

### Review triggers

Revisit only if performance requirements change. Any CDN/direct-transfer
alternative must be reviewed against the no-direct-URL requirement and
immediate permission-change semantics.

------------------------------------------------------------------------

## ADR-014 --- Use an append-only application audit model with durable snapshots

**Status:** Accepted\
**Date:** 2026-12-24

### Context

Audit events must remain readable after users/files are changed or
deleted and must not be editable or deletable from the application. The
audit screen is role-scoped and filterable/paginated.

### Options evaluated

1.  Ordinary mutable foreign-key-based audit table.
2.  Append-only audit table with snapshots and restricted application
    operations.
3.  External immutable audit platform from the beginning.

### Decision

Use an append-only Django audit model with durable actor/file snapshots,
nullable references where necessary, and no update/delete UI or
application service. Restrict database privileges where practical. Keep
the option to export events to a separately controlled immutable
destination in production.

### Rationale

This satisfies the demo requirements without introducing another
service. Snapshots preserve interpretability if referenced records
change or disappear.

### Consequences

Positive: - Audit history remains understandable. - Simple querying and
pagination. - No separate audit platform needed for demo.

Negative: - Application-level append-only behavior is not cryptographic
immutability. - A privileged database/host operator can alter local
records. - Audit writes and business writes need careful failure
semantics.

### Review triggers

Use external retention-protected logging or an immutable audit service
if regulatory or tamper-evidence requirements are introduced.

------------------------------------------------------------------------

## ADR-015 --- Resolve implementation baseline ambiguities

**Status:** Accepted\
**Date:** 2026-12-24\
**Clarifies:** ADR-001 through ADR-014

### Context

The requirements baseline intentionally left several technical choices open. The structure sketches also disagreed on module names and deployment artifacts. These gaps must be closed before implementation so that code, infrastructure, tests, and documentation share one baseline.

### Decision

| Area | Resolved decision |
|---|---|
| Repository and module names | Use Django apps `accounts`, `organization`, `documents`, `audit`, and `core`; put the centralized authorization policy in `core/authorization.py`. The application image uses `application/Dockerfile`. |
| Terraform layout | Use modules `networking`, `compute`, `storage`, `identity`, and `monitoring`, with a separate `bootstrap/` state setup and `environments/demo/`. Commit only `backend.tf.example` and `terraform.tfvars.example`. |
| Pinned baseline | Python 3.12, Django 5.2 LTS, PostgreSQL 16, Ubuntu 24.04 LTS, Caddy 2.x, Terraform 1.x pinned to an exact current stable version, AWS provider 5.x, region `us-east-2`. Pin dependency and image versions during implementation. |
| Roles and areas | Represent roles as fixed `TextChoices`. Standard users and area managers require one active home area. Managers have no home area, require at least one managed area, and may manage multiple areas. Managers' uploaded files receive `area_id_at_upload = NULL`; only the owner and administrator may access them. Administrators have no required area. |
| Area deactivation | Block deactivation while any active standard user or area manager has that area as their home area. Require reassignment or deactivation first. Existing manager-area links and historical files remain; inactive areas cannot receive new assignments or uploads. |
| File error policy | Return the same 404 response for nonexistent, logically deleted, or out-of-scope file operations. Audit a denied attempt when the file record exists; do not audit unknown random identifiers. Deleted files are unavailable to every role. |
| Audit records | Add immutable `actor_area_id_snapshot` and `actor_area_name_snapshot` fields. Managers see their own audit events plus events whose actor-area snapshot is in a currently assigned managed area. Administrators see all events, including system events with no actor. Standard users and area managers have no audit access. Retain audit rows indefinitely for the demo. |
| Audit immutability | Provide no update/delete UI, service, or Django Admin registration. Add a PostgreSQL trigger that rejects row updates and deletes on the audit table. Document that a privileged database owner can still remove the trigger. |
| File policy | Allow only PDF, PNG, and JPEG files up to 20 MB. Validate extension, declared MIME type, magic bytes, and non-empty content. Normalize the display filename and always serve downloads as attachments with `nosniff`. Exclude SVG, HTML, archives, executables, and OOXML files initially. |
| Object storage | Enable S3 versioning, SSE-S3, TLS-only access, Block Public Access, and opaque backend-generated object keys. The application role gets `PutObject`/`GetObject` on the object prefix, `ListBucket` only for bucket health checks, and no `DeleteObject`. Retain deleted objects for the demo; no purge job. |
| Authentication and sessions | Use Argon2id password hashing, database-backed sessions, Secure/HttpOnly/SameSite=Lax cookies, an 8-hour session age, rotation on login, and flush on logout. Use `django-axes` with a database-backed throttle of 5 failures per 15 minutes per normalized email and source IP. Return generic login errors and audit every attempt. |
| Administration guards | Prevent an administrator from deactivating or changing their own role. Also prevent deactivating or demoting the last active administrator. Do not expose hard deletion of users or files. |
| Administration surface | Do not mount Django Admin in the demo. Use only the custom administrator views; business accounts have `is_staff=False` and `is_superuser=False`. |
| Static assets | Serve collected static assets with WhiteNoise from the application container; do not add a Node build or a separate static-file service. |
| Health and logging | Expose an unauthenticated aggregate health endpoint returning only status codes/checks for Django, PostgreSQL, and S3. Application logs are JSON to stdout with a request ID; forward them to CloudWatch. Set CloudWatch log retention to 30 days and never log secrets or file contents. |
| Declared infrastructure | Use an S3 Terraform backend with DynamoDB state locking, created by the separate bootstrap configuration. Store runtime secrets in SSM Parameter Store `SecureString` and inject them at deployment; never commit or place secrets in Terraform state or user data. |
| CI/CD and tests | Use pytest, pytest-django, Ruff, Bandit, and pip-audit. CI runs PostgreSQL as a service and mocks S3 with `moto`. Images are tagged with the Git commit SHA; successful main-branch pipelines deploy through GitHub OIDC, ECR, and SSM with a one-off migration step and previous-tag rollback. E2E coverage is a documented role-based smoke checklist plus a post-deploy smoke script. |
| Seed data and domain | Create fictitious areas/users through an idempotent `seed_demo` management command run after migrations as a deployment step; credentials come from deployment secrets and are documented for evaluators. Configure the public hostname through a Terraform variable, with Caddy obtaining Let's Encrypt certificates; use an `sslip.io` hostname only as an explicitly temporary fallback when no domain is available. |
| Listing defaults | Use 20 items per page for file and audit listings. File search is a case-insensitive substring match on the original filename. Default ordering is newest first. |

### Consequences

Positive:

- One unambiguous module, deployment, and data-policy baseline.
- Authorization and audit scope are deterministic and testable.
- No secrets, state, or generated credentials are committed.

Negative:

- Manager-uploaded files are not visible to other managers unless a future requirement introduces a manager home area or upload-area selection.
- Inactive areas require administrative reassignment before deactivation.
- Log and backup retention, audit retention, and deleted-object retention are demo policy choices, not compliance guarantees.

### Review triggers

Revisit if the business adds file types, manager home areas, stricter retention/purge requirements, managed database operations, or multi-instance deployment. Any change to the file allowlist or audit visibility must update this ADR, the technical manual, and the authorization tests.

------------------------------------------------------------------------

## Decision review checklist

Before implementation is considered complete, verify:

-   [ ] Each accepted ADR is reflected in the code and infrastructure.
-   [ ] Any deviation has a new ADR or an update to the relevant record.
-   [ ] Consequences and limitations are included in the technical
    manual.
-   [ ] The architecture remains proportionate to the evaluation.
-   [ ] No unrecorded change weakens a requirement from
    `01-requirements.md`.
