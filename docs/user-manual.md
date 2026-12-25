# ADMOSA User Manual

This manual explains how to sign in and use the ADMOSA secure file-management application according to your role. Use fictitious documents and accounts only in the evaluation environment. Never upload personal, confidential, or real company documents.

Screenshots in this manual were captured from the implemented application running locally with synthetic demo data under `config.settings.local` (HTTP localhost). A public deployment uses `config.settings.production` over HTTPS and Caddy; refresh screenshots from the public URL after provisioning if desired. No passwords or real data are shown.

## 1. Accessing the application

1. Open the public HTTPS URL provided by the evaluation coordinator, for example `https://<domain>/`.
2. The login page appears at `/accounts/login/`. If you visit a protected page without signing in, the application redirects you to login.
3. Enter your email address and password and select **Sign in**.
4. On success you land on **Files** (`/files/`). Use the navigation bar to reach the screens available to your role.
5. Select **Log out** in the navigation bar when finished. Closing the browser tab is not a substitute for logging out on a shared computer.

The production site uses HTTPS, an 8-hour session, a Secure/HttpOnly session cookie, and CSRF protection on forms. If you see a certificate warning, stop and report it rather than bypassing the warning.

![Login page](screenshots/01-login.png)

*Login page (local demo).*

### Demo accounts

Passwords are supplied separately through the evaluation coordinator's secure channel. They are not printed here and are not reused from repository defaults.

| Account | Role | Area / managed areas |
|---|---|---|
| `demo.standard@example.test` | Standard user | Operations |
| `demo.areamanager@example.test` | Area manager | Operations |
| `demo.finance@example.test` | Standard user | Finance (isolation example) |
| `demo.manager@example.test` | Manager | Operations and Finance |
| `demo.admin@example.test` | Administrator | No home area; manages all users/areas |

If an account is locked after five failed sign-in attempts from the same browser/IP, wait about 15 minutes before trying again. Failed attempts are recorded in the audit history.

### Navigation by role

| Role | Files / Upload | Audit (navigation label **Audit**) | Users (navigation label **Users**) | Areas (navigation label **Areas**) |
|---|---|---|---|---|
| Standard user | Yes | No (403) | No (403) | No (403) |
| Area manager | Yes (own + standard users in home area) | No (403) | No (403) | No (403) |
| Manager | Yes (own + managed areas) | Yes (scoped) | No (403) | No (403) |
| Administrator | Yes (all) | Yes (all) | Yes | Yes |

Unavailable navigation links are hidden for usability, but typing a restricted URL directly also returns HTTP 403 or a generic 404 for files.

## 2. Files — all roles

All four roles can upload (when active and assigned as required), list, search, download permitted files, and logically delete files they are allowed to delete.

![Manager Files page showing managed-area files, search, upload control, and role-aware actions](screenshots/07-manager-files.png)

*Files page (manager view in local demo).*

### 2.1 Upload a file

1. From the navigation bar choose **Upload** (or the **Upload file** button on `/files/`).
2. Select one file and submit the form.
3. Allowed files:
   - PDF — `.pdf`, `application/pdf`;
   - PNG — `.png`, `image/png`;
   - JPEG — `.jpg` or `.jpeg`, `image/jpeg`.
4. Maximum size is **20 MB per file**. Empty files are rejected.
5. The browser extension, declared content type, and actual file signature must all agree. Renaming a text or HTML file to `.pdf` is rejected. Client-side hints are supplementary; the server performs the authoritative validation.
6. On success the new file appears at the top of your visible list (newest first). On validation failure, read the message on the form and correct the file. Internal paths, bucket names, and storage keys are never shown.

Your upload is owned by you; the application sets the owner and the area at upload time. You cannot choose another user or area.

![Upload form](screenshots/03-upload-form.png)

*Upload form (standard user in local demo).*

![Upload validation error for a text file renamed with a .pdf extension](screenshots/02-upload-validation.png)

*Server-side content validation rejecting a renamed text file (local demo).*

### 2.2 List, search, and paginate

- The **Files** list shows only active (non-deleted) files you are authorized to see.
- Search by part of the original filename. Search is case-insensitive and trims surrounding spaces.
- Use pagination controls to move between pages; 20 files are shown per page (or the configured page size in that view).
- Authorization is applied by the server before search, counts, and pagination. Searching for a filename you are not allowed to see returns no protected rows.
- Deleted files no longer appear.

### 2.3 Download a file

1. Locate the file and choose **Download** (or follow `/files/<file-uuid>/download/` from the list).
2. The application reloads your active permissions and checks the file, then streams the stored bytes through the server. A PDF/image may open or save according to your browser; the response uses an attachment disposition and `nosniff`.
3. No Amazon S3 URL, bucket name, object key, or presigned URL is shown or used by your browser.
4. If the file was deleted, does not exist, or is outside your scope, the response is a generic **404 Not Found** page. This policy avoids confirming whether protected files exist.

![File list showing Download and role-appropriate Delete controls](screenshots/06-area-manager-files.png)

*Download controls, and Delete only for the area manager's own file (local demo).*

### 2.4 Delete a file (logical deletion)

1. Choose **Delete** on a file you are permitted to delete. A confirmation modal shows the filename.
2. Confirm the deletion in the modal. The file becomes unavailable immediately through the application for every role, including its owner and administrators.
3. Deletion is **logical**, not physical: metadata records who deleted it and when, and the stored object remains in S3 for the demo. An administrator may need an approved recovery process for special cases; there is no self-service undelete.
4. After deletion, direct access to the old UUID returns the generic 404. The deletion and denied attempts are recorded in audit history.
5. Which files you can delete depends on your role (see role sections below). If a Delete control is absent, a direct POST attempt is still rejected server-side.

![Delete confirmation modal](screenshots/05-delete-confirmation.png)

*Delete confirmation modal (local demo).*

### 2.5 Error and accessibility notes

- Validation errors appear near the form field or as a banner; authentication errors are deliberately generic.
- Forms have labeled inputs and keyboard-submittable buttons; tables have readable column headers.
- If the service is unavailable, `/healthz` can be used by operators to check database/storage status; end users should report the outage.
- Do not paste passwords, session cookies, or document contents into bug reports. Share the approximate time and any on-screen request ID if support asks for it.

## 3. Standard user

Your file view and actions cover **only files you uploaded**.

1. **Upload** — choose `/files/upload/` and add a PDF/PNG/JPEG up to 20 MB.
2. **List/search** — you see only your own active files; search and pagination apply within them.
3. **Download** — download any of your active files. Attempting another user's UUID (including a Finance or Operations colleague's file) yields generic 404.
4. **Delete** — you may delete only your own files.

You do not have access to **Audit**, **Users**, or **Areas** (403). If an administrator changes your role, area, active status, or managed areas, the change takes effect on your next protected request without signing in again. A disabled account is denied immediately even in an open browser session.

![Standard user files view showing only own files](screenshots/04-standard-files.png)

*Standard user view showing only own files (local demo).*

## 4. Area manager

An area manager belongs to one home area (for example Operations) and has file visibility for that area's standard users.

1. **Upload/list/search** — you see your own files plus files uploaded by standard users whose upload-time area is your home area.
2. **Download** — you may download your own files and standard users' files in your home area. You cannot download files from another area or global manager/administrator files; those return generic 404.
3. **Delete** — you may delete **only files you own**. Standard users' files in your area are visible/downloadable but show no Delete control; a direct delete POST returns 404 and does not remove the file. This is a deliberate separation from managers/administrators.
4. **Audit** — not available (403).
5. **Administration** — not available (403).

If your home area or role changes, your next request uses the new assignment. Files keep their original upload-time area.

![Area manager files view](screenshots/06-area-manager-files.png)

*Area manager view: standard users' Operations files have Download only; the manager's own file has Delete (local demo).*

## 5. Manager

A manager has no home area and is assigned one or more areas (for example Operations and Finance).

1. **Upload** — upload PDF/PNG/JPEG up to 20 MB. Your own uploaded file has no area; it remains accessible to you through ownership (and to administrators).
2. **List/search** — you see your own files plus files whose upload-time area is one of your currently assigned areas, including files uploaded by area managers and standard users in those areas.
3. **Download** — download files in your managed areas and your own files. Files in unmanaged areas (for example Research) are not visible and direct UUID requests return generic 404.
4. **Delete** — you may delete your own files and files in your managed areas, including area managers' files. Use care; deletion is logical and immediate, and is audited.
5. **Audit history** — available at `/audit/`. You see:
   - your own events; and
   - events for actors whose actor-area snapshot (at the time of the event) is in an area you currently manage.
   Filter by action type; results are paginated and authorization is applied before filtering/pagination. You do not see administrator/system-wide events or unrelated-area actors.
6. **Users / Areas** — not available (403).

If an administrator changes your managed areas, file and audit scope updates on your next request.

![Manager audit history filtered to managed-area actors and own events](screenshots/08-manager-audit.png)

*Manager audit view scoped to own events and Operations/Finance actor snapshots (local demo).*

![Manager Files view](screenshots/07-manager-files.png)

*Manager Files view includes files from currently managed areas and own files (local demo).*

## 6. Administrator

Administrators have system-wide file and audit access plus user and area administration. There is **no Django admin site** at `/admin/`; use the application's administration screens.

### 6.1 Files and audit

- **Files** shows all active files across areas and unscoped manager/administrator uploads. You may download and logically delete any active file as needed.
- **Audit** shows all events, including failed logins with no identifiable actor and system-generated events. Filter by action type and paginate. Audit rows cannot be edited or deleted in the application.
- **Audit entries contain:** timestamp, action, outcome/reason, actor identity snapshot (email and area snapshot when applicable), affected file ID/name snapshot, source IP, request ID, and user agent. Passwords, session IDs, tokens, and file contents are never recorded.

![Administrator audit history](screenshots/10-admin-audit.png)

*Administrator audit history with all events and snapshot columns (local demo).*

![Administrator files view](screenshots/09-admin-files.png)

*Administrator Files view across all areas and unscoped uploads (local demo).*

### 6.2 Manage users

Choose **Users** in the navigation bar (`/manage/users/`).

- The list shows email, role, active status, home area, and managed areas, with pagination.
- **Create user** button (`/manage/users/new/`):
  - Email must be unique, case-insensitively. Leading/trailing spaces are normalized.
  - Choose exactly one role:
    - `Standard user` — must have one active home area.
    - `Area manager` — must have one active home area.
    - `Manager` — no home area; must be assigned at least one area for normal operational use.
    - `Administrator` — no home area.
  - Provide a strong initial password through the form; passwords are stored as Argon2id hashes and are never displayed in audit or logs.
  - Inactive areas and stale/out-of-date area selections are rejected. Refresh/reload the form if an area was changed by another administrator.
- **Edit** on a user row (`/manage/users/<id>/edit/`):
  - Change email, role, home area, managed areas, active status, or password.
  - Role/area combinations are validated as above; a manager must retain at least one managed area where applicable.
  - If you deactivate a user, their next protected request is denied immediately, even if they still have a browser session. Their files and audit history remain.
  - **Self-protection:** you cannot change your own role or deactivate your own account. The form/action is blocked server-side.
  - **Last administrator:** the last active administrator cannot be deactivated or demoted. Create/keep another active administrator before changing the current one.
- Changing a user's area/role or managed areas takes effect on that user's next request. Existing files keep their upload-time area.

![Administrator edit user form for a manager](screenshots/12-admin-user-form.png)

*Edit user form for a manager: role, home area, managed-area checkboxes, Active, and optional password change (local demo).*

![Administrator users list](screenshots/11-admin-users.png)

*Users list with roles, home areas, managed areas, and active status (local demo).*

### 6.3 Manage areas

Choose **Areas** in the navigation bar (`/manage/areas/`).

- The list shows each area, active status, and assignment counts.
- **Create area** (`/manage/areas/new/`): names are trimmed; duplicates are rejected case-insensitively. New areas are active by default unless the Active box is cleared.
- **Edit area** (`/manage/areas/<id>/edit/`): rename, activate, or deactivate.
- **Deactivation guard:** an area cannot be deactivated while any active standard user or area manager has it as their home area. Reassign/deactivate those users first. Managers' managed-area assignments are many-to-many; areas may have multiple managers.
- Inactive areas cannot be assigned as a new home or managed area; historical files and audit records remain intact. Existing active assignments are not silently moved elsewhere.

![Administrator areas list](screenshots/13-admin-areas.png)

*Areas list with active flags and assignment counts (local demo).*

## 7. Privacy and safe-use reminders

- Use fictitious documents, names, and areas only; do not upload real personal/company files or password-protected sensitive content.
- Download and handle test documents responsibly; do not share demo account passwords in tickets, chat, or screenshots.
- Report suspected unauthorized access, certificate errors, unexpected file visibility, or broken authorization immediately to the evaluation coordinator.
- Availability during evaluation is maintained by the operator; do not attempt destructive administration actions (for example deactivating accounts needed for review, deleting remaining test evidence, or running Terraform destroy).
