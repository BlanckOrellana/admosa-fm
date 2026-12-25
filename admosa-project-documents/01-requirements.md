# ADMOSA Secure File Management Platform

## Requirements Specification

**Document type:** Functional and non-functional requirements\
**Source baseline:** *Proyecto Técnico de Evaluación -- Perfil
Arquitecto / Coordinador de Desarrollo*, ADMOSA, 25 October 2026\
**Status:** Implementation baseline for the demonstration environment\
**Language:** English, preserving the source specification's business
terminology where useful

------------------------------------------------------------------------

## 1. Purpose and source of truth

This document translates the technical evaluation PDF into an
implementation-oriented requirements baseline. It covers application
behavior, security, data, testing, deployment, architecture
documentation, coordination documentation, and delivery obligations.

The original evaluation document is authoritative for business rules and
required deliverables. Where it leaves a technical choice open, this
document records a proposed implementation assumption. Those assumptions
must be confirmed or revised in the architecture decision log (ADR log)
and technical manual.

The project is a web application in which each user can manage only the
files permitted by their role and organizational scope.

## 2. Project objectives

The solution must:

1.  Provide secure login using email and password.
2.  Allow users to upload files and list, download, and logically delete
    files within their authorization scope.
3.  Enforce authorization on the server for every protected operation.
4.  Support four roles and area-based access rules.
5.  Record an immutable, queryable history of security-relevant actions.
6.  Provide administrator-only user and area management.
7.  Be containerized and reproducible.
8.  Be deployed to an internet-accessible test environment over HTTPS.
9.  Include automated tests and a CI/CD pipeline that deploys only after
    quality checks pass.
10. Include architecture, operation, user, and coordination
    documentation sufficient for another team to understand, operate,
    and evolve the solution.

## 3. Users, roles, and organizational model

### 3.1 Roles

Every user has exactly one role. The application must support at least
these four roles:

  -----------------------------------------------------------------------
  Role                                Description
  ----------------------------------- -----------------------------------
  `STANDARD_USER`                     Standard user. Must belong to
                                      exactly one area.

  `AREA_MANAGER`                      Area manager / *jefe de área*. Must
                                      belong to exactly one area.

  `MANAGER`                           Manager / *gerente*. Manages one or
                                      more assigned areas; an area may
                                      have multiple managers.

  `ADMINISTRATOR`                     Administrator. Manages users and
                                      areas and has system-wide file and
                                      audit access.
  -----------------------------------------------------------------------

The business hierarchy is standard user → area manager → manager, within
each user's permitted scope. The administrator is a separate
system-administration role.

### 3.2 Organizational relationships

-   A standard user must belong to one active area.
-   An area manager must belong to one active area.
-   A manager must be assigned at least one area for normal operational
    use. The relationship between managers and areas is many-to-many.
-   An area may have multiple managers.
-   The administrator may have no area. The administrator's own uploaded
    files are stored without an area assignment.
-   Each user has exactly one role.
-   Areas and users can be activated or deactivated by an administrator.

### 3.3 Role and permission matrix

The following matrix reproduces the required business behavior.

  ---------------------------------------------------------------------------
  Action         Standard user  Area manager   Manager        Administrator
  -------------- -------------- -------------- -------------- ---------------
  Upload files   Yes            Yes            Yes            Yes

  View files     Own files only Own files and  Own files and  All files
                                files of       files in       
                                standard users managed areas, 
                                in own area    including area 
                                               managers'      
                                               files          

  Download files Own files only Own files and  Own files and  All files
                                files of       files in       
                                standard users managed areas, 
                                in own area    including area 
                                               managers'      
                                               files          

  Delete files   Own files only Own files only Own files and  All files
                                               files in       
                                               managed areas, 
                                               including area 
                                               managers'      
                                               files          

  View audit     No             No             Own history    All history
  history                                      and history of 
                                               users in       
                                               managed areas  

  Manage users   No             No             No             Yes

  Manage areas   No             No             No             Yes
  ---------------------------------------------------------------------------

Important interpretation: the area manager can view and download files
of standard users in their area, but may delete only their own files. A
manager can view, download, and delete files in assigned areas,
including files uploaded by area managers. The administrator has
system-wide access.

### 3.4 File-area assignment

-   A file's area is the owner's area **at the time of upload**.
-   The file's area assignment is immutable after upload for purposes of
    authorization.
-   If a user changes area, previously uploaded files remain associated
    with the original area.
-   Administrator-uploaded files are not assigned to an area.
-   A manager's access is limited to the areas currently assigned to
    that manager.

## 4. Functional requirements

### FR-001 --- Authentication

-   Users must sign in using email and password.
-   Users must be able to sign out.
-   Passwords must never be stored in plaintext.
-   The application must use a secure password hashing algorithm
    supported by the chosen framework.
-   Failed login attempts must be recorded in the audit history.
-   Login attempts must be rate-limited or throttled.
-   A disabled user must not be able to use the application.
-   The application must invalidate or reject sessions belonging to
    disabled users.
-   The application must apply current role and area permissions on the
    next protected action after a role, area, or managed-area change.
    The user must not need to sign in again for changes to take effect.

### FR-002 --- File upload

-   All four roles may upload files.
-   Maximum file size: **20 MB per file**.
-   The implementation must define and document an allowed file-type
    policy.
-   File size, extension, MIME type, and file signature/content must be
    validated server-side. Client-side validation is supplementary only.
-   The backend must generate a unique, non-sequential, unguessable file
    identifier (UUID or equivalent).
-   The original filename is metadata for display; it must not be
    trusted as a storage path.
-   The backend determines the owner and area; clients must not be
    allowed to assign another user's owner ID or arbitrary area ID.
-   Files must be stored in controlled storage. Physical paths and
    direct storage URLs must not be exposed to the browser.
-   File metadata must be persisted in the relational database.
-   Upload actions must be recorded in the audit history.

### FR-003 --- File listing and search

-   Users must see only files within their authorization scope.
-   The listing must support searching by original filename.
-   The listing must be paginated.
-   Deleted files must not appear as available files.
-   The backend must apply authorization filtering before pagination,
    counts, or search results are returned. It is not sufficient to hide
    unauthorized rows in the frontend.

### FR-004 --- File download

-   Every download must pass through the application backend.
-   The application must authenticate the request, retrieve file
    metadata, evaluate the user's current authorization, verify the file
    is not logically deleted, and only then retrieve the object from S3.
-   No direct S3 URL or presigned download URL may be returned to the
    browser for this implementation.
-   The application should stream the object to the browser rather than
    loading large files entirely into application memory.
-   Successful downloads must be audited.
-   Attempts to download files outside the user's scope must be denied
    and audited.

### FR-005 --- File deletion

-   Deletion is logical.
-   A deleted file becomes unavailable to all users through the
    application.
-   The file record must retain who deleted it and when.
-   The original object must remain in S3 unless a separately approved
    retention/purge process is introduced.
-   Deletion must be audited.
-   Attempts to delete files outside the user's scope must be denied and
    audited.
-   Deletion authorization follows the role matrix, not merely file
    ownership or frontend visibility.

### FR-006 --- User administration

Administrator-only functionality must support:

-   Creating users.
-   Editing users.
-   Assigning exactly one role.
-   Assigning an area where required by the role.
-   Assigning one or more managed areas to managers.
-   Activating and deactivating users.
-   Preventing an administrator from deactivating themselves.
-   Preventing an administrator from changing their own role.

When a user is deactivated, access must be denied immediately on the
next request, even if the user has an open browser session. Their files
and audit history must be retained.

### FR-007 --- Area administration

Administrator-only functionality must support:

-   Creating areas.
-   Editing areas.
-   Activating areas.
-   Deactivating areas.

The implementation must define how deactivation affects assignment and
future uploads. Recommended assumption: a deactivated area cannot be
newly assigned or used for new uploads, while historical files and audit
records remain intact. Existing users assigned to a deactivated area
must be reviewed/reassigned by an administrator; they must not silently
gain access to another area.

### FR-008 --- Audit history

The system must record at least:

-   Successful login.
-   Failed login.
-   Logout.
-   File upload.
-   File download.
-   File deletion.
-   Denied access attempt when a user attempts to download or delete a
    file outside their permitted scope.

Each audit entry must store:

-   Date and time.
-   Action type.
-   User who performed the action, when identifiable.
-   A durable user identity snapshot sufficient to interpret the record
    after a user is changed or deleted.
-   Affected file, when applicable.
-   A durable file identity/name snapshot sufficient to interpret the
    record after a file is changed or deleted.
-   Source IP address.

Additional useful fields are request/correlation ID, outcome, reason
code, and user-agent. Do not store passwords, session identifiers,
access tokens, or file contents in audit records.

Audit history requirements:

-   The application must not provide a way to edit or delete audit
    entries.
-   Audit records must remain readable if the corresponding user or file
    is later changed or deleted.
-   The manager may see their own audit history and the history of users
    in their managed areas.
-   The administrator may see all audit history.
-   Standard users and area managers may not access the audit-history
    screen.
-   The history screen must filter by action type and paginate results.
-   Authorization must be applied before filtering and pagination.

### FR-009 --- Error handling

-   Error messages must be understandable to users.
-   Errors must not disclose internal paths, SQL, stack traces,
    credentials, S3 keys, infrastructure details, or other sensitive
    implementation information.
-   Unauthorized and nonexistent file identifiers should not reveal
    whether a protected file exists. A consistent not-found or
    access-denied policy should be selected and documented.
-   Detailed diagnostic information belongs in server-side logs,
    correlated by request ID.

### FR-010 --- Health endpoint and observability

-   The application must expose a health/status endpoint.
-   The health check must verify database connectivity and storage
    availability.
-   Logs must be structured and include a request/correlation
    identifier.
-   Logs must not include passwords, cookies, session IDs, authorization
    headers, or file contents.
-   Application and infrastructure logs must be available for
    operational troubleshooting.

## 5. Non-functional requirements

### NFR-001 --- Security

-   Passwords must be stored using a secure one-way password hash.
-   Secrets and credentials must be supplied through environment
    configuration or an approved secret-management mechanism; they must
    not be committed to source control.
-   Login attempts must be rate-limited.
-   Appropriate HTTP security headers must be configured.
-   Sessions must be invalidatable on logout and when a user is
    disabled.
-   All authorization decisions must occur server-side.
-   S3 objects must be private and accessible only through the
    application role.
-   Production-like deployment must use HTTPS.
-   The application must protect state-changing browser requests against
    CSRF.
-   Upload validation must be performed server-side.

### NFR-002 --- Technology choice

The implementation may use any suitable language, framework, library,
and database engine. The chosen technology must be justified.

Approved architectural direction for this project:

-   Python and Django for the server-rendered web application,
    authentication, sessions, ORM, and migrations.
-   HTMX for partial-page interactions without a separate SPA.
-   Bootstrap for responsive presentation.
-   PostgreSQL for relational persistence.
-   Amazon S3 for file objects.
-   Docker Compose for the single-host demonstration deployment.
-   Terraform for AWS infrastructure provisioning.

### NFR-003 --- Data model and migrations

The model must represent:

-   Users.
-   Roles.
-   Areas.
-   Areas managed by managers.
-   Files and file metadata.
-   Audit history.

Database schema changes must be represented by version-controlled
migrations.

### NFR-004 --- Maintainability

-   Separate responsibilities by application/domain module.
-   Centralize authorization rules in one service/policy layer.
-   Adding a role should not require duplicating permission logic across
    every view or template.
-   Templates may hide unavailable actions for usability, but this must
    never be the security boundary.
-   Configuration must be environment-driven.
-   Business rules must be documented and tested.

### NFR-005 --- Testing

-   Unit tests must cover authorization rules.
-   Integration tests must exercise the API/views with every role.
-   Tests must include attempts to access files outside a user's scope,
    including attempts using a known or manipulated UUID.
-   Tests must cover the special area-manager delete restriction.
-   Tests must cover manager scope across multiple assigned areas.
-   Tests must cover administrator behavior.
-   Tests must cover disabled-user access and permission changes taking
    effect on the next request.
-   Tests must cover logical deletion and audit retention.
-   Tests must cover upload validation and the 20 MB limit.
-   Tests must cover audit filtering and pagination.
-   Tests must use fictitious data only.

### NFR-006 --- CI/CD

A pipeline must run for code changes and must:

1.  Install dependencies reproducibly.
2.  Run formatting/linting or equivalent static checks.
3.  Run security/static analysis as selected.
4.  Run unit tests.
5.  Run integration tests.
6.  Build the application container image.
7.  Deploy automatically to the test environment only when all required
    checks pass.

The repository must show a branch and pull-request workflow, even if one
person performs the review.

### NFR-007 --- Reproducible deployment

-   The application must be packaged in containers.
-   Docker Compose must define the demo runtime.
-   AWS infrastructure must be reproducible using Terraform.
-   The environment must be recreatable from documented instructions.
-   Database migrations must run as a controlled deployment step.
-   Persistent database data must not be stored only in the disposable
    container filesystem.

### NFR-008 --- Observability

-   Structured application logs.
-   Request/correlation ID.
-   Health endpoint checking PostgreSQL and S3.
-   Infrastructure/application monitoring sufficient to diagnose
    failures.

### NFR-009 --- Test data

-   Use fictitious users, areas, filenames, and documents only.
-   Do not upload personal or real company documents to the evaluation
    environment.

## 6. Required test fixtures

At minimum, provide:

-   Five test users: one for each role, plus a second standard user in a
    different area.
-   At least two areas.
-   At least one manager assigned to one or more areas.
-   At least one area manager and standard user in the same area.
-   At least one standard user in another area to demonstrate isolation.

Recommended fixture:

  -------------------------------------------------------------------------------------
  User                                  Role                    Area / managed areas
  ------------------------------------- ----------------------- -----------------------
  `standard.finance@example.test`       Standard user           Finance

  `area.manager.finance@example.test`   Area manager            Finance

  `manager.operations@example.test`     Manager                 Operations and/or
                                                                Finance

  `admin@example.test`                  Administrator           None required

  `standard.hr@example.test`            Standard user           HR
  -------------------------------------------------------------------------------------

The exact fixture relationships should deliberately demonstrate both
permitted and denied cases. Credentials must be fictitious, documented
for evaluators, and changed from any development defaults before public
deployment.

## 7. File and storage constraints

-   Maximum size is 20 MB per file.
-   The allowed file types must be explicitly chosen and documented.
-   Validate extension, declared content type, and actual file signature
    where practical.
-   Generate a random UUID for the application file ID.
-   Use an opaque S3 object key generated by the backend; do not use a
    client-supplied path.
-   Keep original filename, owner, upload-time area, size, content type,
    upload time, deletion time, and deleting actor as database metadata.
-   S3 bucket must block public access.
-   Browser downloads must be proxied/streamed through the backend after
    authorization.
-   Logical deletion must not immediately remove the S3 object.

## 8. Required architecture and design documentation

The technical manual must be a PDF and include all of the following.

### 8.1 Architecture diagrams

Provide:

1.  **System context diagram** showing users, the application, and
    external AWS services.
2.  **Container diagram** showing frontend presentation, backend
    application, database, storage, and supporting services.
3.  **Backend component diagram** showing major Django
    modules/components and their responsibilities.
4.  **Deployment diagram** for the test environment, including AWS
    networking, EC2, Docker Compose containers, S3, CloudWatch, and IAM
    relationships.
5.  **Sequence diagram: login**, including credential validation,
    session creation, and audit recording.
6.  **Sequence diagram: file download**, including authentication,
    metadata lookup, authorization check, S3 retrieval, audit recording,
    and response streaming.

Use C4 or an equivalent clear notation.

### 8.2 Architecture Decision Records

At least five ADRs are required. Each must include:

-   Context.
-   Options evaluated.
-   Decision.
-   Consequences.

The minimum topics are:

1.  Technology selection.
2.  File storage.
3.  Session management.
4.  Authorization model.
5.  Deployment strategy.

Additional ADRs are encouraged for database selection, audit
immutability, frontend approach, and infrastructure-as-code strategy.

### 8.3 Threat model

Identify principal risks, including at minimum:

-   Unauthorized access to another user's files.
-   File ID manipulation / IDOR.
-   Session theft or misuse.
-   Malicious file uploads.
-   Public or unintended S3 access.
-   Brute-force login attempts.
-   Unauthorized modification of audit history.
-   Exposure of database or administrative ports.
-   Credential/secret leakage.

For each threat, document impact, mitigation, residual risk, and any
operational control.

### 8.4 Evolution scenarios

Explain how the architecture would evolve, without requiring
implementation, for:

1.  Ten times the users and 1 TB of stored files.
2.  Corporate login using Microsoft Entra ID.
3.  Retaining logically deleted files for a defined period and
    automatically purging them.

### 8.5 Operations

Document:

-   Database backup and recovery.
-   File backup and recovery.
-   Monitoring and alerting.
-   Health checks.
-   Log retention and access.
-   Approximate monthly production infrastructure cost and assumptions.
-   Deployment and rollback approach.

## 9. Required coordination documentation

Assume a team consisting of:

-   Two backend developers.
-   One frontend developer.
-   One QA analyst.

Prepare:

### 9.1 Work plan

-   Backlog expressed as user stories.
-   Acceptance criteria for each story.
-   Estimates.
-   Distribution across two-week sprints.
-   Dependencies between stories.
-   Work that can proceed in parallel.
-   Main schedule and delivery risks.

### 9.2 Contribution guide

Define:

-   Branching workflow.
-   Commit-message convention.
-   Pull-request process.
-   Review checklist.
-   Definition of Done.

The repository history must show branches and pull requests, even if the
candidate is the only reviewer.

### 9.3 Test strategy

Define:

-   What is tested at unit, integration, and end-to-end levels.
-   Who is responsible for each test level.
-   Conditions required before deployment to the test environment.

### 9.4 Developer onboarding

Provide a guide that allows a new developer to run the project locally
in under 30 minutes.

## 10. Required delivery artifacts

The candidate must deliver:

1.  Git repository link containing source code, commit history, and pull
    requests.
2.  README with local installation/execution instructions and
    test-environment URL.
3.  Database migrations, including the test users and areas.
4.  Automated tests and CI/CD pipeline configuration.
5.  Publicly accessible HTTPS test environment, deployed by the pipeline
    and kept available until the evaluation process concludes.
6.  Technical manual PDF containing architecture, technologies, all
    diagrams, ADRs, threat model, evolution scenarios, operations, ER
    diagram, permission model, environment variables,
    installation/deployment instructions, and assumptions.
7.  User manual PDF containing access instructions, test users, and
    role-specific instructions for uploading, listing, downloading,
    deleting files, viewing audit history, and administering
    users/areas, with screenshots.
8.  Coordination plan PDF containing work plan, contribution guide, test
    strategy, and onboarding guide. The backlog may additionally be
    delivered as a spreadsheet or project-management artifact.

Submission instructions in the source evaluation:

-   Send repository link, test-environment link, and the three PDFs to
    `pamela.selman@admosa.com`.
-   Email subject: `Prueba técnica Arquitecto – [tu nombre]`.
-   If the repository is private, grant access to that same address.

## 11. Live review expectations

The evaluation review is 90 minutes and has four parts:

1.  Architecture presentation --- 20 minutes. Demonstrate the
    application with different roles.
2.  Decision defense --- 25 minutes. Explain ADRs, threat model, and
    evolution scenarios, including changed requirements.
3.  Code review --- 25 minutes. Review a pull request containing
    intentional defects and explain review comments.
4.  Coordination --- 20 minutes. Explain the work plan and respond to
    scenarios such as a delayed critical story or technical
    disagreement.

The environment must be available before the review. The candidate
should be able to explain all code and decisions.

## 12. Assumptions and items requiring confirmation

The source specification leaves some implementation details to the
candidate. Record final decisions in the technical manual and ADR log.

Proposed assumptions:

-   Django server-rendered templates with HTMX and Bootstrap; no
    separate SPA is required.
-   PostgreSQL is the system of record for users, areas, file metadata,
    and audit history.
-   S3 stores file bytes; the browser never receives direct S3 object
    URLs.
-   The backend streams file downloads after authorization.
-   Files use opaque UUID-based application IDs and independently
    generated S3 object keys.
-   Logical deletion preserves S3 objects. A future purge workflow is
    separate.
-   The allowed file-type list is deliberately narrow and documented.
-   The demo uses one EC2 host with Docker Compose; it is not designed
    for high availability.
-   PostgreSQL runs as a container with persistent storage for the demo.
    A managed database is a production evolution option.
-   Administrator-uploaded files have no area.
-   Audit entries use snapshots so that history remains interpretable
    after user/file changes or deletion.
-   User and permission state is checked on each protected request to
    meet immediate-change requirements.

Open questions to record rather than silently assume:

-   Exact allowed file types.
-   Whether deactivating an area must be blocked while users remain
    assigned to it, or whether reassignment is required first.
-   Whether the administrator's audit history includes system-generated
    events without an authenticated actor.
-   Exact audit retention period.
-   Whether deleted objects are retained indefinitely in the demo or
    purged after evaluation.
-   Whether the test URL will use a purchased domain or a temporary DNS
    arrangement.
