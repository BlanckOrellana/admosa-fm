# ADMOSA Secure File Management Platform

## Architecture Proposal and Implementation Blueprint

**Status:** Implementation baseline with resolved decisions (ADR-015)\
**Primary companion documents:** `01-requirements.md`,
`02-project-instructions.md`, `04-architecture-decision-log.md`\
**Architecture style:** Server-rendered modular monolith, containerized
single-host deployment\
**Cloud:** AWS

------------------------------------------------------------------------

## 1. Executive summary

Build a secure file-management web application using **Python +
Django**, **HTMX + Bootstrap**, **PostgreSQL**, and **Amazon S3**. Run
the application as a Docker Compose deployment on one Ubuntu EC2
instance. Use Caddy as the HTTPS reverse proxy. Provision AWS resources
using Terraform. Use GitHub Actions, Amazon ECR, and AWS Systems Manager
(SSM) for controlled deployment. Send structured application and
infrastructure logs to CloudWatch.

The architecture deliberately favors a small number of well-understood
components. It avoids a separate SPA, Node.js runtime, Kubernetes,
microservices, and managed services that are not necessary for the
demonstration.

The most important security boundary is the Django backend:

-   Django authenticates users and manages sessions.
-   A centralized application authorization service evaluates role,
    ownership, area-at-upload, and manager-area assignments.
-   The browser never accesses S3 directly.
-   S3 is private and accessible to the application through an EC2 IAM
    role.
-   PostgreSQL stores the authoritative user, organization,
    file-metadata, and audit records.

This is a demo architecture, not a high-availability production
architecture. The single EC2 host is a conscious cost and complexity
trade-off. The document describes how to evolve it.

## 2. Architecture goals and principles

### 2.1 Goals

-   Meet all functional and non-functional requirements in
    `01-requirements.md`.
-   Keep implementation and deployment simple enough for a short
    evaluation project.
-   Use framework capabilities instead of building
    authentication/session infrastructure from scratch.
-   Make authorization rules explicit, centralized, and testable.
-   Separate file bytes from application compute.
-   Keep infrastructure reproducible with Terraform.
-   Make the environment understandable to another developer and
    defensible in an architecture review.

### 2.2 Principles

1.  **Modular monolith:** one Django application with domain-oriented
    modules; no distributed services.
2.  **Server-rendered UI:** Django templates with HTMX partial updates;
    Bootstrap for presentation.
3.  **Backend as security authority:** every permission decision occurs
    on the server.
4.  **Private object storage:** S3 objects are not public and are never
    exposed through direct URLs.
5.  **Least privilege:** AWS IAM grants only the access needed by each
    workload.
6.  **Immutable business history:** audit events are append-only from
    the application.
7.  **Reproducibility:** Docker Compose and Terraform describe the
    runtime and infrastructure.
8.  **Proportionality:** avoid expensive or complex components without a
    demonstrated need.
9.  **Evolution path:** keep boundaries clear so EC2 can later be
    replaced by ECS/Fargate and the local database by RDS without
    redesigning business rules.

### 2.3 Resolved implementation baseline

The previously open choices are resolved in **ADR-015**. The implementation
baseline is:

-   Django apps are `accounts`, `organization`, `documents`, `audit`, and
    `core`; the authorization policy lives in `core/authorization.py`.
-   The image uses `application/Dockerfile`. Terraform uses the modules
    `networking`, `compute`, `storage`, `identity`, and `monitoring`, with
    separate bootstrap state infrastructure and a `demo` environment.
-   Pin Python 3.12, Django 5.2 LTS, PostgreSQL 16, Ubuntu 24.04 LTS,
    Caddy 2.x, Terraform 1.x at an exact stable version, AWS provider 5.x,
    and region `eu-west-1`.
-   Managers have no home area; manager-uploaded files have
    `area_id_at_upload = NULL`. Area deactivation is blocked while active
    standard users or area managers are assigned to it.
-   Allowed uploads are PDF, PNG, and JPEG only. File operations return a
    consistent 404 for nonexistent, deleted, or out-of-scope records.
-   Audit events store an `actor_area_id_snapshot`; manager audit scope is
    based on that snapshot and currently managed areas. Audit rows are
    append-only in the application and protected by a database trigger.
-   Use Argon2id, database-backed sessions, WhiteNoise, `django-axes`,
    S3 versioning, SSE-S3, and a 30-day CloudWatch log retention.
-   Deploy with GitHub OIDC, ECR commit-SHA tags, SSM, one-off migrations,
    and SSM Parameter Store secrets. Use an S3 Terraform backend with
    DynamoDB state locking.
-   Seed fictitious areas and users with an idempotent `seed_demo` command
    after migrations. The public hostname is configured through Terraform;
    `sslip.io` is only a temporary fallback when no domain is available.

## 3. Logical architecture

### 3.1 System context

``` mermaid
flowchart LR
    U[Users: Standard, Area Manager, Manager, Administrator]
    A[ADMOSA File Management Application]
    S3[(Amazon S3 - Private Bucket)]
    DB[(PostgreSQL)]
    CW[Amazon CloudWatch]
    GH[GitHub Actions]
    ECR[Amazon ECR]
    AWS[AWS IAM / SSM]

    U -->|HTTPS| A
    A -->|Authorized object operations| S3
    A -->|SQL| DB
    A -->|Structured logs / metrics| CW
    GH -->|OIDC role assumption| AWS
    GH -->|Push image| ECR
    GH -->|Run deployment command| AWS
    AWS -->|Pull image| ECR
```

### 3.2 Container view

The runtime contains three containers:

  -----------------------------------------------------------------------
  Container               Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  `proxy`                 Caddy                   Public HTTPS entry
                                                  point, TLS certificate
                                                  lifecycle, reverse
                                                  proxy

  `web`                   Python, Django,         Authentication,
                          Gunicorn                sessions, UI, business
                                                  logic, authorization,
                                                  S3 integration, audit

  `db`                    PostgreSQL              Relational persistence
                                                  and migrations
  -----------------------------------------------------------------------

HTMX and Bootstrap are browser-side libraries served as static assets.
They are not separate containers. Use Django templates for full pages
and HTML fragments. Serve collected static files with **WhiteNoise** from
the application container. Do not add a Node build container or a separate
static-file service.

AWS services outside Docker:

-   S3 for file objects.
-   CloudWatch for logs and monitoring.
-   IAM instance profile for workload identity.
-   SSM for administrative access and deployment orchestration.
-   ECR for container image storage.
-   VPC, subnet, route table, Internet Gateway, Security Groups, and an
    S3 Gateway VPC Endpoint.

### 3.3 Backend component view

Organize Django as a modular monolith. Django apps:

  -------------------------------------------------------------------------
  Django module                       Responsibility
  ----------------------------------- -------------------------------------
  `accounts`                          Custom user model, authentication
                                      integration, profile, user
                                      administration

  `organization`                      Areas, manager-to-area assignments,
                                      area administration

  `documents`                         File metadata,
                                      upload/download/delete/list/search,
                                      S3 adapter

  `audit`                             Audit event model, event-writing
                                      service, history queries and views

  `core`                              Shared configuration, health
                                      endpoint, request ID middleware,
                                      common utilities
  -------------------------------------------------------------------------

Service boundaries:

-   `AuthorizationService` or policy module: all role/scope decisions.
-   `FileService`: file validation, S3 operations, metadata lifecycle.
-   `AuditService`: append audit events.
-   `UserAdministrationService`: role/area changes and
    activation/deactivation rules.
-   `StorageService` or adapter: isolates `boto3` from views and
    business logic.

Keep views/controllers thin. Views validate request shape, call
services, and return templates/partials or streamed responses. Templates
may hide actions for usability, but the backend must independently
enforce every action.

## 4. Technology choices

### 4.1 Backend: Python and Django

Use Django because it provides integrated:

-   Authentication and password hashing.
-   Database-backed sessions.
-   CSRF middleware.
-   ORM and relational model support.
-   Schema migrations.
-   Form validation.
-   Middleware.
-   Administrative tooling.

Do not implement password hashing or session management manually.

Use a custom user model from the start. Configure email as the unique
login identifier. The model must represent exactly one role per user and
the required area relationship. Represent the four roles as fixed Django
`TextChoices`; do not introduce a separate role table. Django's built-in
Groups/Permissions may be used for coarse administrative permissions if
useful, but they do not replace the custom business authorization service.

Do not mount Django Admin in the demo. Implement all user-facing user and
area administration as custom views with the required business
constraints. Business accounts have `is_staff=False` and
`is_superuser=False`; Django Admin is not exposed as an operator bypass.

### 4.2 Frontend: Django templates, HTMX, Bootstrap

Use server-rendered pages. HTMX handles focused interactions such as:

-   Search and filtering.
-   Pagination.
-   Refreshing file lists.
-   Inline form validation or partial form responses.
-   Confirmation and result fragments where appropriate.

Bootstrap provides responsive navigation, forms, tables, buttons,
alerts, and modals.

Do not introduce React, Angular, Vue, a separate REST frontend, or
Node.js unless scope changes materially. Avoid unnecessary client-side
state. Use normal form submission when HTMX does not add value.

Serve frontend dependencies locally as pinned static assets for
predictable demo operation; do not depend on a third-party CDN at
runtime.

### 4.3 Database: PostgreSQL

PostgreSQL is the system of record for:

-   Users and roles.
-   Areas and manager-area assignments.
-   File metadata and logical deletion state.
-   Audit events.

For the demo, PostgreSQL runs in its own Docker container on EC2 with a
persistent host volume. It is not exposed publicly and is reachable only
on the private Docker network.

For production, prefer Amazon RDS PostgreSQL (private subnets, automated
backups, Multi-AZ as required).

### 4.4 Object storage: Amazon S3

S3 stores file bytes. PostgreSQL stores metadata and
authorization-relevant attributes.

Recommended bucket configuration:

-   Block all public access.
-   Bucket owner enforced object ownership.
-   Encryption at rest with SSE-S3 for the demo; SSE-KMS only if key
    management requirements justify it.
-   Versioning enabled, with retention and cost implications documented.
-   TLS required for requests.
-   Bucket policy limited to the application role and required
    operations.
-   No public website hosting.
-   No direct browser access.
-   Opaque object keys generated by the backend.

Example object key:

``` text
objects/2026/12/8f/8f4f0c8d-3a17-4d20-9f3c-...
```

Do not embed email addresses, original filenames, or sensitive
organizational information in object keys.

### 4.5 Runtime and reverse proxy

-   Ubuntu Server 24.04 LTS on EC2.
-   Python 3.12, Django 5.2 LTS, and PostgreSQL 16; pin package majors and
    exact patches in lock files and images.
-   Terraform 1.x pinned to an exact current stable version, AWS provider
    5.x, region `eu-west-1` unless a later decision changes it.
-   Docker Engine and Docker Compose plugin.
-   Caddy as the only publicly exposed container.
-   Gunicorn as Django's WSGI server.
-   PostgreSQL container with a persistent volume.
-   Application container runs as a non-root user.
-   Pin image versions; avoid `latest` in reproducible deployment.
-   Configure restart policies and health checks.
-   Do not mount the Docker socket into the application container.

Caddy listens on ports 80 and 443. Port 80 is used only for
HTTP-to-HTTPS redirection and/or ACME HTTP challenge. Port 443 serves
the application. Backend and database ports are not published to the EC2
host.

### 4.6 Infrastructure and delivery

-   Terraform provisions AWS resources.
-   GitHub Actions runs CI and CD.
-   GitHub Actions authenticates to AWS using OIDC and assumes a
    narrowly scoped IAM role; do not store long-lived AWS access keys in
    GitHub.
-   ECR stores versioned application images.
-   SSM Run Command or an equivalent SSM-supported deployment mechanism
    instructs EC2 to pull and run the selected image.
-   EC2's instance profile permits only required ECR pull, S3 object,
    CloudWatch, and SSM operations.

## 5. Deployment architecture

### 5.1 AWS network

For the demo:

-   One VPC.
-   One public subnet in one Availability Zone.
-   One Internet Gateway.
-   One route table with a default route to the Internet Gateway.
-   One EC2 instance with a public IPv4 address or Elastic IP.
-   One Security Group attached to EC2.
-   One S3 Gateway VPC Endpoint to keep S3 traffic on the AWS network.

The database is not an AWS-managed network endpoint in this demo; it is
a container on the same EC2 host and is accessible only on the Docker
network.

This is intentionally a single-AZ, single-instance design. It has no
host-level high availability.

### 5.2 Security Group

Inbound:

  -----------------------------------------------------------------------
  Port                    Source                  Purpose
  ----------------------- ----------------------- -----------------------
  TCP 443                 `0.0.0.0/0` and `::/0`  HTTPS
                          if IPv6 is configured   

  TCP 80                  `0.0.0.0/0` and `::/0`  Redirect to HTTPS /
                          if IPv6 is configured   ACME challenge
  -----------------------------------------------------------------------

Do not expose:

-   TCP 22 (SSH).
-   TCP 5432 (PostgreSQL).
-   Django/Gunicorn port.
-   Any development server port.

Use AWS Systems Manager Session Manager for shell access. Attach the
required SSM managed-instance permissions to the EC2 role and ensure the
instance can reach SSM endpoints through outbound HTTPS. For a private
subnet deployment, add the necessary VPC endpoints or NAT egress; for
this demo public-subnet egress is simpler.

Security Groups are stateful. Keep outbound rules as restrictive as
practical without breaking package updates, ECR, S3, CloudWatch, SSM,
DNS, and certificate renewal. Document the selected outbound policy.

### 5.3 Docker network

``` text
Internet
  |
  | TCP 443 / 80
  v
EC2 Security Group
  |
  v
Caddy container (published 80/443)
  |
  | private Docker network
  v
Django + Gunicorn container
  |             |
  | SQL         | HTTPS using EC2 role credentials
  v             v
PostgreSQL     Amazon S3
```

Only Caddy publishes host ports. PostgreSQL and Gunicorn use internal
Docker networking. The application must not contain static AWS
credentials; use the EC2 instance profile credential provider chain.

### 5.4 DNS and HTTPS

Use a domain or subdomain that resolves to the EC2 public address. Pass
the hostname through Terraform and Caddy variables. Caddy obtains and
renews a Let's Encrypt certificate automatically through port 80.

If no domain is available, use an `sslip.io` hostname derived from the
Elastic IP as an explicitly temporary demo fallback and document it as
non-production. Verify certificate issuance and external HTTPS access
before claiming HTTPS is operational. Do not treat a public IP alone as
a trusted HTTPS deployment.

For a future production deployment, an Application Load Balancer with
ACM-managed certificates is a reasonable alternative. It is not required
for the demo.

## 6. Data model proposal

This is a conceptual model; exact fields and constraints should be
finalized in Django migrations and the ER diagram.

### 6.1 Entities

#### User

Fields:

-   `id` --- UUID or database primary key.
-   `email` --- unique login identifier.
-   `password` --- Django-managed password hash (Argon2id).
-   `role` --- exactly one of the fixed role values.
-   `area_id` --- required for standard user and area manager; nullable
    for manager and administrator. A manager has no home area and is
    scoped only through `ManagerArea` assignments.
-   `is_active`.
-   `is_staff` / `is_superuser` only if needed for Django internals; do
    not confuse these with business roles.
-   Standard Django timestamps and authentication fields as appropriate.

Use a custom Django user model before creating the initial migrations.

#### Role

Either use a fixed enum/choices definition or a Role table. A fixed,
code-defined role set is simpler when the four roles are known and
stable. If a Role table is used, enforce valid role values and exactly
one role per user. Do not create a generic permission engine unless
required.

#### Area

-   `id`.
-   `name`.
-   `is_active`.
-   timestamps.

An area cannot be deactivated while an active standard user or area
manager has it as their home area. Reassign or deactivate those users
first. Existing manager-area links and historical files remain; an
inactive area cannot receive new assignments or uploads.

#### ManagerArea

Many-to-many association:

-   `manager_id`.
-   `area_id`.
-   unique constraint on the pair.

Only users with role `MANAGER` may have managed-area assignments, and an
active manager must have at least one managed area. Validate this in the
administration service and database constraints where practical.

#### FileRecord

Fields:

-   `id` --- random UUID, non-sequential and unguessable.
-   `owner_id`.
-   `area_id_at_upload` --- immutable after creation. It is the owner's
    home area at upload time, or `NULL` for administrator and manager
    uploads.
-   `original_filename`.
-   `s3_object_key`.
-   `content_type`.
-   `size_bytes`.
-   `uploaded_at`.
-   `deleted_at` --- nullable.
-   `deleted_by_id` --- nullable.
-   Optional checksum.

Do not make authorization depend on a user's current area when
determining the historical area of an existing file. Manager uploads
with a null area are accessible only to the owner and administrator.

#### AuditEvent

Fields:

-   `id`.
-   `occurred_at` (UTC).
-   `action_type`.
-   `actor_user_id` nullable where actor cannot be identified or has
    been deleted.
-   `actor_email_snapshot` or equivalent durable actor identity.
-   `actor_area_id_snapshot` --- the actor's home area at event time, or
    null for managers, administrators, and system events.
-   `actor_area_name_snapshot` --- durable area name for reading history.
-   `target_file_id` nullable UUID snapshot.
-   `file_name_snapshot` nullable.
-   `source_ip`.
-   `request_id`.
-   `outcome` and reason code.
-   Optional user-agent.

Use nullable references or snapshots so that deletion/change of related
records does not erase audit meaning. Avoid cascading deletion into
audit records. The application must not expose update/delete operations
for this table; add a PostgreSQL trigger that rejects row updates and
deletes as defense in depth.

### 6.2 Indexes and constraints

At minimum:

-   Unique user email.
-   Unique manager-area pair.
-   Index file records by owner and upload time.
-   Index file records by upload-time area and upload time.
-   Index active/deleted status with common listing fields.
-   Index audit by timestamp, action type, actor, actor-area snapshot,
    and relevant scope query patterns.
-   Enforce 20 MB at application validation; consider a database check
    constraint for stored size.
-   Validate role/area invariants in the service layer and with database
    constraints where feasible.

### 6.3 Audit durability

The source requires audit history to remain readable after a user or
file is changed or deleted. Prefer soft deletion/PROTECT behavior for
business records and durable snapshots in audit rows. If actual hard
deletion is ever introduced, audit references must not cascade-delete.
The technical manual must explain the retention model.

## 7. Authorization model

### 7.1 Central policy service

Implement a single authorization module, for example:

``` python
class AuthorizationService:
    def can_upload(self, user): ...
    def can_view_file(self, user, file_record): ...
    def can_download_file(self, user, file_record): ...
    def can_delete_file(self, user, file_record): ...
    def can_view_audit_event(self, user, event): ...
    def can_manage_users(self, user): ...
    def can_manage_areas(self, user): ...
```

The methods must check the current database state. Do not rely on role
or area values copied into a long-lived session.

### 7.2 File access policy

  -----------------------------------------------------------------------
  Role                    View/download scope     Delete scope
  ----------------------- ----------------------- -----------------------
  Standard user           Own files               Own files

  Area manager            Own files +             Own files only
                          standard-user files in  
                          own area                

  Manager                 Own files + all files   Own files + all files
                          in managed areas,       in managed areas
                          including area managers 

  Administrator           All files               All files
  -----------------------------------------------------------------------

Managers have no home area, so manager-uploaded files have a null
`area_id_at_upload` and are accessible only to the owner and
administrator. Managers always retain access to their own files. Files
uploaded by area managers belong to the area manager's home area and are
visible to managers assigned to that area.

### 7.3 Queryset scoping

Prefer building authorized querysets in the service/repository layer.
Filter by user scope before applying search, ordering, pagination, or
counts. For single-record operations, load the record and call the
policy service before retrieving the S3 object or mutating metadata.

A random UUID is defense in depth, not authorization. Every endpoint
must remain secure if an attacker knows a valid UUID.

### 7.4 Permission-change semantics

On every protected request:

1.  Resolve the authenticated user from the session.
2.  Verify the user remains active.
3.  Retrieve current role, area, and managed-area assignments from the
    database as needed.
4.  Apply the policy.
5.  Reject the request if the account is inactive or authorization
    fails.

Do not cache permissions across requests unless a robust invalidation
mechanism is introduced and tested.

For file operations, return the same 404 response for nonexistent,
logically deleted, and out-of-scope records so file existence is not
disclosed. Append a denied-attempt audit event when the file record
exists; unknown random identifiers do not create audit rows.

## 8. Authentication and session design

Use Django's built-in authentication/session framework.

-   Custom user model with unique email login.
-   Argon2id password hashing via Django's supported hasher stack.
-   Database-backed sessions.
-   Session cookie: `Secure`, `HttpOnly`, and `SameSite=Lax` in the HTTPS
    deployment.
-   CSRF middleware enabled.
-   Session rotation on login.
-   Session destruction on logout.
-   Session expiry configured to 8 hours.
-   Login throttling with `django-axes` using database-backed attempts:
    5 failures per 15 minutes per normalized email and source IP, with
    successful-login reset and a generic error response.
-   HTTPS-only deployment.
-   Do not store role/area authorization claims in a long-lived client
    token.
-   Ensure disabled users are rejected on their next protected request.

If session invalidation for a disabled user is implemented by checking
`is_active` on every request, the request is denied immediately even if
the browser still holds a session cookie. Optionally delete all
server-side sessions associated with that user as an additional cleanup
measure; do not rely solely on cleanup for security.

For future Microsoft Entra ID support, introduce an OpenID Connect
integration and map the external identity to the internal user record.
Keep application RBAC independent from the identity provider.

## 9. File handling and S3 integration

### 9.1 Upload sequence

``` mermaid
sequenceDiagram
    actor User
    participant Browser
    participant Django
    participant Policy as Authorization Service
    participant S3
    participant DB as PostgreSQL
    participant Audit

    User->>Browser: Select file and submit
    Browser->>Django: Multipart upload + session cookie + CSRF
    Django->>Django: Authenticate and validate request
    Django->>Policy: Check upload permission
    Policy-->>Django: Allowed
    Django->>Django: Validate size, extension, MIME and signature
    Django->>Django: Generate UUID and opaque S3 key
    Django->>S3: PutObject using EC2 role
    S3-->>Django: Success
    Django->>DB: Transaction: create FileRecord and append upload audit
    DB-->>Django: Commit
    Django-->>Browser: Success response / refreshed fragment
```

Metadata creation and the upload audit event are committed in one
PostgreSQL transaction and fail closed: if either insert fails, neither is
persisted and the request returns an error. S3 and PostgreSQL cannot
participate in one distributed transaction. Because the application role
does not receive `s3:DeleteObject`, a failed database commit may leave an
unreferenced, private object under the generated key. That object is
inaccessible to all users and is logged for controlled operator cleanup;
no user-visible file record exists.

### 9.2 Download sequence

``` mermaid
sequenceDiagram
    actor User
    participant Browser
    participant Django
    participant Policy as Authorization Service
    participant DB as PostgreSQL
    participant S3
    participant Audit

    User->>Browser: Click download
    Browser->>Django: GET /files/{uuid}/download
    Django->>Django: Authenticate and verify active user
    Django->>DB: Retrieve file metadata
    Django->>Django: Check not logically deleted
    Django->>Policy: Evaluate current role and scope
    alt Authorized
        Policy-->>Django: Allowed
        Django->>S3: GetObject
        S3-->>Django: Object stream
        Django->>Audit: Append successful download
        Django-->>Browser: Stream file response
    else Denied
        Policy-->>Django: Denied (existing record)
        Django->>Audit: Append denied attempt
        Django-->>Browser: Generic 404 response
    end
```

Stream data from S3 to the HTTP response. Do not read the entire object
into memory unnecessarily. Always use an attachment `Content-Disposition`
with a normalized filename and set `X-Content-Type-Options: nosniff`.
Audit the successful download before streaming; if the audit insert fails,
fail the request without streaming the body.

### 9.3 Delete sequence

-   Authenticate and check active status.
-   Retrieve metadata; return generic 404 if nonexistent or already deleted.
-   Evaluate `can_delete_file`.
-   If denied, append denied-attempt audit event and return generic 404.
-   If allowed, update `deleted_at` and `deleted_by` and append the deletion
    audit event in one database transaction.
-   Do not delete the S3 object in the demo.
-   Ensure all list/download paths exclude deleted records.

### 9.4 Upload validation

The allowlist is **PDF, PNG, and JPEG only**, up to 20 MB. Do not allow
SVG, HTML, executable, script, archive, macro-enabled, or OOXML formats.
Validate all of the following:

-   File size \<= 20 MB.
-   Extension allowlist: `.pdf`, `.png`, `.jpg`, `.jpeg`.
-   Declared MIME type checked against the allowlist as a hint, not proof.
-   File signature/magic bytes validated for the selected type.
-   Normalized display filename, max 255 characters, no path components
    or control characters.
-   Empty or malformed files rejected.

For production, add asynchronous malware scanning/quarantine before
files become downloadable.

### 9.5 S3 permissions

The EC2 instance role should have only the required permissions on the
specific bucket/prefix:

-   `s3:PutObject` and `s3:GetObject` scoped to the object prefix.
-   `s3:ListBucket` on the bucket only for the health check's
    `HeadBucket` call; no object listing is returned to users.
-   Do not grant `s3:DeleteObject` because logical deletion does not
    physically remove objects and failed database commits are handled as
    documented unreferenced objects.
-   No multipart permissions are required for the 20 MB limit.
-   Deny non-TLS requests in the bucket policy.
-   Block all public access.

Do not give the application broad account-wide S3 permissions.

## 10. Audit and observability design

### 10.1 Audit events

Create a single audit-writing service. Views and business services call
it with a typed action and context. Record required events:

-   Login success.
-   Login failure.
-   Logout.
-   Upload.
-   Download.
-   Delete.
-   Denied download.
-   Denied delete.

Record source IP carefully. If behind a proxy, trust forwarded headers
only from the known proxy path; do not blindly trust client-supplied
`X-Forwarded-For`.

Audit entries include UTC timestamp, action, actor identity snapshot,
actor-area snapshot, file identity/name snapshot where applicable,
source IP, request ID, outcome, and reason code. Managers see their own
events plus events whose actor-area snapshot is in a currently assigned
managed area. Administrators see all events, including system events
with no actor. Standard users and area managers cannot access audit
history.

### 10.2 Audit immutability

At application level:

-   No edit/delete views.
-   No editable Django Admin registration.
-   Model/service design exposes create/read only.
-   Add a PostgreSQL trigger that rejects row updates and deletes.
-   Do not cascade-delete audit rows.

This does not make the table cryptographically immutable against a
privileged database owner who can disable the trigger. Document that
limitation. Production hardening could export events to a separately
controlled, retention-protected destination.

### 10.3 Structured logs

Emit JSON logs with:

-   Timestamp.
-   Severity.
-   Application/environment.
-   Request ID.
-   Route or operation.
-   Status/outcome.
-   Duration where practical.
-   Exception class and sanitized message.

Never include secrets, credentials, session IDs, full cookies,
authorization headers, or file content. Avoid logging personal file
names unnecessarily.

Configure the CloudWatch Agent or Docker log forwarding so application,
proxy, and relevant system logs reach CloudWatch. Define log groups and a
30-day retention period through Terraform. Do not leave retention
unlimited by default.

### 10.4 Health endpoint

Provide a health endpoint that checks:

-   Django process responsiveness.
-   PostgreSQL connectivity.
-   S3 bucket reachability using a low-impact operation (for example, a
    narrowly scoped bucket check that does not expose object names).

Expose the health endpoint without authentication and return only
aggregate pass/fail checks for Django, PostgreSQL, and S3 with HTTP 200
or 503. Do not return credentials, bucket internals, database details,
object names, or stack traces; log diagnostics server-side by request ID.

## 11. Terraform infrastructure blueprint

### 11.1 Layout

``` text
infrastructure/
├── bootstrap/
│   ├── main.tf
│   ├── variables.tf
│   └── outputs.tf
├── modules/
│   ├── networking/
│   ├── compute/
│   ├── storage/
│   ├── identity/
│   └── monitoring/
└── environments/
    └── demo/
        ├── main.tf
        ├── variables.tf
        ├── outputs.tf
        ├── providers.tf
        ├── versions.tf
        ├── backend.tf.example
        └── terraform.tfvars.example
```

Keep modules proportionate. Do not create a module for every trivial
resource. The bootstrap configuration creates the remote state bucket and
DynamoDB lock table; the demo environment uses them. Never commit state,
plans, or populated tfvars.

### 11.2 Resources

Networking:

-   VPC.
-   Public subnet.
-   Internet Gateway.
-   Route table and association.
-   Security Group.
-   S3 Gateway VPC Endpoint.

Compute:

-   Ubuntu 24.04 LTS EC2 instance.
-   EBS root/data volume as needed.
-   Instance profile and IAM role.
-   SSM managed-instance permissions.
-   CloudWatch Agent configuration.
-   User data/bootstrap to install Docker and prepare the host.

Storage:

-   Private S3 bucket.
-   Block Public Access.
-   SSE-S3 encryption.
-   Versioning enabled.
-   Bucket policy.
-   No application-data lifecycle or purge; 30-day expiration applies only
    to the database backup prefix.

Identity:

-   EC2 workload role.
-   GitHub Actions OIDC provider and deployment role managed in the
    `identity` module.
-   Least-privilege policies for S3, ECR, CloudWatch, and SSM.

Monitoring:

-   CloudWatch log groups.
-   Retention configuration.
-   Basic alarms for EC2 status checks and resource health where
    practical.

### 11.3 Terraform state

Use remote state in a dedicated, encrypted, versioned S3 bucket with
DynamoDB state locking. Bootstrap the state bucket and lock table
separately so Terraform does not depend on a backend it is simultaneously
trying to create. Restrict access to state because it can contain
sensitive infrastructure values. Do not commit `.tfstate`, plan files,
secrets, or populated `terraform.tfvars`.

Pin Terraform and provider versions. Commit the dependency lock file.
Use variables for region, instance type, AMI selection, naming, domain,
and environment.

### 11.4 EC2 bootstrap

Use Terraform user data or a controlled bootstrap mechanism to:

-   Install Docker Engine and Docker Compose plugin.
-   Create an application deployment directory.
-   Configure log forwarding.
-   Install/enable SSM Agent if not already present in the selected AMI.
-   Configure the host firewall only as defense in depth; the Security
    Group is the primary network boundary.
-   Avoid embedding application secrets in user data or Terraform state.

Inject application secrets at deployment time from SSM Parameter Store
`SecureString`. Do not create secret values through Terraform, embed them
in user data, or write them to Terraform state. If an environment file is
materialized on the host, restrict its permissions and never commit it.

### 11.5 Terraform workflow

Typical local workflow:

``` bash
terraform fmt -recursive
terraform init
terraform validate
terraform plan
terraform apply
```

The pipeline should run formatting, validation, and plan checks.
Production-like applies should require approval. Do not automatically
destroy the public demo environment while it is under evaluation.

## 12. Docker Compose blueprint

Repository layout:

``` text
.
├── application/
│   ├── config/
│   ├── accounts/
│   ├── organization/
│   ├── documents/
│   ├── audit/
│   ├── core/
│   ├── management/commands/seed_demo.py
│   ├── templates/
│   ├── static/
│   ├── manage.py
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── pyproject.toml
│   └── Dockerfile
├── deploy/
│   ├── compose.yaml
│   ├── Caddyfile
│   └── .env.example
├── infrastructure/
├── .github/
│   └── workflows/
├── docs/
└── README.md
```

Compose services:

-   `proxy`: publishes host 80 and 443; depends on web readiness.
-   `web`: Django + Gunicorn; internal only.
-   `db`: PostgreSQL; internal only; persistent volume.

Use health checks and restart policies. Do not use development server
settings in the deployed environment. Configure Django `DEBUG=False`,
allowed hosts, trusted CSRF origins, secure cookies, and production
settings.

Use a dedicated non-root user in the application image. Keep database
credentials separate from Django's `SECRET_KEY` and AWS credentials. Do
not put credentials in the image.

Run schema migrations as a controlled one-off `web` command. Then run the
idempotent `seed_demo` management command to create the fictitious areas
and users; credentials come from deployment secrets. Do not embed seed
credentials in migration files. Serve static assets with WhiteNoise.

## 13. CI/CD design

### 13.1 Pull-request CI

On pull request:

1.  Checkout source.
2.  Set up the selected Python version.
3.  Install locked dependencies.
4.  Run formatting/lint checks.
5.  Run static/security analysis selected for the project.
6.  Run unit tests.
7.  Run integration tests using a temporary PostgreSQL service.
8.  Build the Docker image.
9.  Run dependency audit (`pip-audit`) and container image vulnerability
    scan.

A PR must not deploy to the public demo environment. Use pytest and
pytest-django, Ruff, Bandit, and pip-audit. Integration tests use a
PostgreSQL service and mock S3 with `moto`. End-to-end coverage is a
documented role-based smoke checklist plus a post-deploy smoke script.

### 13.2 Main-branch deployment

After merge to the protected main branch and successful CI:

1.  Build an image tagged with the Git commit SHA.
2.  Authenticate to AWS using GitHub OIDC.
3.  Push the image to ECR.
4.  Invoke SSM on the EC2 instance.
5.  Pull the new image.
6.  Run database migrations as a controlled one-off command.
7.  Run the idempotent `seed_demo` command.
8.  Restart/update the web service.
9.  Verify the health endpoint.
10. Report deployment status.

Use immutable image tags (commit SHA or release tag); do not deploy an
ambiguous `latest` tag. Preserve the previous known-good image tag to
support rollback.

### 13.3 Deployment safety

-   Do not run migrations concurrently from multiple app instances; the
    demo has one host, but use a one-off migration step.
-   Back up the database before risky schema changes.
-   If health checks fail, report failure and document rollback steps.
-   Do not automatically destroy infrastructure on a failed application
    deployment.
-   Restrict the GitHub OIDC role to the expected repository and
    branch/environment claims.

## 14. Security architecture and threat model

  ------------------------------------------------------------------------------------------
  Threat            Risk                      Mitigation                 Residual concern
  ----------------- ------------------------- -------------------------- -------------------
  IDOR / guessed or Unauthorized              Backend authorization on   Authorization bugs
  manipulated file  disclosure/deletion       every object request;      remain possible;
  UUID                                        scoped querysets; random   test all roles
                                              UUID                       

  Stolen session    Account takeover          HTTPS,                     Client malware and
  cookie                                      Secure/HttpOnly/SameSite   endpoint compromise
                                              cookies, session expiry,   
                                              CSRF protection, logout    
                                              invalidation               

  Disabled user     Continued access          Check active status on     Ensure every
  keeps open                                  every protected request;   protected path uses
  session                                     invalidate sessions as     middleware/policy
                                              cleanup                    

  Malicious upload  Stored malware or active  Allowlist,                 No malware scanning
                    content                   size/type/signature        in demo
                                              validation, safe download  
                                              headers, no inline         
                                              execution                  

  Public S3 bucket  Direct data exposure      Block Public Access,       Misconfiguration;
                                              restrictive bucket policy, validate with tests
                                              IAM role, TLS-only         

  Brute-force login Account                   Rate limiting, generic     Distributed attacks
                    compromise/availability   errors, monitoring         may need WAF/edge
                                                                         controls

  Audit tampering   Loss of accountability    No application             Host/DB
                                              update/delete path,        administrator can
                                              restricted DB permissions, alter local DB
                                              snapshots                  

  Public DB/backend Remote attack surface     Only 80/443 inbound; no    Host compromise
  ports                                       DB/Gunicorn host ports;    remains possible
                                              SSM access                 

  Secret leakage    Cloud/account compromise  OIDC, instance role,       Terraform state and
                                              secret store, no secrets   runtime host
                                              in Git/images/logs         require protection

  Cross-site        Session compromise/data   Django template escaping,  Carefully review
  scripting         manipulation              input validation, CSP,     any untrusted rich
                                              safe HTML handling         content

  CSRF              Unauthorized              Django CSRF middleware and Ensure exemptions
                    state-changing request    tokens                     are not introduced
                                                                         casually

  Denial of service Resource exhaustion       20 MB app limit, proxy     Single host has
  / large uploads                             request limits/timeouts,   finite capacity
                                              rate limiting              
  ------------------------------------------------------------------------------------------

### 14.1 Additional controls

-   Set `DEBUG=False`.
-   Configure `ALLOWED_HOSTS`.
-   Configure trusted CSRF origins.
-   Set `SECURE_SSL_REDIRECT=True` where proxy headers are correctly
    configured.
-   Configure HSTS only after HTTPS is verified.
-   Set `X-Content-Type-Options: nosniff`.
-   Use a considered Content Security Policy.
-   Set safe `Content-Disposition` for downloads.
-   Validate proxy headers and client IP extraction.
-   Keep dependencies and OS packages patched.
-   Run containers as non-root.
-   Limit container capabilities where practical.
-   Keep database and app ports private.
-   Do not expose Docker daemon or socket.

## 15. Scalability and evolution

### 15.1 Ten times more users and 1 TB of files

S3 can store 1 TB without tying storage capacity to EC2 disk size. The
first bottlenecks are more likely to be application CPU/memory,
concurrent downloads, and database load.

Evolution path:

1.  Move PostgreSQL to Amazon RDS PostgreSQL in private subnets.
2.  Move the application from one EC2 host to ECS Fargate or an Auto
    Scaling EC2 deployment.
3.  Place an Application Load Balancer in front of application
    tasks/instances.
4.  Store sessions in a shared durable session store or use a session
    strategy appropriate to multiple application instances. Do not rely
    on process-local sessions.
5.  Use S3 lifecycle policies and retention controls based on approved
    business rules.
6.  Add S3 transfer acceleration/CloudFront only if geographic delivery
    or download performance warrants it and only after reconsidering the
    requirement that all downloads pass through the application. A CDN
    design must preserve authorization.
7.  Add database indexes and query optimization based on observed
    workloads.
8.  Consider read replicas only if read load justifies them.
9.  Add malware scanning and asynchronous processing if operational
    needs require it.

### 15.2 Microsoft Entra ID

Integrate OpenID Connect with Entra ID. The identity provider
authenticates the user; the application maps the identity (stable
subject/object identifier and verified email as appropriate) to an
internal user record. Application roles, area membership, and file
authorization remain in the application database. Define provisioning,
deprovisioning, and role-mapping governance before enabling corporate
SSO.

### 15.3 Retention and automatic purge

Keep logical deletion in PostgreSQL. Add a retention deadline
(`purge_after`) and a scheduled worker/job that:

1.  Selects logically deleted records whose retention period has
    expired.
2.  Confirms policy and legal/operational holds.
3.  Deletes the S3 object.
4.  Records a purge audit event.
5.  Marks the object as purged or removes metadata only if policy
    permits.

S3 lifecycle rules alone cannot interpret an application database
`deleted_at` field. A database-aware workflow is required unless the
object-tagging design is explicitly introduced. Consider S3 versioning
and delete markers when defining physical purge semantics.

## 16. Operations, backup, and recovery

### 16.1 Database

For the demo:

-   Persist PostgreSQL data on an EBS-backed Docker volume.
-   Run a daily logical backup (`pg_dump`) to a protected S3 backup
    prefix, encrypted at rest, with 30-day retention.
-   Restrict backup access and treat EBS persistence as high availability
    only for the host lifetime, not as a backup.
-   Test restoration to a fresh database.
-   Retain audit rows indefinitely for the demo; logical file deletion
    retains S3 objects; no purge job is implemented.

For production, use RDS automated backups and point-in-time recovery,
with retention and cross-region requirements based on business needs.

### 16.2 Files

S3 is the durable file store and versioning is enabled. Document
recovery from accidental overwrite/deletion and the storage implications
of versions. Since the demo uses logical deletion and does not physically
delete objects, ordinary application deletion does not remove the S3
object. Production backup/replication requirements should be based on
RPO/RTO.

### 16.3 Recovery objectives

The demo target is a daily database backup with a 24-hour RPO and a
documented manual restoration procedure; no high-availability failover
commitment applies to the single-instance demo. State these as demo
assumptions rather than business requirements.

### 16.4 Monitoring

Monitor:

-   EC2 status checks.
-   CPU and memory (memory requires CloudWatch Agent).
-   Disk utilization.
-   Container restarts/health.
-   Django error rates and response behavior where instrumented.
-   S3 access errors.
-   Database connectivity.
-   Disk and backup job status.

Create a small number of useful CloudWatch alarms. Set CloudWatch log
retention to 30 days and avoid unlimited ingestion.

## 17. Cost model

Do not present an unverified fixed price as a guarantee. The technical
manual should include an approximate monthly estimate using the selected
AWS region, current AWS pricing, and stated usage assumptions.

Cost components:

-   EC2 instance-hours.
-   EBS storage and snapshots.
-   Public IPv4 address.
-   S3 storage, requests, and data transfer.
-   CloudWatch logs, metrics, and alarms.
-   ECR image storage.
-   Domain registration/DNS if applicable.
-   S3 Gateway VPC Endpoint charges, verifying current pricing.
-   Backup storage and outbound data transfer.

For the demo, use a small EC2 instance sized after testing Django +
PostgreSQL + proxy memory use. A `t3.small` may be adequate for light
evaluation traffic; `t3.medium` provides more headroom. Verify current
instance availability, burst-credit behavior, and regional pricing
before selecting. Do not add NAT Gateway, ALB, RDS Multi-AZ, or EKS
unless the architecture changes.

## 18. Implementation sequence

Implementation order:

### Stage 1 --- Foundation

-   Create repository and contribution workflow.
-   Create Django project and custom user model before initial
    migrations.
-   Add local Docker Compose with web and PostgreSQL, plus WhiteNoise.
-   Add pinned Bootstrap and HTMX assets.
-   Add Ruff, Bandit, pip-audit, pytest, and CI.
-   Add the `seed_demo` command skeleton and initial ER diagram.
-   Create project README and contribution workflow.

### Stage 2 --- Organization and identity

-   Implement fixed role choices, areas, manager-area relationships, and
    area-deactivation guards.
-   Implement Argon2id authentication, sessions, and `django-axes`
    throttling.
-   Implement administrator user/area management and last-admin guards.
-   Implement active-user and current-permission checks.
-   Add tests for role/area constraints.

### Stage 3 --- Authorization and files

-   Implement central policy service and scoped querysets.
-   Implement S3 adapter, versioned private bucket integration, and
    health-check bucket access.
-   Implement PDF/PNG/JPEG upload validation, metadata, and transactional
    audit handling.
-   Implement scoped list/search/pagination.
-   Implement authorized streamed downloads and consistent 404 policy.
-   Implement logical deletion.
-   Add denied-attempt audit events.
-   Test all role combinations and UUID manipulation.

### Stage 4 --- Audit and operations

-   Implement append-only audit views, filters, manager snapshot scope,
    and database trigger.
-   Implement structured logging, request IDs, and aggregate health
    checks.
-   Implement daily backup and restore scripts with 30-day retention.
-   Complete threat model and operational documentation.

### Stage 5 --- AWS and delivery

-   Run Terraform format, validation, and plan review; do not apply until
    explicitly approved.
-   Provision AWS with Terraform: IAM roles, S3, EC2, SSM, ECR,
    CloudWatch, networking, and S3 Gateway VPC Endpoint.
-   Deploy Docker Compose with SSM-injected secrets.
-   Configure domain/TLS and temporary `sslip.io` fallback only if needed.
-   Configure GitHub OIDC and CI/CD.
-   Verify public environment and role test scenarios.
-   Produce final PDFs and screenshots.

## 19. Architecture acceptance checklist

-   [ ] No public database or application server port.
-   [ ] Only Caddy ports 80/443 are published.
-   [ ] EC2 has an IAM instance role; no static AWS keys in application.
-   [ ] S3 blocks all public access.
-   [ ] Browser receives no S3 object URL.
-   [ ] Every file action calls centralized server-side authorization.
-   [ ] All role/scope cases in the requirement matrix are tested.
-   [ ] Disabled users are denied on the next protected request.
-   [ ] Role/area changes apply on the next protected request.
-   [ ] Area-at-upload is immutable; manager uploads have a null area and
      are owner/administrator-only.
-   [ ] Area deactivation is blocked while active home-area users remain.
-   [ ] Allowed uploads are exactly PDF, PNG, and JPEG up to 20 MB.
-   [ ] Logical deletion preserves metadata and S3 object.
-   [ ] Audit rows store actor-area snapshots, are append-only, and are
      protected by a database trigger.
-   [ ] Audit records include required fields and survive related record
      changes/deletion.
-   [ ] Login attempts are throttled and audited.
-   [ ] Health endpoint checks PostgreSQL and S3.
-   [ ] Structured logs include request IDs and exclude secrets.
-   [ ] Terraform state is remote, encrypted, versioned, and
    access-controlled.
-   [ ] CI runs checks/tests and deployment occurs only after success.
-   [ ] HTTPS is externally verified.
-   [ ] Backups and restoration are documented and tested.
-   [ ] Technical, user, and coordination documents are complete.
