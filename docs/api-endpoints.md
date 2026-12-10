# Smart Gate Pass System — REST API & Postman Guide

**Base URL**: `http://127.0.0.1:8000/api/v1/`

---

## Response & Error Conventions

### Standard Success Response
```json
{
  "success": true,
  "message": "Descriptive message",
  "data": {}
}
```

### Paginated List Response
```json
{
  "success": true,
  "message": "OK",
  "data": {
    "items": [],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total": 1,
      "total_pages": 1,
      "has_next": false,
      "has_previous": false
    }
  }
}
```

Query parameters for paginated endpoints: `page` (default `1`, min `1`), `page_size` (default `20`, max `100`).

### Standard Error Response
```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable safe error message",
    "details": null
  }
}
```

Common HTTP status codes:
- `200 OK` / `201 Created`: Success
- `400 Bad Request`: Validation error or malformed ObjectId/query parameter (`VALIDATION_ERROR`, `BAD_REQUEST`)
- `401 Unauthorized`: Missing, invalid, expired, or revoked JWT, or inactive user (`AUTHENTICATION_FAILED`, `TOKEN_EXPIRED`)
- `403 Forbidden`: Insufficient role or cross-student access attempt (`PERMISSION_DENIED`)
- `404 Not Found`: Resource or pass token/code does not exist (`NOT_FOUND`)
- `409 Conflict`: Invalid workflow state transition, duplicate email/student code, or duplicate exit/return (`INVALID_STATE_TRANSITION`, `CONFLICT`)
- `503 Service Unavailable`: MongoDB connectivity failure (`DATABASE_UNAVAILABLE`)

All protected endpoints require header:
`Authorization: Bearer <access_token>`

---

## 1. Health Check

### `GET /api/v1/health/`
- **Allowed Role**: Public (`AllowAny`)
- **Response (`200 OK` or `503 Service Unavailable`)**:
  - `data`: `{ status, service, database, timestamp }`

---

## 2. Authentication & Account

### `POST /api/v1/auth/register/`
- **Allowed Role**: Disabled by default (`ALLOW_PUBLIC_STUDENT_REGISTRATION=False`). Student accounts and IDs are created by HODs via `POST /api/v1/students/`, and students sign in directly with `POST /api/v1/auth/login/`. Returns `403` when disabled.
- **Request Body**:
  - `email` (string, required, valid email)
  - `password` (string, required, 8–128 chars, must include letter and digit)
  - `full_name` (string, required, 2–120 chars)
  - `student_code` (string, optional, max 64)
  - `department` (string, optional, max 100)
  - `academic_year` (string, optional, max 40)
  - `phone` (string, optional, max 32)
  - `hostel_or_residence` (string, optional, max 120)
  - `guardian_contact` (string, optional, max 64)
- **Response (`201 Created`)**: `{ user, student_profile, tokens }`
- **Errors**: `400`, `409` (duplicate email or student_code).

### `POST /api/v1/auth/login/`
- **Allowed Role**: Public (`AllowAny`)
- **Request Body**: `{ email, password }`
- **Response (`200 OK`)**: `{ user, tokens }`
- **Errors**: `400`, `401` (invalid credentials or inactive account).

### `POST /api/v1/auth/refresh/`
- **Allowed Role**: Public (`AllowAny`) — rotates refresh token (old token is atomically revoked).
- **Request Body**: `{ refresh_token }`
- **Response (`200 OK`)**: `{ tokens }`
- **Errors**: `400`, `401` (invalid, expired, or revoked refresh token).

### `POST /api/v1/auth/logout/`
- **Allowed Role**: Any active authenticated user
- **Request Body**: `{ refresh_token }`
- **Response (`200 OK`)**: `data: null`
- **Errors**: `401`, `403` (attempting to revoke another user's token).

### `POST /api/v1/auth/change-password/`
- **Allowed Role**: Any active authenticated user
- **Request Body**: `{ current_password, new_password }`
- **Response (`200 OK`)**: `data: null` (revokes all active refresh tokens for user)
- **Errors**: `400`, `401` (incorrect current password).

### `GET /api/v1/auth/me/` & `PATCH /api/v1/auth/me/`
- **Allowed Role**: Any active authenticated user
- **`GET` Response (`200 OK`)**: `{ user, profile }`
- **`PATCH` Request Body**: `{ full_name }`
- **`PATCH` Response (`200 OK`)**: `{ user, profile }`

---

## 3. Student & Staff Provisioning and Profiles

### `POST /api/v1/students/`
- **Allowed Role**: `HOD` (creates a `STUDENT` account and student ID/profile)
- **Request Body**: `{ email, password, full_name, student_code, department, academic_year, phone, hostel_or_residence, guardian_contact }` (`student_code`..`guardian_contact` optional)
- **Response (`201 Created`)**: `{ user, student_profile }`

### `GET /api/v1/students/`
- **Allowed Role**: `HOD`, `PRINCIPAL`
- **Query Filters**: `department`, `student_code`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated list of student profiles.

### `GET /api/v1/students/profile/` & `PATCH /api/v1/students/profile/`
- **Allowed Role**: `STUDENT` (own profile only)
- **`PATCH` Request Body**: any subset of `{ student_code, department, academic_year, phone, hostel_or_residence, guardian_contact }`
- **Response (`200 OK`)**: `{ user, student_profile }`

### `POST /api/v1/staff/`
- **Allowed Role**: `HOD` (may create `SECURITY`), `PRINCIPAL` (may create `SECURITY` or `HOD`). `PRINCIPAL` accounts must be created via `manage.py create_staff`.
- **Request Body**: `{ email, password, full_name, role, staff_code, department, designation, phone }`
- **Response (`201 Created`)**: `{ user, staff_profile }`

### `GET /api/v1/staff/`
- **Allowed Role**: `HOD`, `PRINCIPAL`
- **Query Filters**: `role`, `department`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated list of staff profiles.

### `GET /api/v1/staff/profile/` & `PATCH /api/v1/staff/profile/`
- **Allowed Role**: `HOD`, `PRINCIPAL`, `SECURITY` (own profile only)
- **`PATCH` Request Body**: any subset of `{ staff_code, department, designation, phone }`
- **Response (`200 OK`)**: `{ user, staff_profile }`

---

## 4. Gate Pass Applications

### `POST /api/v1/gate-passes/`
- **Allowed Role**: `STUDENT`
- **Request Body**:
  - `reason` (string, required, 5–500 chars)
  - `destination` (string, required, 2–200 chars)
  - `category` (optional: `PERSONAL | MEDICAL | ACADEMIC | HOME | OTHER`, default `OTHER`)
  - `departure_time` (ISO-8601 datetime, required; cannot be in the past beyond 5 min)
  - `expected_return_time` (ISO-8601 datetime, required; must be after `departure_time` and within `PASS_MAX_DURATION_HOURS`)
- **Response (`201 Created`)**: Gate pass object in `PENDING_HOD` status (`pass_state: "NOT_ISSUED"`).

### `GET /api/v1/gate-passes/`
- **Allowed Role**: `STUDENT` (returns only the authenticated student's own applications)
- **Query Filters**: `status`, `category`, `from_date`, `to_date`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated list of student's gate pass objects.

### `GET /api/v1/gate-passes/<pass_id>/`
- **Allowed Role**: `STUDENT` (owner only), `HOD`, `PRINCIPAL`, `SECURITY`
- **Response (`200 OK`)**: Gate pass detail (internal token hashes/nonces omitted).
- **Errors**: `403` if another student requests it; `404` if not found.

### `POST /api/v1/gate-passes/<pass_id>/cancel/`
- **Allowed Role**: `STUDENT` (owner only)
- **Request Body**: `{ reason }` (optional)
- **Allowed From Status**: `PENDING_HOD` or `PENDING_PRINCIPAL` only.
- **Response (`200 OK`)**: Updated gate pass with `status: "CANCELLED"`.
- **Errors**: `403` (not owner), `409` (already approved/rejected/cancelled/expired).

---

## 5. HOD & Principal Approvals

### `GET /api/v1/approvals/hod/pending/`
- **Allowed Role**: `HOD`
- **Query Filters**: `status` (defaults to `PENDING_HOD`, or `ALL`), `department`, `category`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated review queue.

### `GET /api/v1/approvals/hod/<pass_id>/`
- **Allowed Role**: `HOD`
- **Response (`200 OK`)**: `{ gate_pass, approval_actions }`

### `POST /api/v1/approvals/hod/<pass_id>/approve/`
- **Allowed Role**: `HOD`
- **Request Body**: `{ comment }` (optional)
- **Transition**: `PENDING_HOD` -> `PENDING_PRINCIPAL`
- **Response (`200 OK`)**: Updated gate pass object.

### `POST /api/v1/approvals/hod/<pass_id>/reject/`
- **Allowed Role**: `HOD`
- **Request Body**: `{ reason }` (required, 3–500 chars)
- **Transition**: `PENDING_HOD` -> `REJECTED`
- **Response (`200 OK`)**: Updated gate pass object.

### `GET /api/v1/approvals/principal/pending/`
- **Allowed Role**: `PRINCIPAL`
- **Query Filters**: `status` (defaults to `PENDING_PRINCIPAL`, or `ALL`), `department`, `category`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated review queue.

### `GET /api/v1/approvals/principal/<pass_id>/`
- **Allowed Role**: `PRINCIPAL`
- **Response (`200 OK`)**: `{ gate_pass, approval_actions }`

### `POST /api/v1/approvals/principal/<pass_id>/approve/`
- **Allowed Role**: `PRINCIPAL`
- **Request Body**: `{ comment }` (optional)
- **Transition**: `PENDING_PRINCIPAL` -> `APPROVED` (`pass_state: "ACTIVE"`, generates `pass_code` and hashed QR credentials)
- **Response (`200 OK`)**: Updated gate pass object with `pass_code`, `issued_at`, `valid_from`, `expires_at`.

### `POST /api/v1/approvals/principal/<pass_id>/reject/`
- **Allowed Role**: `PRINCIPAL`
- **Request Body**: `{ reason }` (required, 3–500 chars)
- **Transition**: `PENDING_PRINCIPAL` -> `REJECTED`
- **Response (`200 OK`)**: Updated gate pass object.

---

## 6. Issued Pass & QR Code

### `GET /api/v1/passes/<pass_id>/`
- **Allowed Role**: `STUDENT` (owner only), `HOD`, `PRINCIPAL`, `SECURITY`
- **Response (`200 OK`)**: Issued pass summary (`APPROVED` or `EXPIRED`).
- **Errors**: `403`, `404`, `409` (if pass not yet issued by Principal).

### `GET /api/v1/passes/<pass_id>/qr/`
- **Allowed Role**: `STUDENT` (owner only)
- **Query Params**:
  - Default (no param): returns `Content-Type: image/png` binary PNG image of the QR code encoding only the opaque `qr_token` (with `Cache-Control: no-store`).
  - `?output=json`: returns JSON `{ pass_id, pass_code, pass_state, qr_token, valid_from, expires_at }` for API/Postman testing.
- **Errors**: `403` (not owner), `409` (if pending, rejected, cancelled, expired, or completed).

---

## 7. Security Verification & Gate Events

### `POST /api/v1/security/verify/`
- **Allowed Role**: `SECURITY`
- **Request Body**: `{ qr_token }` or `{ pass_code }`, plus optional `{ gate_name, notes }`
- **Response (`200 OK`)**:
  ```json
  {
    "success": true,
    "message": "Gate pass verified successfully.",
    "data": {
      "valid": true,
      "pass": {
        "pass_id": "...",
        "pass_code": "GP-20261209-A1B2C3",
        "status": "APPROVED",
        "pass_state": "ACTIVE",
        "allowed_next_action": "EXIT",
        "student_name": "Student Name",
        "student_code": "STU001",
        "department": "CSE",
        "destination": "City Hospital",
        "category": "MEDICAL",
        "valid_from": "...",
        "expires_at": "...",
        "exited_at": null,
        "returned_at": null
      },
      "event": {}
    }
  }
  ```
- **Errors**: `404` (invalid token/code), `409` (not approved, cancelled, rejected, expired, outside validity window, or already completed).

### `POST /api/v1/security/exit/`
- **Allowed Role**: `SECURITY`
- **Request Body**: `{ qr_token }` or `{ pass_code }`, plus optional `{ gate_name, notes }`
- **Transition**: `pass_state: ACTIVE -> EXITED` (atomic)
- **Response (`200 OK`)**: `{ pass, event }`
- **Errors**: `404`, `409` (already exited, completed, expired, cancelled, or outside window).

### `POST /api/v1/security/return/`
- **Allowed Role**: `SECURITY`
- **Request Body**: `{ qr_token }` or `{ pass_code }`, plus optional `{ gate_name, notes }`
- **Transition**: `pass_state: EXITED -> COMPLETED` (atomic)
- **Response (`200 OK`)**: `{ pass, event }`
- **Errors**: `404`, `409` (not exited yet, already returned, expired, or cancelled).

### `GET /api/v1/security/events/`
- **Allowed Role**: `HOD`, `PRINCIPAL`, `SECURITY`
- **Query Filters**: `pass_id`, `event_type`, `outcome`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated list of `security_events`.

---

## 8. Notifications

### `GET /api/v1/notifications/`
- **Allowed Role**: Any active authenticated user (own notifications only)
- **Query Filters**: `is_read` (`true` | `false`), `page`, `page_size`
- **Response (`200 OK`)**: Paginated notification list.

### `POST /api/v1/notifications/<notification_id>/read/`
- **Allowed Role**: Any active authenticated user (owner only)
- **Response (`200 OK`)**: Updated notification with `is_read: true`.

### `POST /api/v1/notifications/read-all/`
- **Allowed Role**: Any active authenticated user
- **Response (`200 OK`)**: `{ marked_count }`

---

## 9. Audit Logs

### `GET /api/v1/audit/logs/`
- **Allowed Role**: `HOD`, `PRINCIPAL` (Students and Security receive `403 Forbidden`; read-only, no update/delete endpoints)
- **Query Filters**: `action`, `actor_user_id`, `target_type`, `target_id`, `page`, `page_size`
- **Response (`200 OK`)**: Paginated audit trail.

---

## Postman End-to-End Testing Flow

1. Bootstrap initial `PRINCIPAL` (and initial `HOD`/`SECURITY` or have Principal create `HOD` via `POST /api/v1/staff/`) using `py manage.py create_staff`.
2. Start server: `py manage.py runserver`.
3. `GET {{base_url}}/api/v1/health/` -> verify `database: "connected"`.
4. `POST {{base_url}}/api/v1/auth/login/` as HOD -> save `hod_token`.
5. `POST {{base_url}}/api/v1/students/` (Bearer `hod_token`) -> HOD creates student account + student ID; student signs in via `POST {{base_url}}/api/v1/auth/login/`, save `tokens.access_token` as `student_token`.
6. `POST {{base_url}}/api/v1/gate-passes/` (Bearer `student_token`) -> submit application, save `data.id` as `pass_id`.
7. `GET {{base_url}}/api/v1/approvals/hod/pending/` and `POST {{base_url}}/api/v1/approvals/hod/{{pass_id}}/approve/` (Bearer `hod_token`).
8. `POST {{base_url}}/api/v1/auth/login/` as Principal -> save `principal_token`, then `POST {{base_url}}/api/v1/approvals/principal/{{pass_id}}/approve/`.
9. As Student: `GET {{base_url}}/api/v1/passes/{{pass_id}}/qr/` (PNG image) or `GET {{base_url}}/api/v1/passes/{{pass_id}}/qr/?output=json` (save `data.qr_token` as `qr_token`).
10. `POST {{base_url}}/api/v1/auth/login/` as Security -> save `security_token`:
    - `POST {{base_url}}/api/v1/security/verify/` with `{ "qr_token": "{{qr_token}}" }`
    - `POST {{base_url}}/api/v1/security/exit/` with `{ "qr_token": "{{qr_token}}", "gate_name": "Main Gate" }`
    - `POST {{base_url}}/api/v1/security/return/` with `{ "qr_token": "{{qr_token}}", "gate_name": "Main Gate" }`
