# Project Instructions for the Implementation Agent

## ADMOSA Secure File Management Platform

**Purpose:** Instructions and project brief for an implementation agent\
**Primary requirements reference:**
[`01-requirements.md`](./01-requirements.md)\
**Architecture reference:**
[`03-architecture-proposal.md`](./03-architecture-proposal.md)\
**Decision record:**
[`04-architecture-decision-log.md`](./04-architecture-decision-log.md)

------------------------------------------------------------------------

## 1. Project goal

Build a working, secure, internet-accessible demonstration of a
file-management platform for ADMOSA. Users must be able to manage files
according to their application role and organizational area. The
platform must demonstrate sound architecture, secure implementation,
reproducible AWS infrastructure, automated testing, and professional
technical coordination.

The deliverable is not merely a working CRUD application. It is a
technical evaluation for an **Architect / Development Coordinator**
position. The evaluator is assessing how the candidate thinks, makes
trade-offs, organizes development, assures quality and security,
prepares a system for production, and coordinates a team.

The architecture and documentation carry weight comparable to the code.
Build the solution so that its design can be explained and defended.

## 2. Evaluation context

The source evaluation describes a platform with:

-   Email/password login.
-   File upload, listing, download, and logical deletion.
-   Four roles: standard user, area manager (*jefe de área*), manager
    (*gerente*), and administrator.
-   Area-scoped access and manager-to-area assignments.
-   Administrator-only user and area administration.
-   Audit history for authentication and file/security events.
-   Server-side authorization, including protection against manipulated
    IDs and URLs.
-   A maximum upload size of 20 MB.
-   Search and pagination.
-   Containerized and reproducible deployment.
-   Unit and integration tests.
-   CI/CD that deploys to the test environment only when checks pass.
-   Public HTTPS test deployment.
-   Architecture, security, operations, coordination, and user
    documentation.

Read `01-requirements.md` before implementation. It is the detailed
requirement baseline and should be treated as the source of truth for
functional behavior and deliverables.

## 3. Technology and implementation direction

Use the approved architecture unless a material technical blocker is
found:

-   **Backend/web framework:** Python + Django.
-   **Frontend:** Django templates + HTMX + Bootstrap.
-   **Database:** PostgreSQL.
-   **Object storage:** Amazon S3, accessed through the backend using
    `boto3`.
-   **Runtime:** Docker Compose on a single Ubuntu EC2 instance.
-   **Reverse proxy and TLS:** Caddy.
-   **Infrastructure as Code:** Terraform.
-   **CI/CD:** GitHub Actions, Amazon ECR, and AWS Systems Manager
    (SSM).
-   **Observability:** CloudWatch and structured application logs.

Do not introduce React, Angular, Node.js, Kubernetes, microservices, API
Gateway, or an external identity provider unless a documented
requirement or technical constraint justifies the added complexity. The
frontend is a server-rendered business application; HTMX provides
focused partial-page updates without a separate SPA.

Django's built-in authentication, password hashing, session framework,
CSRF protection, ORM, migrations, and admin capabilities should be used
rather than reimplemented. Application-specific role and area
authorization must still be implemented explicitly.

## 4. Scope

### 4.1 In scope

-   Working login/logout and session lifecycle.
-   Custom Django user model and role/area relationships.
-   Centralized authorization service.
-   User and area administration for administrators.
-   Secure upload, listing, search, pagination, download, and logical
    deletion.
-   Private S3 bucket integration.
-   Audit event creation and role-scoped audit viewing.
-   Health endpoint that checks database and storage.
-   Responsive user interface using Bootstrap and HTMX.
-   Automated unit and integration tests.
-   Dockerfiles and Docker Compose.
-   Terraform for AWS infrastructure.
-   HTTPS deployment accessible over the internet.
-   GitHub Actions CI/CD.
-   Technical, user, and coordination documentation.
-   Fictitious test users, areas, and files.

### 4.2 Out of scope for the demo

Unless later approved, do not implement:

-   Multi-region or multi-AZ high availability.
-   Kubernetes or a microservice architecture.
-   A separate SPA or mobile application.
-   Microsoft Entra ID integration.
-   A production-grade malware-scanning pipeline.
-   Automatic retention/purge jobs.
-   Enterprise data-loss prevention or classification.
-   Direct browser-to-S3 uploads or downloads.
-   A production-scale multi-instance deployment.

These are potential evolution scenarios to document, not requirements to
build now.

## 5. Non-negotiable implementation principles

1.  **Server-side authorization is mandatory.** Never rely on hidden
    buttons, disabled controls, client-side role checks, or UUID
    secrecy.
2.  **Every protected operation must use current user and permission
    state.** Changes to role, area, managed areas, or active status must
    affect the next protected request.
3.  **The browser must not receive S3 object URLs or physical storage
    paths.** Downloads pass through Django after authorization.
4.  **The application determines ownership and area.** Never trust owner
    or area IDs supplied by the client.
5.  **Deletion is logical.** Preserve file metadata and the S3 object in
    the demo.
6.  **Audit history is append-only from the application's perspective.**
    No UI or endpoint may edit or delete audit events.
7.  **Do not log secrets.** Never log passwords, cookies, session IDs,
    tokens, authorization headers, or file contents.
8.  **Use fictitious data only.**
9.  **Infrastructure and deployment must be reproducible.**
10. **Document trade-offs.** Keep the solution proportionate to a demo
    and explain where the architecture would change for production.

## 6. Required behavior and implementation priorities

Use `01-requirements.md` for the full specification. The following areas
deserve particular attention.

### 6.1 Authorization edge cases

Implement and test all of these:

-   Standard user: own files only.
-   Area manager: own files plus files belonging to standard users in
    the same area; may delete only their own files.
-   Manager: own files plus files in assigned areas, including area
    managers' files; may view, download, and delete within those managed
    areas.
-   Administrator: all files and all audit history; may manage users and
    areas.
-   Manager: audit history for self and users in managed areas.
-   Standard user and area manager: no audit-history access.
-   User area changes: old files remain associated with their
    upload-time area.
-   Manager area-assignment changes: new permissions apply on the next
    request.
-   Disabled user: next protected request is denied, even with an
    existing session.
-   Administrator: cannot deactivate themselves or change their own
    role.
-   File UUID manipulation: must not bypass authorization.
-   Deleted file: unavailable to every role through the application.

Centralize these rules in a policy/service layer. Views should call that
layer; templates should only reflect the result for usability.

### 6.2 Authentication and sessions

Use Django's authentication and session framework. Use a custom user
model from the beginning, with email as the unique login identifier. Use
secure password hashing and database-backed sessions.

For each protected request, ensure the authenticated user is still
active and evaluate current authorization from the database. Do not
treat a role or area value stored in a long-lived session as
authoritative.

Configure secure cookie attributes in the HTTPS environment, CSRF
protection, session expiration, and login throttling.

### 6.3 File lifecycle

The file metadata record is authoritative for ownership, area-at-upload,
and logical deletion. Generate a random application UUID and a separate
opaque S3 key. Validate size, extension, declared MIME type, and file
signature where practical. Set a documented allowlist.

Download sequence:

1.  Authenticate the user.
2.  Load file metadata.
3.  Check that it is not logically deleted.
4.  Evaluate authorization.
5.  Retrieve the S3 object.
6.  Record the successful download.
7.  Stream the content to the client.

For denied download/delete attempts, record the denial without
disclosing protected file details to the user.

### 6.4 Audit

Record the required events. Store immutable snapshots of actor identity
and file identity/name so that history remains interpretable after
user/file changes or deletion. Include source IP and timestamp. Add
request ID and outcome where practical.

Do not make the audit model editable through Django Admin. Restrict
database/application operations so the normal application path can
insert but not update/delete audit events. Document the residual risk
that a host/database administrator can still alter data unless stronger
external immutable retention is introduced.

## 7. Delivery expectations

The final result must satisfy the deliverables in `01-requirements.md`:

-   Source repository with commits and pull requests.
-   README and local setup instructions.
-   Database migrations and fictitious seed data.
-   Automated tests and CI/CD.
-   Public HTTPS test environment.
-   Technical manual PDF.
-   User manual PDF with screenshots.
-   Coordination plan PDF.
-   Architecture diagrams, ER diagram, permission model, ADRs, threat
    model, evolution scenarios, operations, environment variables, and
    assumptions.

The four Markdown planning documents are working inputs for
implementation; they do not replace the final PDFs required by the
evaluation.

## 8. Agent workflow and quality expectations

Before writing application code:

1.  Read all four project documents.
2.  Inspect the repository and identify existing conventions.
3.  Summarize the proposed implementation plan and any conflicts.
4.  Confirm the Django version, Python version, PostgreSQL version,
    Terraform version, and AWS region as explicit project choices.
5.  Create the project skeleton and local Docker Compose environment.
6.  Implement in small, testable increments.
7.  Keep migrations committed.
8.  Add tests with each business rule.
9.  Do not proceed to public deployment until security and authorization
    tests pass.

For every meaningful change:

-   Keep code focused and readable.
-   Add or update tests.
-   Run formatting, linting, static checks, and tests.
-   Update documentation when behavior or architecture changes.
-   Use a branch and pull request, even for a solo implementation.
-   Do not silently change a requirement. Record ambiguities and propose
    an assumption.

## 9. Definition of Done

A feature is Done only when:

-   Its acceptance criteria are met.
-   Server-side authorization is implemented where applicable.
-   Relevant unit and integration tests pass.
-   Errors do not leak internal details.
-   Logs do not contain secrets or sensitive content.
-   Database migrations are included.
-   The user interface is usable and consistent.
-   Documentation is updated.
-   CI passes.
-   The feature is deployable through the documented process.

## 10. Completion and handoff

At completion, provide:

-   A concise implementation summary.
-   Repository structure and key design choices.
-   Commands to run locally and deploy.
-   Test results and known limitations.
-   Deployed test URL.
-   Test accounts and credentials through an appropriate secure handoff
    method (do not commit real secrets).
-   Links/paths to the final technical, user, and coordination manuals.
-   Any remaining risks or decisions requiring human confirmation.

Do not claim deployment, tests, or infrastructure creation succeeded
unless the corresponding command or tool result confirms it.
