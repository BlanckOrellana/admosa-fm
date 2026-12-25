# ADMOSA Role-Based Smoke Checklist

Use this checklist after every deployment that changes application behavior, authorization, configuration, or dependencies, and at minimum once before evaluation. It complements automatic checks in `scripts/smoke-test.sh`; the smoke script does not authenticate or mutate data.

**Execution record**

| Field | Value |
|---|---|
| Environment URL | `https://<domain>` |
| Date / tester | |
| Deployed commit / image tag | |
| Backup taken before testing | Yes / No |
| Result | Pass / Fail / Blocked |

## 0. Preconditions and test artifacts

- [ ] `scripts/smoke-test.sh https://<domain>` passes.
- [ ] HTTPS certificate is valid in a normal browser (no bypass warning).
- [ ] Demo credentials were supplied through a secure channel, not committed or pasted into tickets/logs.
- [ ] Seed data exists: areas **Operations**, **Finance**, **Research**; users `demo.standard`, `demo.areamanager`, `demo.finance`, `demo.manager`, `demo.admin` (all `@example.test`).
- [ ] Prepare fictitious test documents locally:
  - `smoke.pdf` — small valid PDF.
  - `smoke.png` — small valid PNG.
  - `smoke.jpg` — small valid JPEG.
  - `not-a-pdf.pdf` — text file renamed with `.pdf` extension (must be rejected by content signature).
  - `script.html` — disallowed extension/type (must be rejected).
  - `over-20mb.pdf` — if practical to generate, a PDF-like file over 20 MB (must be rejected; do not upload real personal data).
- [ ] Browser dev tools or network capture is available to inspect redirects, status codes, and response headers.
- [ ] Use fictitious names/content only. Note that uploads/downloads/deletions are unpredictable test mutations; do not run destructive checks on evaluation accounts needed later without a plan to restore from backup.

## 1. Authentication and session checks

- [ ] Unauthenticated `GET /files/`, `/manage/users/`, `/manage/areas/`, and `/audit/` redirect to `/accounts/login/` (302), not return protected content.
- [ ] Login page renders email/password fields and does not display passwords, stack traces, or internal details.
- [ ] Invalid password for `demo.standard@example.test` shows a generic error (same wording as unknown email), returns HTTP 200, and records a failed-login audit event visible later to the administrator.
- [ ] Five consecutive failures for the same normalized email and client IP trigger a throttled response (HTTP 429 with `Retry-After`) without revealing whether the account exists. Do not lock accounts needed immediately before a review unless you wait for cooloff or use a dedicated test account.
- [ ] Successful login with `demo.standard@example.test` redirects to `/files/` and starts a session; session cookie is `Secure`, `HttpOnly`, and `SameSite=Lax` in production.
- [ ] Optional: session ID changes after login (rotation) and replaying the pre-login session does not grant access after logout.
- [ ] Logout (`POST /accounts/logout/` with CSRF token) destroys the session and returns to login; back-navigation does not expose protected pages.
- [ ] Optional disabled-user check (restore afterward): administrator deactivates a test standard user; that user's existing browser session is denied on its next protected request and cannot log in. If testing with a seeded user, reactivate immediately after.

## 2. Standard user (`demo.standard@example.test`, Operations)

Expected file scope: own files only. No audit/admin access.

- [ ] `/files/` shows only files uploaded by this user.
- [ ] Upload `smoke.pdf`, `smoke.png`, and `smoke.jpg`; each succeeds and appears in the listing (newest first).
- [ ] Upload `not-a-pdf.pdf`; rejected with a user-understandable message (content mismatch); no record/object appears.
- [ ] Upload `script.html`; rejected (allowed types are PDF/PNG/JPEG only).
- [ ] If generated, upload `over-20mb.pdf`; rejected with the 20 MB limit message.
- [ ] Reject an empty file and a filename with path separators if testing edge cases.
- [ ] Download an uploaded file: response streams through `/files/<uuid>/download/`, has attachment disposition, `nosniff`, correct content type/bytes; no S3 URL/key/presigned URL appears in HTML, headers, or browser network requests to S3.
- [ ] Search by a substring of an uploaded filename returns matching files; search is case-insensitive; leading/trailing spaces are trimmed. Search by another user's filename returns no protected rows.
- [ ] Listing pagination works when more than 20 visible files exist; counts/search operate on authorized rows only.
- [ ] Delete an uploaded own file via the confirmation form; it disappears from active listing and download returns generic 404. Metadata/logical deletion behavior is described in audit.
- [ ] Attempt direct download of a deleted file UUID: HTTP 404 (same generic page as nonexistent/out-of-scope).
- [ ] Attempt direct download and direct delete POST of a Finance file UUID (obtain it from the Finance test user or seed flow): HTTP 404; no file content or existence information leaks.
- [ ] Open `/audit/`: HTTP 403.
- [ ] Open `/manage/users/` and `/manage/areas/`: HTTP 403.
- [ ] Audit later confirms successful upload/download/deletion and denied cross-scope attempts were recorded with this actor.

## 3. Standard user in another area (`demo.finance@example.test`, Finance)

- [ ] `/files/` shows only this user's own files, not the Operations standard user's file or Operations manager/area-manager files.
- [ ] Upload a fictitious Finance PDF and download it successfully.
- [ ] Directly request the Operations standard user's file download and delete POST: generic 404; no content exposed.
- [ ] Confirm `/audit/`, `/manage/users/`, `/manage/areas/` are 403.
- [ ] Confirm this Finance file is visible to `demo.manager` (manager for Finance and Operations) and to the administrator, as verified below.

## 4. Area manager (`demo.areamanager@example.test`, Operations)

Expected file scope: own files plus standard users' files in Operations. May download those; may delete only own files. No audit/admin access.

- [ ] `/files/` shows own uploads plus standard users' files in Operations; does not show Finance files or administrator/manager global files.
- [ ] Upload a fictitious area-manager PDF; appears and can be downloaded.
- [ ] Download `demo.standard`'s Operations file successfully through Django; no direct S3 URL.
- [ ] No delete control is shown for `demo.standard`'s file. Direct POST to `/files/<standard-file-uuid>/delete/` returns generic 404 and does **not** logically delete the file; verify the file remains downloadable by the standard owner.
- [ ] Delete the area manager's own uploaded file; succeeds.
- [ ] Direct download/delete POST of anonymous or Finance file UUIDs: generic 404.
- [ ] `/audit/` returns 403 (area managers do not have audit-history access in this baseline).
- [ ] `/manage/users/` and `/manage/areas/` return 403.
- [ ] Confirm denied attempt against a standard user's file (existing record) appears in administrator audit as denied delete/download.

## 5. Manager (`demo.manager@example.test`; manages Operations and Finance)

Expected file scope: own files plus files in currently assigned managed areas, including area managers' files in those areas. May download and delete files within managed areas. Audit scope: own events plus actors whose snapshot area is in managed areas. No admin screens.

- [ ] `/files/` shows own files and files from Operations and Finance, including the area manager's Operations file and both standard users' files; does not show files outside managed areas (for example a Research-area file or an unrelated manager/administrator file that is not owned by this manager).
- [ ] Download a standard user's managed-area file and the area manager's Operations file; both succeed via Django.
- [ ] Delete a test file belonging to a standard user in Operations or Finance; succeeds logically. Use a dedicated test file, not the only evidence file.
- [ ] Direct download/delete POST of a file outside managed areas (e.g., Research standard file created for the test): generic 404 and no content leak.
- [ ] Audit `/audit/` returns 200; includes the manager's own events and events with actor-area snapshots in Operations/Finance (including standard users and area managers there). It does **not** show standard-user/area-manager events from unrelated areas or administrator/system events without a permitted actor-area snapshot.
- [ ] Action-type filter works and invalid action values return HTTP 400 with no sensitive internals.
- [ ] Pagination works at 20 events per page; authorization is applied before filtering/pagination.
- [ ] `/manage/users/` and `/manage/areas/` return 403.
- [ ] Optional: administrator changes manager's managed areas (remove Finance, save); next request manager no longer sees Finance files or Finance actor audit events. Restore assignment afterward.

## 6. Administrator (`demo.admin@example.test`)

Expected: all files, all audit history, user and area administration. No Django Admin site is mounted.

- [ ] `/files/` shows all active files across areas and unscoped manager/administrator files, including both standards' and the area manager's files.
- [ ] Download and logical delete work for files across scopes (use test files).
- [ ] `/audit/` returns 200 and includes all events, including failed logins with no actor and system events; filter and pagination work.
- [ ] `/manage/users/` lists users, roles, active status, areas, and managed areas with pagination.
- [ ] Create a fictitious user (e.g. standard in Research); validation rejects missing home area, wrong role/area combinations, duplicate email case-insensitively, and inactive area assignment with understandable errors.
- [ ] Edit a user, change role and assignments (for example manager requiring at least one managed area; non-manager rejecting managed areas); changes are reflected in the listing.
- [ ] Attempt to edit the logged-in administrator's own role: blocked with an error; attempt to deactivate own account: blocked. The administrator remains active.
- [ ] Last-active-administrator guard: create a second active administrator, deactivate the first, then try to deactivate or demote the remaining active administrator; blocked with an error. Restore an active administrator before finishing.
- [ ] Deactivation takes effect on the target's next protected request even with an open session; reactivate if the account is needed for evaluation.
- [ ] `/manage/areas/` lists counts and assignments.
- [ ] Attempt to deactivate Operations or Finance while active standard users/area managers have that home area: blocked with the area-deactivation error.
- [ ] Create a new area; duplicate name case-insensitively is rejected; trim whitespace behavior is correct.
- [ ] Deactivate Research if it has no active home-area users (after any temporary test user is moved/deactivated); deactivation succeeds. Reactivate afterward if required for evaluation or leave documented test state.
- [ ] Assign/unassign manager areas through manager edit; ensure inactive areas cannot be newly assigned to managers or standard/area-manager home areas.
- [ ] Unauthenticated admin URLs redirect to login; standard/manager/area-manager get 403.

## 7. Area-change and historical-file checks (optional but high value)

- [ ] Administrator changes a standard user's home area from Operations to Finance (or a dedicated test user); files uploaded before the change remain associated with the original area for authorization and metadata.
- [ ] Verify the new area's manager cannot see an old Operations file after the move; the Operations manager/administrator visibility reflects the upload-time area snapshot.
- [ ] Restore the test user's area afterward if needed.

## 8. Health, headers, and observability

- [ ] `GET /healthz` returns HTTP 200 and JSON with database and storage checks `ok`; content is unauthenticated and exposes no secrets/internal paths.
- [ ] Response headers include a Content-Security-Policy, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and no server banner from Caddy/Gunicorn.
- [ ] Plain HTTP to the public hostname redirects to HTTPS (Caddy) and production settings enforce HTTPS.
- [ ] If HSTS was enabled after verification, `Strict-Transport-Security` appears with the documented max-age; if not yet enabled, confirm that decision is recorded.
- [ ] CloudWatch `/admosa/demo/web` and `/admosa/demo/proxy` receive new events with request IDs; logs do not contain passwords, cookies, session IDs, headers, file bytes, or S3 keys.
- [ ] CloudWatch `/admosa/demo/host` receives bootstrap/backup log lines after activity.
- [ ] Trigger or verify at least one alarm metric path (for example CPU metric exists in namespace `ADMOSA/admosa-demo`); notifications work if SNS actions are configured.
- [ ] Verify `backup-db.sh` manually or inspect the latest scheduled object under `database-backups/`; object is SSE encrypted and owner-only.
- [ ] Verify restore procedure in a fresh database at least once (see operations runbook) and record outcome; do not overwrite the live database.

## 9. Sign-off

- [ ] All failures have an issue/owner/severity; no unresolved authorization, secret-exposure, or cross-scope access failure remains.
- [ ] Test artifacts/accounts are in an acceptable state for evaluation (or restored via documented process).
- [ ] Checklist results recorded in the execution record above.
