# ADMOSA Secure File Management Platform

## Application Specification: Backend, Frontend, Endpoints, Flows, and Django Constraints

**Document type:** Implementation specification\
**References:** `01-requirements.md`, `02-project-instructions.md`,
`03-architecture-proposal.md`, `04-architecture-decision-log.md`\
**Status:** Implementation baseline derived from ADR-015\
**Scope:** Django application structure, data contracts, HTTP endpoints,
templates, page elements, user flows, and framework constraints

------------------------------------------------------------------------

## 1. Purpose and authority

This specification translates the requirements and architecture into the
implementation contract for the Django application. It does not replace
the requirements baseline or ADR log.

Authority order:

1. `01-requirements.md` for business behavior and deliverables.
2. `04-architecture-decision-log.md`, especially ADR-015, for resolved
   technical decisions.
3. `03-architecture-proposal.md` for architecture and deployment.
4. This document for concrete Django structure, endpoints, templates,
   forms, and flows.

If this specification conflicts with a requirement or accepted ADR,
update this document rather than silently changing behavior.

------------------------------------------------------------------------

## 2. Implementation baseline summary

| Area | Baseline |
|---|---|
| Language and framework | Python 3.12, Django 5.2 LTS |
| Frontend | Django templates, HTMX, Bootstrap, local pinned assets, WhiteNoise |
| Database | PostgreSQL 16, Django ORM and migrations |
| Object storage | Private Amazon S3, versioning, SSE-S3, `boto3` |
| Runtime | Gunicorn, Docker Compose, Caddy TLS, one Ubuntu 24.04 EC2 host |
| Authorization | Centralized `core/authorization.py` policy service |
| Authentication | Custom email user, Argon2id, database-backed sessions, `django-axes` |
| Audit | Append-only `AuditEvent` with snapshots and PostgreSQL guard trigger |
| File policy | PDF, PNG, JPEG only; maximum 20 MB; magic-byte validation |
| Errors | Generic user-facing errors; file operations return consistent 404 |
| Identifiers | `FileRecord.id` is a random UUID; S3 keys are opaque backend-generated values |
| Deployment | GitHub Actions, OIDC, ECR commit-SHA tags, SSM, Terraform remote state |

### 2.1 Demo fixture data

`seed_demo` creates three active areas and five active fictitious users:

| Area | User | Role | Home area | Managed areas |
|---|---|---|---|---|
| Finance | `standard.finance@example.test` | `STANDARD_USER` | Finance | None |
| Finance | `area.manager.finance@example.test` | `AREA_MANAGER` | Finance | None |
| Operations | `manager.operations@example.test` | `MANAGER` | None | Finance, Operations |
| HR | `standard.hr@example.test` | `STANDARD_USER` | HR | None |
| None | `admin@example.test` | `ADMINISTRATOR` | None | None |

The command is idempotent by area name and user email. It reads
`DEMO_USER_PASSWORD` and `DEMO_ADMIN_PASSWORD` from the environment and
never logs them. Existing users retain their password unless
`--reset-passwords` is supplied.

------------------------------------------------------------------------

## 3. Requirement traceability

| Requirement | Primary implementation modules | Verification focus |
|---|---|---|
| FR-001 Authentication | `accounts/services.py`, `core/middleware.py`, `accounts/views.py` | Login/logout, throttling, disabled sessions, current permissions |
| FR-002 Upload | `documents/services.py`, `documents/storage.py`, `documents/forms.py` | Size/type/magic validation, UUID/key generation, owner/area assignment |
| FR-003 Listing | `core/authorization.py`, `documents/views.py` | Scope before search and pagination, deleted exclusion |
| FR-004 Download | `documents/services.py`, `documents/views.py` | Server-side authorization, streaming, audit, no S3 URL |
| FR-005 Deletion | `documents/services.py` | Logical delete, owner/deleter retention, denied audit |
| FR-006 User admin | `accounts/services.py`, `accounts/forms.py`, `accounts/views.py` | Role/area invariants, self and last-admin guards |
| FR-007 Area admin | `organization/services.py`, `organization/forms.py`, `organization/views.py` | Activation/deactivation guard, no new assignments to inactive areas |
| FR-008 Audit | `audit/models.py`, `audit/services.py`, `audit/views.py` | Snapshots, append-only, role scope, filter before pagination |
| FR-009 Errors | `core/middleware.py`, templates | Generic errors, no internal disclosure, consistent 404 |
| FR-010 Health/logs | `core/health.py`, `core/logging.py`, `core/middleware.py` | DB/S3 health, request ID, secret-free logs |
| NFR-001 Security | `config/settings/`, `core/authorization.py` | CSRF, secure cookies, server authorization, private S3 |
| NFR-002–004 Maintainability | App boundaries, central policy, forms, migrations | No duplicated permission logic |
| NFR-005 Testing | App `tests/` packages | Unit policy tests, integration role tests, IDOR tests |
| NFR-006–008 Delivery | `.github/workflows/`, `deploy/`, `infrastructure/` | CI/CD, Compose, Terraform, observability |
| NFR-009 Test data | `seed_demo` and test factories | Fictitious data only |

------------------------------------------------------------------------

## 4. Django implementation structure

### 4.1 Project and apps

| Module | Responsibility |
|---|---|
| `config` | Split settings, root URL configuration, WSGI entry point |
| `accounts` | Custom user, authentication views, user administration, user services/forms |
| `organization` | Areas, manager-area assignments, area administration |
| `documents` | File metadata, upload/list/download/delete views and services, S3 adapter |
| `audit` | Append-only audit model, audit writer, scoped audit listing |
| `core` | Authorization policy, middleware, logging, health, shared mixins, context processors |

### 4.2 Main service/component responsibilities

| Component | Inputs/outputs and behavior |
|---|---|
| `core.authorization.AuthorizationService` | Evaluates current user, file, audit, and admin permissions; builds scoped querysets |
| `accounts.services.UserAdministrationService` | Creates/edits users, validates role/area invariants, applies self and last-admin guards |
| `organization.services.AreaAdministrationService` | Creates/edits areas, validates unique names and deactivation constraints |
| `documents.services.FileService` | Validates uploads, orchestrates S3 upload, metadata/audit transaction, download authorization, logical deletion |
| `documents.storage.StorageService` | Isolates `boto3` calls: `put_object`, `get_object`, `head_bucket`; never exposes keys or URLs |
| `audit.services.AuditService` | Creates append-only events with snapshots, request ID, source IP, outcome, and reason |
| `core.health.HealthService` | Checks Django process, PostgreSQL `SELECT 1`, and S3 `head_bucket`; returns aggregate status |
| `core.middleware.RequestIDMiddleware` | Assigns UUID request ID, binds logging context, adds `X-Request-ID` response header |
| `core.middleware.ActiveUserMiddleware` | Rejects inactive authenticated users on protected requests and flushes their session |
| `core.context_processors.navigation` | Exposes template-only navigation flags derived from `AuthorizationService` |

### 4.3 URL namespaces

| Namespace | Routes |
|---|---|
| `core` | `/`, `/healthz` |
| `accounts` | `/accounts/login/`, `/accounts/logout/`, admin user routes |
| `organization` | admin area routes |
| `documents` | `/files/`, upload, download, delete |
| `audit` | `/audit/` |

All app `urls.py` files define `app_name`. URL reversing, never hard-coded
paths, is used in views and templates.

------------------------------------------------------------------------

## 5. Data model contract

### 5.1 User

Custom Django user model using email as `USERNAME_FIELD`; internal
`BigAutoField` primary key.

| Field | Definition |
|---|---|
| `email` | `EmailField`, unique, stored normalized lowercase, indexed |
| `password` | Django password hash; Argon2id preferred |
| `role` | `CharField` with `Role` `TextChoices`: `STANDARD_USER`, `AREA_MANAGER`, `MANAGER`, `ADMINISTRATOR` |
| `area` | Nullable FK to `Area`, `PROTECT`; required for active standard users and area managers; null for managers and administrators |
| `is_active` | Boolean; controls authentication and protected access |
| `is_staff`, `is_superuser` | False for business accounts; no Django Admin exposed |
| timestamps | `date_joined`, `last_login` from Django user framework |

Constraints and validation:

- Email normalization occurs in the user manager, forms, and login view.
- Database check constraint enforces home-area presence for
  `STANDARD_USER`/`AREA_MANAGER` and absence for `MANAGER`/`ADMINISTRATOR`.
- Active standard users and area managers must have an active home area;
  this is validated in the service because it depends on another table.
- Active managers must have at least one `ManagerArea` row.
- No application endpoint hard-deletes users.

### 5.2 Area

| Field | Definition |
|---|---|
| `id` | Internal `BigAutoField` |
| `name` | `CharField(max_length=120)`, trimmed, case-insensitive unique |
| `is_active` | Boolean, default true |
| timestamps | `created_at`, `updated_at` |

Deactivation rule: reject if any active `STANDARD_USER` or `AREA_MANAGER`
has the area as their home area. Inactive areas cannot be newly assigned
as a home area or newly assigned to a manager. Existing manager links
remain; existing historical files retain the area.

### 5.3 ManagerArea

| Field | Definition |
|---|---|
| `manager` | FK to User, limited to `MANAGER`, `CASCADE` on user removal |
| `area` | FK to Area, `PROTECT` |
| timestamps | `created_at` |

Unique constraint on `(manager, area)`. Service-level validation enforces
role `MANAGER` and at least one managed area for active managers.

### 5.4 FileRecord

| Field | Definition |
|---|---|
| `id` | `UUIDField(primary_key=True, default=uuid.uuid4, editable=False)` |
| `owner` | FK to User, `PROTECT` |
| `area_at_upload` | Nullable FK to Area, `PROTECT`; immutable; owner home area or null for manager/admin |
| `original_filename` | `CharField(max_length=255)`; display metadata only |
| `s3_object_key` | Unique opaque backend key; never exposed to clients or logs |
| `content_type` | Validated MIME type, e.g. `application/pdf`, `image/png`, `image/jpeg` |
| `size_bytes` | `PositiveBigIntegerField`; check constraint `<= 20 * 1024 * 1024` |
| `uploaded_at` | UTC timestamp, indexed |
| `deleted_at` | Nullable UTC timestamp |
| `deleted_by` | Nullable FK to User, `PROTECT` |

Constraints:

- `deleted_at` and `deleted_by` are either both null or both non-null.
- Indexes: `(owner, uploaded_at)`, `(area_at_upload, uploaded_at)`,
  `(deleted_at, uploaded_at)`.
- No S3 object deletion on logical deletion.
- Manager and administrator uploads store `area_at_upload = NULL`.

### 5.5 AuditEvent

| Field | Definition |
|---|---|
| `id` | Internal `BigAutoField` |
| `occurred_at` | UTC timestamp, indexed |
| `action_type` | Choices: `LOGIN_SUCCESS`, `LOGIN_FAILURE`, `LOGOUT`, `FILE_UPLOAD`, `FILE_DOWNLOAD`, `FILE_DELETE`, `DENIED_FILE_DOWNLOAD`, `DENIED_FILE_DELETE` |
| `outcome` | `SUCCESS`, `FAILURE`, or `DENIED` |
| `reason_code` | Short internal code, e.g. `INVALID_CREDENTIALS`, `THROTTLED`, `OUT_OF_SCOPE`, `FILE_DELETED`, `INACTIVE_ACCOUNT` |
| `actor_user` | Nullable FK to User, `SET_NULL`; current actor reference for joins |
| `actor_email_snapshot` | Immutable actor or attempted-login email; blank for system events |
| `actor_area_id_snapshot` | Nullable integer snapshot of actor home area at event time |
| `actor_area_name_snapshot` | Blankable string snapshot for durable reading |
| `target_file_id` | Nullable UUID snapshot; not a cascading FK |
| `file_name_snapshot` | Blankable string snapshot |
| `source_ip` | `GenericIPAddressField(null=True, blank=True)`; required for request events |
| `request_id` | UUID stored for correlation |
| `user_agent` | Blankable string; optional operational context |

Rules:

- No passwords, session identifiers, cookies, tokens, authorization
  headers, or file contents are stored.
- Application code exposes create/read operations only.
- No Django Admin registration and no update/delete view/service.
- A PostgreSQL migration creates a trigger rejecting row `UPDATE` and
  `DELETE` on the audit table.
- Deleting or changing a user, area, or file never cascades into audit
  rows.

------------------------------------------------------------------------

## 6. Authorization contract

### 6.1 Central service

All views and services call `core.authorization.AuthorizationService` or
a query helper it owns. Templates receive boolean display flags from the
same service through view context or the navigation context processor.
Template flags are usability only, never security boundaries.

Required service interface:

```python
class AuthorizationService:
    def can_upload(self, user) -> bool: ...
    def allowed_file_queryset(self, user): ...
    def can_view_file(self, user, file_record) -> bool: ...
    def can_download_file(self, user, file_record) -> bool: ...
    def can_delete_file(self, user, file_record) -> bool: ...
    def allowed_audit_queryset(self, user): ...
    def can_view_audit(self, user) -> bool: ...
    def can_manage_users(self, user) -> bool: ...
    def can_manage_areas(self, user) -> bool: ...
```

Every method checks current database state. Role, area, managed areas, and
active status are never read from a cached session claim.

### 6.2 File policy

| Role | View/download scope | Delete scope | Upload area |
|---|---|---|---|
| `STANDARD_USER` | Own non-deleted files | Own non-deleted files | Home area |
| `AREA_MANAGER` | Own files plus non-deleted files of standard users in own home area | Own files only | Home area |
| `MANAGER` | Own files plus non-deleted files in currently managed areas, including area managers' files | Own files plus files in currently managed areas | `NULL` |
| `ADMINISTRATOR` | All non-deleted files | All non-deleted files | `NULL` |

Additional rules:

- Deleted files are excluded from every list, download, and delete path.
- Manager-uploaded files have a null area and are accessible only to the
  owner and administrator.
- A manager's access uses current `ManagerArea` assignments on every
  request.
- A standard user's or area manager's home-area change does not move
  existing files; authorization uses `area_at_upload`.
- `can_upload` is false for an active standard user or area manager whose
  home area is inactive. Managers and administrators may upload with a
  null area.

### 6.3 Audit policy

| Role | Audit visibility |
|---|---|
| `STANDARD_USER` | No audit route access |
| `AREA_MANAGER` | No audit route access |
| `MANAGER` | Own events plus events whose `actor_area_id_snapshot` is in currently managed areas |
| `ADMINISTRATOR` | All events, including events with no actor |

Audit scope is applied to the queryset before action filtering, counts,
ordering, or pagination.

### 6.4 Administration policy

Only active administrators pass `can_manage_users` and
`can_manage_areas`. An administrator cannot deactivate themselves or
change their own role. The last active administrator cannot be
deactivated or demoted.

------------------------------------------------------------------------

## 7. Cross-cutting request and response contracts

### 7.1 Authentication and sessions

- All protected routes require an authenticated, active user.
- Normal unauthenticated page requests redirect to `/accounts/login/?next=...`.
- HTMX unauthenticated requests receive `401` with an `HX-Redirect` header
  pointing to login.
- An inactive authenticated user is logged out by
  `ActiveUserMiddleware`; the protected request is denied with a generic
  `403` page.
- Login rotates the session key; logout flushes the session.
- Session age is 8 hours.
- Cookies are `Secure`, `HttpOnly`, and `SameSite=Lax` in HTTPS runtime.
- Every `POST` requires a valid Django CSRF token.
- Login failures are throttled by `django-axes`: 5 failures per 15 minutes
  per normalized email and source IP; successful login resets the count.

### 7.2 Request ID, logging, and client IP

- `RequestIDMiddleware` creates a UUID request ID for every request,
  binds it to log records, and returns it in `X-Request-ID`.
- Client-supplied request IDs are not trusted as the primary identifier.
- Caddy sits on the private Docker network and sets the client forwarding
  header. Django derives the source IP only through the trusted proxy
  path; arbitrary client-supplied forwarding headers are ignored.
- JSON logs go to stdout with timestamp, severity, request ID, route,
  method, status, duration, and sanitized exception class/message.
- Logs must never contain passwords, cookies, session IDs, tokens,
  authorization headers, S3 object keys, or file contents.

### 7.3 Error policy

| Situation | Response |
|---|---|
| Unauthenticated protected page | `302` to login |
| Unauthenticated HTMX request | `401` + `HX-Redirect` |
| Authenticated role lacks route access | Generic `403` |
| Nonexistent, deleted, or out-of-scope file | Generic `404` |
| Invalid form input | `200` re-render with field errors |
| Login throttled | `429` re-render with generic login error |
| CSRF failure | Generic `403` |
| Unexpected server/storage failure | Generic `500`; diagnostics logged by request ID |

Error pages and JSON responses never expose paths, SQL, stack traces,
bucket names, object keys, credentials, or raw exception messages.

### 7.4 Pagination and search

- File and audit listings use 20 items per page.
- File search uses case-insensitive substring matching against
  `original_filename` only.
- Audit filtering uses the `action` query parameter with exact action
  type values.
- Default ordering is newest first: `uploaded_at` descending for files,
  `occurred_at` descending for audit.
- Pagination links preserve active query parameters using Django 5.2
  `{% querystring %}`.
- Authorization scoping occurs before search/filter/count/pagination.

### 7.5 HTMX contract

- HTMX requests are detected with `HX-Request: true`.
- Listing views return the full page for normal GET requests and the
  fragment template for HTMX GET requests:
  - Files: `documents/_file_list.html`
  - Audit: `audit/_event_list.html`
- HTMX search/filter/pagination uses `hx-get`, `hx-target`, and
  `hx-swap="innerHTML"`; URLs remain shareable.
- Responses include `Vary: HX-Request` where appropriate.
- All mutating actions remain normal CSRF-protected POST forms in this
  baseline. If HTMX POST is introduced later, include
  `X-CSRFToken` from `{% csrf_token %}`.
- Redirects for successful POSTs use `303 See Other` to a GET page.

### 7.6 File validation and storage contract

Upload validation order:

1. Authenticate, check active status, and call `can_upload`.
2. Validate the request contains one file field named `file`.
3. Check filename length ≤ 255, no path component, no control characters.
4. Check extension against `.pdf`, `.png`, `.jpg`, `.jpeg`.
5. Check declared MIME against the extension allowlist.
6. Check file size `<= 20 * 1024 * 1024` bytes and file is non-empty.
7. Read a bounded header sample and verify magic bytes:
   - PDF: `%PDF-`
   - PNG: `\x89PNG\r\n\x1a\n`
   - JPEG: `\xff\xd8\xff`
8. Normalize the display filename and preserve the original text only as
   metadata.

Storage behavior:

- Generate a new UUID file ID and opaque key such as
  `objects/{yyyy}/{mm}/{uuid4}`. The filename, email, area, and client
  path must not appear in the key.
- Upload bytes with `boto3` `put_object` (no multipart transfer) using the
  EC2 instance role.
- Download via `get_object` and stream `StreamingBody.iter_chunks()` to a
  `StreamingHttpResponse`. Do not return presigned URLs or S3 endpoints.
- Set `Content-Disposition: attachment` with an RFC 5987 encoded filename,
  validated `Content-Type`, `Content-Length`, and
  `X-Content-Type-Options: nosniff`.
- Caddy enforces a request-body ceiling slightly above 20 MB (for example
  21 MiB); Django validates the actual 20 MB rule after parsing. Keep
  Django upload memory thresholds spooling normal uploads to temporary
  files.
- Database metadata and audit insertion for upload/delete run in one
  `transaction.atomic()` block. If that commit fails after S3 `put_object`,
  the object is an unreferenced private orphan logged for controlled
  operator cleanup; no user-visible record or audit event is committed.
- Downloads and logical deletions use `select_for_update()` where needed
  to prevent concurrent state changes.

### 7.7 Health endpoint contract

`GET /healthz` is unauthenticated. It checks PostgreSQL connectivity with
`SELECT 1` and S3 availability with `head_bucket`. It returns only
aggregate checks:

```json
{"status": "ok", "checks": {"database": "ok", "storage": "ok"}}
```

HTTP `200` when both pass; HTTP `503` with `"status": "error"` when either
fails. No bucket names, object names, SQL, or exception details appear in
the response. Diagnostics are logged by request ID.

------------------------------------------------------------------------

## 8. Endpoint contracts

### 8.1 Route summary

| Method | Path | Name | Access |
|---|---|---|---|
| GET | `/` | `core:home` | Public redirect to files/login |
| GET | `/healthz` | `core:health` | Public |
| GET, POST | `/accounts/login/` | `accounts:login` | Public |
| POST | `/accounts/logout/` | `accounts:logout` | Authenticated |
| GET | `/files/` | `documents:file_list` | All active roles, scoped |
| GET, POST | `/files/upload/` | `documents:file_upload` | All active roles with upload permission |
| GET | `/files/<uuid:file_id>/download/` | `documents:file_download` | Authorized scope |
| POST | `/files/<uuid:file_id>/delete/` | `documents:file_delete` | Authorized scope |
| GET | `/audit/` | `audit:audit_list` | Manager and administrator |
| GET | `/manage/users/` | `accounts:user_list` | Administrator |
| GET, POST | `/manage/users/new/` | `accounts:user_create` | Administrator |
| GET, POST | `/manage/users/<int:pk>/edit/` | `accounts:user_edit` | Administrator |
| GET | `/manage/areas/` | `organization:area_list` | Administrator |
| GET, POST | `/manage/areas/new/` | `organization:area_create` | Administrator |
| GET, POST | `/manage/areas/<int:pk>/edit/` | `organization:area_edit` | Administrator |

### 8.2 `GET /`

Authenticated active users redirect to `documents:file_list`.
Unauthenticated users redirect to `accounts:login`.

### 8.3 `GET, POST /accounts/login/`

**GET:** Renders `accounts/login.html`. If already authenticated and
active, redirect to `/files/`.

**POST fields:**

| Field | Validation |
|---|---|
| `email` | Required; trimmed and normalized lowercase |
| `password` | Required; never logged |
| `next` | Optional; only safe internal path accepted |
| `csrfmiddlewaretoken` | Required CSRF token |

**Success:** Authenticate using Django's auth backend, check account
active state, rotate login session, append `LOGIN_SUCCESS` audit event,
and `303` redirect to safe `next` or `/files/`.

**Failure:** Re-render login page with one generic message. Append
`LOGIN_FAILURE` with reason `INVALID_CREDENTIALS` or
`INACTIVE_ACCOUNT`; actor is the matching user when identifiable and
snapshot stores the attempted email. Throttled requests append
`LOGIN_FAILURE` with reason `THROTTLED` and return `429` with the same
generic message and `Retry-After`. Do not disclose whether an email
exists.

### 8.4 `POST /accounts/logout/`

Authenticated active user with CSRF token. Append `LOGOUT` audit event,
flush the session, and `303` redirect to login. `GET` returns `405`.

### 8.5 `GET /files/`

All active roles. Query parameters:

| Parameter | Behavior |
|---|---|
| `q` | Optional trimmed search string; case-insensitive substring on `original_filename` |
| `page` | Optional page number; standard Django pagination behavior |

Response: full page or `documents/_file_list.html` for HTMX. Context
includes page object, active `q`, and per-row display flags calculated
from `AuthorizationService`. Only non-deleted files in the user's scope
can appear.

Each row exposes: original filename, owner email, upload-time area or
"No area", uploaded timestamp, human-readable size, download link when
allowed, and delete control when allowed.

### 8.6 `GET, POST /files/upload/`

All active roles. `GET` returns the upload form unless `can_upload` is
false, in which case return generic `403` (for example, home area is
inactive).

**POST request:** `multipart/form-data` with one `file` plus CSRF token.

**Success:** Create file metadata and `FILE_UPLOAD` audit in one
transaction, upload to S3 under a new opaque key, redirect `303` to
`/files/` with success message. The backend assigns owner and
`area_at_upload`; ignored client fields cannot override them.

**Errors:** Validation errors re-render `documents/file_upload.html` with
`200` and field errors. Storage/database failure returns generic `500`
and logs request ID. No S3 key, path, or exception text appears in the
response.

### 8.7 `GET /files/<uuid:file_id>/download/`

All active roles; authorization via `can_download_file`. Flow:
authenticate active user, load metadata, reject deleted/nonexistent with
generic `404`, evaluate current policy, retrieve S3 stream, append
`FILE_DOWNLOAD` audit event, then stream response.

**Denied existing file:** append `DENIED_FILE_DOWNLOAD` with
`OUT_OF_SCOPE` or `FILE_DELETED` and return generic `404`. Unknown UUID
does not create an audit row. Missing S3 object despite valid metadata
logs an error and returns generic `500`.

**Headers:** attachment disposition, validated content type,
`Content-Length`, `nosniff`; no S3 URL, bucket, or object key.

### 8.8 `POST /files/<uuid:file_id>/delete/`

All active roles with CSRF token. Authorization via
`can_delete_file`. Only own files for standard users and area managers;
managers may delete own files and files in managed areas; administrators
may delete all files.

**Success:** In one transaction, set `deleted_at`, set `deleted_by`, and
append `FILE_DELETE`; do not delete S3 object; redirect `303` to
`/files/` with message. Nonexistent UUID returns generic `404` without
audit. An existing file that is already deleted or denied appends
`DENIED_FILE_DELETE` with `FILE_DELETED` or `OUT_OF_SCOPE` and returns
generic `404`.

### 8.9 `GET /audit/`

Only active `MANAGER` or `ADMINISTRATOR`; all other authenticated roles
receive generic `403`. Query parameters:

| Parameter | Behavior |
|---|---|
| `action` | Optional exact action type; invalid value returns `400` or is rejected by filter form |
| `page` | Optional page number |

Scope is applied first: managers see own events plus events whose
`actor_area_id_snapshot` is in currently managed areas; administrators
see all events. Response is full page or `audit/_event_list.html` for
HTMX. Table shows occurred timestamp, action, actor email snapshot,
actor area snapshot/name, file name snapshot, outcome/reason, source IP,
and request ID. No edit or delete controls exist.

### 8.10 Administrator user routes

All require active `ADMINISTRATOR`; others receive generic `403`.

- `GET /manage/users/`: paginated list with email, role, home area,
  managed areas, active status, and edit link.
- `GET /manage/users/new/`: create form.
- `POST /manage/users/new/`: create user.
- `GET /manage/users/<pk>/edit/`: edit form.
- `POST /manage/users/<pk>/edit/`: update user.

**Create fields:** `email`, `role`, `area`, `managed_areas`,
`is_active` (default true), `password1`, `password2`.

**Edit fields:** same fields; password fields optional and blank means
unchanged.

Validation rules:

- Email is normalized and unique.
- Role is one fixed choice.
- `STANDARD_USER` and `AREA_MANAGER`: home area required and must be
  active when user is active; managed areas must be empty.
- `MANAGER`: home area must be empty; at least one managed area required;
  only active areas may be newly assigned; existing inactive assignments
  may be retained on edit unless removed. Role/areas are updated
  transactionally.
- `ADMINISTRATOR`: home area empty and managed areas empty; manager-area
  rows are removed when changing into this role.
- Changing roles clears or requires fields as above in one transaction.
- Editing self: cannot change own role or set `is_active` false.
- Last active administrator: cannot be deactivated or demoted.
- Password fields use Django password validators and are never logged.

Successful create/edit redirects `303` to `/manage/users/` with message.
Validation failures re-render the form with `200`.

### 8.11 Administrator area routes

All require active `ADMINISTRATOR`; others receive generic `403`.

- `GET /manage/areas/`: paginated list with name, active status, active
  home-area user count, manager assignment count, and edit link.
- `GET /manage/areas/new/`: create form.
- `POST /manage/areas/new/`: create area.
- `GET /manage/areas/<pk>/edit/`: edit form.
- `POST /manage/areas/<pk>/edit/`: update area.

**Fields:** `name` (required, trimmed, case-insensitive unique),
`is_active` (checkbox).

**Deactivation rule:** setting `is_active=False` is rejected with a form
error if any active `STANDARD_USER` or `AREA_MANAGER` has that home area.
Inactive areas are excluded from new home-area assignments and new
manager-area assignments. Existing manager links remain unless removed by
an administrator. Successful saves redirect `303` to `/manage/areas/`.

------------------------------------------------------------------------

## 9. Frontend page specification

### 9.1 Template layout

```text
application/templates/
├── base.html
├── 403.html
├── 404.html
├── 500.html
├── accounts/
│   ├── login.html
│   ├── user_list.html
│   └── user_form.html
├── organization/
│   ├── area_list.html
│   └── area_form.html
├── documents/
│   ├── file_list.html
│   ├── _file_list.html
│   └── file_upload.html
└── audit/
    ├── audit_list.html
    └── _event_list.html
```

Bootstrap and HTMX assets are stored locally under `application/static/`
and loaded with `{% static %}`. No CDN and no inline scripts; CSP allows
same-origin scripts/styles only.

### 9.2 Shared base page elements

`base.html` contains:

- Responsive Bootstrap navbar with brand link to `/files/`.
- Authenticated user display: email and role badge from current request
  user context.
- Navigation links: Files, Upload, Audit (manager/administrator only),
  Users and Areas (administrator only). Visibility comes from
  `AuthorizationService` flags, not authorization enforcement.
- Logout form: `POST /accounts/logout/` with CSRF token and Bootstrap
  button.
- Django messages block with Bootstrap alerts and dismiss controls.
- Global Bootstrap/HTMX scripts loaded locally with `defer`.
- Main content block wrapped in accessible `<main>` landmark.
- Footer with support/version text only; no secrets or environment data.

### 9.3 Login page — `accounts/login.html`

| Element | Django implementation |
|---|---|
| Page heading | Static heading "Sign in" |
| Email field | Bound `LoginForm.email`, `type=email`, `autocomplete=username`, required |
| Password field | Bound `LoginForm.password`, `PasswordInput`, `autocomplete=current-password`, required |
| Hidden next | Safe `next` value only |
| CSRF token | `{% csrf_token %}` |
| Submit button | Bootstrap primary button |
| Error alert | Single generic error for invalid credentials, inactive account, or throttling |
| Accessibility | Labels, `aria-describedby` for errors, autofocus on email |

Do not include registration, password-reset, social-login, or account
enumeration links in the demo.

### 9.4 Files listing page — `documents/file_list.html`

| Element | Implementation |
|---|---|
| Heading and actions | "Files" heading plus Upload link when `can_upload` |
| Search form | GET form to `documents:file_list`; input `q`; HTMX `hx-get`, `hx-target="#file-results"`, `hx-swap="innerHTML"` |
| Results container | `<div id="file-results">` includes `_file_list.html` |
| Results summary | Total count and active query display |
| Empty state | Message when no authorized files match |
| Pagination | Previous/next and page links with `{% querystring %}` preserving `q`; HTMX attributes |
| Upload link | Shown only when `can_upload`; route still enforces |
| Delete confirmation | Shared Bootstrap modal populated with filename and POST action; includes CSRF token |

`documents/_file_list.html` contains:

- Bootstrap table columns: Filename, Owner, Area, Uploaded, Size, Actions.
- Area displays area name or "No area".
- Download action is an anchor to `documents:file_download` when row flag
  `can_download` is true.
- Delete action is a button opening the confirmation modal when row flag
  `can_delete` is true; no inline form submission relies on JavaScript
  for authorization.
- File names are rendered with normal Django escaping; no `|safe`.
- Timestamps display UTC; sizes use `filesizeformat`.

### 9.5 Upload page — `documents/file_upload.html`

| Element | Implementation |
|---|---|
| Heading | "Upload file" |
| Context note | Home area name for standard/area manager, or "No area (manager/administrator)" |
| File input | `FileUploadForm.file`, `type=file`, `accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"` |
| Policy help | PDF, PNG, JPEG only; maximum 20 MB; server validates type and content |
| CSRF token | `{% csrf_token %}` |
| Submit/Cancel | Bootstrap buttons; Cancel links to file list |
| Error summary | Field and non-field errors from `FileUploadForm` |
| Form encoding | `enctype="multipart/form-data"` |

Client `accept` is usability only. The view and service always validate
size, extension, MIME, magic bytes, and content.

### 9.6 Audit page — `audit/audit_list.html`

| Element | Implementation |
|---|---|
| Heading | "Audit history" |
| Filter form | GET form with `action` select including "All actions"; HTMX `hx-get` to `#audit-results` |
| Results container | `<div id="audit-results">` includes `_event_list.html` |
| Pagination | Preserves `action` using `{% querystring %}`; HTMX attributes |
| No mutation controls | No edit/delete/save buttons anywhere |

`audit/_event_list.html` contains a table with occurred UTC time, action,
actor email snapshot, actor area snapshot/name, file name snapshot,
outcome/reason, source IP, and request ID. It renders no S3 keys or
internal exception data.

### 9.7 Users list — `accounts/user_list.html`

Administrator-only page containing:

- "Users" heading and "Create user" link.
- Bootstrap table: Email, Role, Home area, Managed areas, Active, Edit.
- Manager rows list all managed area names; other roles show "None".
- Pagination controls.
- Empty state if no users exist (seed data normally prevents this).
- No delete button; deactivation is done through the edit form.

### 9.8 User form — `accounts/user_form.html`

Used for create and edit. Elements:

- Email input with autocomplete off for administrative creation.
- Role `select` with four fixed choices.
- Home-area `select` showing active areas plus the current value when
  editing an existing user; field help explains it is required for
  standard users and area managers.
- Managed-areas multi-checkbox list showing active areas plus existing
  assignments on edit; help explains manager-only rule.
- Active checkbox.
- Password fields on create: `password1`, `password2` with
  `autocomplete="new-password"`.
- Optional password fields on edit with help "Leave blank to keep
  current password."
- Save and Cancel buttons.
- Error summary and field-level errors from `UserAdministrationForm`.

The template may hide or disable role-dependent groups for usability.
The form/service revalidates every rule server-side. Self-role and
self-deactivation controls may be disabled in the template, but the
service still rejects them.

### 9.9 Areas list — `organization/area_list.html`

Administrator-only page containing:

- "Areas" heading and "Create area" link.
- Bootstrap table: Name, Active, Active home-area users, Manager
  assignments, Edit.
- Pagination and empty state.
- No delete button.

### 9.10 Area form — `organization/area_form.html`

Contains:

- Name text input, required.
- Active checkbox.
- Save and Cancel buttons.
- Error summary and field errors; specifically displays a clear
  deactivation-blocked error when active home-area users remain.
- Optional read-only counts of assigned active home users and manager
  links on edit.

### 9.11 Generic error pages

`403.html`, `404.html`, and `500.html` extend `base.html` or a minimal
standalone shell and show a generic heading, short message, and link back
to Files or Login. They never include exception details, paths, SQL,
stack traces, or environment values.

------------------------------------------------------------------------

## 10. User flows

### 10.1 Successful login

1. User submits email/password with CSRF token.
2. `LoginForm` normalizes email.
3. `authenticate()` validates credentials and active state.
4. `django-axes` permits the attempt and resets prior failures on success.
5. `login()` rotates the session.
6. `AuditService` appends `LOGIN_SUCCESS` with actor email, area snapshot,
   source IP, request ID.
7. Redirect to safe `next` or `/files/`.

### 10.2 Failed or throttled login

1. Authentication fails or account is inactive.
2. Append `LOGIN_FAILURE` with actor if identifiable, attempted email
   snapshot, IP, request ID, and internal reason.
3. Return one generic error without revealing whether email exists.
4. On exceeding 5 failures in 15 minutes for normalized email + IP,
   `django-axes` blocks; append `THROTTLED` event and return `429` with
   the same generic message.

### 10.3 Disabled user with an existing session

1. Next protected request loads the session user.
2. `ActiveUserMiddleware` sees `is_active=False`.
3. Session is flushed and request receives generic `403`.
4. Subsequent login attempts fail as inactive.
5. Files and audit history remain intact.

### 10.4 Role, home-area, or manager-area change

1. Administrator saves a user/area change in the administration service.
2. Next protected request loads the current user from PostgreSQL.
3. `AuthorizationService` evaluates the new role, home area, and
   `ManagerArea` rows.
4. New permissions apply immediately; no re-login is required and no
   long-lived role claim exists in the session.
5. Files already uploaded keep their original `area_at_upload`.

### 10.5 File upload

1. Active user with upload permission opens `/files/upload/`.
2. Browser submits one file with CSRF token.
3. Server checks current policy and validates filename, extension, MIME,
   size, emptiness, and magic bytes.
4. Backend generates UUID and opaque S3 key; determines owner and
   `area_at_upload`.
5. `StorageService.put_object()` uploads bytes using the instance role.
6. One database transaction creates `FileRecord` and `FILE_UPLOAD` audit.
7. Redirect to file list. If validation fails, no S3 object or record is
   created. If the database commit fails after S3 upload, the private
   orphan is logged for operator cleanup; no metadata or audit row exists.

### 10.6 File list, search, and pagination

1. User requests `/files/?q=...&page=...`.
2. Policy builds authorized queryset excluding deleted records.
3. Search filter, ordering, count, and pagination apply only after
   authorization.
4. Normal GET renders full page; HTMX GET renders `_file_list.html`.
5. Template renders rows and action flags without becoming the security
   boundary.

### 10.7 Download

1. User requests `/files/<uuid>/download/`.
2. Middleware ensures active authenticated user.
3. View loads metadata; nonexistent UUID returns generic `404`.
4. `can_download_file()` evaluates current ownership, role, area-at-upload,
   managed areas, active status, and logical deletion state.
5. Denied existing file (including already deleted) appends
   `DENIED_FILE_DOWNLOAD` with `OUT_OF_SCOPE` or `FILE_DELETED` and returns
   generic `404`.
6. Allowed request retrieves S3 stream, appends `FILE_DOWNLOAD` audit, and
   streams attachment response. No S3 URL or object key is returned.

### 10.8 Logical deletion

1. User submits POST with CSRF token to `/files/<uuid>/delete/`.
2. View loads metadata under `select_for_update()`; nonexistent UUID
   returns generic `404` without audit.
3. `can_delete_file()` enforces ownership and role policy, including
   area-manager own-files-only rule and logical deletion state.
4. Denied existing file, including already deleted, appends
   `DENIED_FILE_DELETE` with `OUT_OF_SCOPE` or `FILE_DELETED` and returns
   generic `404`.
5. Allowed request sets `deleted_at`/`deleted_by` and appends `FILE_DELETE`
   in one transaction.
6. S3 object remains; file is excluded from all lists/downloads/deletes
   and remains interpretable in audit history.

### 10.9 Audit history

1. Manager or administrator opens `/audit/` with optional action filter.
2. Policy applies role scope to queryset before filtering or pagination.
3. Manager sees own events and events whose actor-area snapshot is in
   currently managed areas; administrator sees all events.
4. Standard user or area manager receives generic `403`.
5. No UI or endpoint permits update or deletion of audit rows.

### 10.10 User administration

1. Administrator opens users list and creates/edits a user.
2. Form/service normalizes email, validates fixed role, role-dependent
   home/managed areas, and active-area rules.
3. On edit, self role changes and self-deactivation are rejected; last
   active administrator deactivation/demotion is rejected.
4. Changes save in one transaction; manager-area rows are added/removed as
   required.
5. Next protected request for the changed user uses new permissions.
6. Deactivation does not delete files or audit history.

### 10.11 Area administration

1. Administrator creates an area with trimmed unique name.
2. Administrator may deactivate an area only if no active standard user
   or area manager has it as home area.
3. Inactive areas are excluded from new assignments; existing manager
   links and historical files remain.
4. Existing user files keep their upload-time area.

### 10.12 Health check

1. Public monitor requests `/healthz`.
2. Application runs database `SELECT 1` and S3 `head_bucket`.
3. Aggregate status returns `200` or `503` with no infrastructure detail.
4. Failure details are logged server-side with request ID.

------------------------------------------------------------------------

## 11. Django and framework constraints

### 11.1 Use framework capabilities directly

- Use Django authentication, password hashing, sessions, CSRF, forms,
  ORM, migrations, template escaping, and pagination; do not reimplement
  password hashing, session tokens, or CSRF.
- Use a custom user model created before the first migration.
- Use `django.contrib.auth.authenticate()` and `login()`/`logout()`; use
  `django-axes` around authentication rather than a bespoke login attempt
  table.
- Use Django forms and `ModelForm` validation for every input. Never trust
  client-provided owner, area, role, file path, S3 key, or timestamps.
- Use `transaction.atomic()` for metadata plus audit changes and
  `select_for_update()` for concurrent delete protection.
- Use Django's template autoescaping. Do not mark filenames, emails, area
  names, audit snapshots, or query strings as safe.
- Use `StreamingHttpResponse` for S3 downloads and `put_object` for the
  20 MB upload limit; no direct browser-to-S3 upload/download.
- Use `{% querystring %}` and Django pagination for preserving filters.
- Include `{% csrf_token %}` in every POST form and handle CSRF failures
  with the generic 403 page.

### 11.2 Middleware and settings requirements

Required middleware behavior:

- Security middleware and WhiteNoise.
- Session, authentication, messages, CSRF, clickjacking, and `axes`
  middleware.
- Request ID middleware before application processing/logging.
- Active-user middleware after authentication so inactive sessions are
  denied immediately.

Required settings/config:

- `DEBUG=False` in deployed runtime; environment-driven `SECRET_KEY`,
  `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`.
- `USE_TZ=True`; store and display timestamps in UTC.
- Session cookie age 28,800 seconds (8 hours); secure/HttpOnly/Lax
  cookies; CSRF cookie secure/Lax.
- Argon2id configured in `PASSWORD_HASHERS`.
- `ALLOWED_HOSTS` and trusted proxy/HTTPS header settings match Caddy.
- `SECURE_CONTENT_TYPE_NOSNIFF`, frame-deny, referrer policy, and a
  same-origin CSP; enable HSTS only after HTTPS verification.
- `FILE_UPLOAD_MAX_MEMORY_SIZE` left at a spooling threshold; application
  validates the 20 MB limit. Caddy body limit is slightly above 20 MB.
- `AXES_FAILURE_LIMIT=5`, 15-minute cooloff/lock, normalized email plus
  IP parameter combination, reset on success, and generic lockout
  response.
- Static files served by WhiteNoise from collected static; no Node build.
- Django Admin URL is not mounted for the demo; business administration
  uses the custom views above.

### 11.3 Security and data handling constraints

- Authorization is centralized in `core/authorization.py`; views may not
  duplicate role rules beyond calling the policy.
- No S3 presigned URLs, bucket URLs, object keys, or physical paths in
  responses, templates, logs, or audit records.
- No hard deletion of users, areas, files, or audit rows.
- No audit update/delete service, view, or Admin registration; the
  PostgreSQL trigger is a defense-in-depth guard.
- Do not log passwords, session IDs, cookies, tokens, authorization
  headers, request bodies, or file contents.
- Do not store role/area permissions in session data or client tokens.
- Check `is_active` and current permissions on every protected request.
- Templates may hide actions only for usability; backend rejects every
  unauthorized action independently.
- Use only fictitious users, areas, filenames, and documents in fixtures,
  tests, and the demonstration environment.

### 11.4 Environment variables

| Variable | Purpose |
|---|---|
| `DJANGO_SETTINGS_MODULE` | Selects `config.settings.local`, `test`, or `production` |
| `DJANGO_SECRET_KEY` | Django secret; supplied from SSM in deployment |
| `DJANGO_DEBUG` | False in deployed runtime |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | HTTPS origins for the public hostname |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | PostgreSQL connection |
| `AWS_REGION` | AWS region, pinned to `us-east-2` by Terraform |
| `S3_BUCKET_NAME` | Private object bucket |
| `S3_ENDPOINT_URL` | Optional endpoint override for local/test S3-compatible service; unset in production |
| `DEMO_USER_PASSWORD` | Fictitious non-admin fixture password for `seed_demo` |
| `DEMO_ADMIN_PASSWORD` | Fictitious administrator fixture password for `seed_demo` |

Secrets are never committed, included in images, written to Terraform
state, or printed in logs.

### 11.5 Explicit non-goals for this implementation

- No React/Angular/Vue SPA or Node runtime.
- No direct S3 upload/download or presigned URLs.
- No multi-region, multi-AZ, Kubernetes, ECS, or managed RDS in the demo.
- No Microsoft Entra ID integration.
- No malware scanning pipeline.
- No automatic retention/purge worker.
- No hard delete or audit mutation feature.
- No email delivery, self-service password reset, or public registration.
