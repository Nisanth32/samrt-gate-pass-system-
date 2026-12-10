# MongoDB Database Schema & Indexes

All timestamps are stored as **UTC-aware BSON `Date`** values and serialized as ISO-8601 strings ending in `Z`. Document identifiers are stored as **BSON `ObjectId`** and serialized as 24-character hex strings (`id`).

---

## Collections Overview

1. `users` — Authentication identities, role, password hashes, and account status.
2. `students` — Student profile attributes linked 1:1 with `users`.
3. `staff` — Staff profile attributes (`HOD`, `PRINCIPAL`, `SECURITY`) linked 1:1 with `users`.
4. `refresh_tokens` — Revocable refresh JWT metadata with TTL expiration.
5. `gate_passes` — Gate pass applications, approval snapshots, and active QR pass metadata.
6. `approval_actions` — Immutable history of HOD and Principal decisions.
7. `security_events` — Gate verification, exit, and return event records.
8. `notifications` — In-app notification feed with optional email delivery status.
9. `audit_logs` — Append-only audit trail for security-relevant actions.

---

## Detailed Collection Schemas & Indexes

### 1. `users`
- `_id`: `ObjectId`
- `email`: `string` (trimmed, lowercased)
- `full_name`: `string`
- `password_hash`: `string` (Django PBKDF2-SHA256 hash; never plaintext)
- `role`: `string` (`STUDENT | HOD | PRINCIPAL | SECURITY`)
- `is_active`: `boolean`
- `created_at`: `datetime` (UTC)
- `updated_at`: `datetime` (UTC)
- `last_login_at`: `datetime | null` (UTC)

**Indexes**:
- `uq_users_email`: `{ email: 1 }` (`unique: true`) — enforces unique normalized login identifier and fast login lookup.
- `idx_users_role_active`: `{ role: 1, is_active: 1 }` — supports querying active staff recipients (e.g., HOD/Principal notifications) and role listings.

### 2. `students`
- `_id`: `ObjectId`
- `user_id`: `ObjectId` (`users._id`)
- `student_code`: `string | null` (configurable optional college roll/ID)
- `department`: `string | null` (configurable optional string)
- `academic_year`: `string | null` (configurable optional string)
- `phone`: `string | null`
- `hostel_or_residence`: `string | null`
- `guardian_contact`: `string | null`
- `created_at`: `datetime` (UTC)
- `updated_at`: `datetime` (UTC)

**Indexes**:
- `uq_students_user_id`: `{ user_id: 1 }` (`unique: true`) — enforces 1:1 relationship with `users`.
- `uq_students_student_code_sparse`: `{ student_code: 1 }` (`unique: true`, `sparse: true`) — prevents duplicate college IDs when supplied while allowing omitted IDs.

### 3. `staff`
- `_id`: `ObjectId`
- `user_id`: `ObjectId` (`users._id`)
- `role`: `string` (`HOD | PRINCIPAL | SECURITY`)
- `staff_code`: `string | null`
- `department`: `string | null`
- `designation`: `string | null`
- `phone`: `string | null`
- `created_at`: `datetime` (UTC)
- `updated_at`: `datetime` (UTC)

**Indexes**:
- `uq_staff_user_id`: `{ user_id: 1 }` (`unique: true`) — enforces 1:1 relationship with `users`.
- `idx_staff_role_department`: `{ role: 1, department: 1 }` — supports routing notifications to department HODs or Principal.

### 4. `refresh_tokens`
- `_id`: `ObjectId`
- `user_id`: `ObjectId` (`users._id`)
- `jti`: `string`
- `token_hash`: `string` (SHA-256/HMAC digest of refresh token)
- `revoked`: `boolean`
- `revoked_at`: `datetime | null`
- `expires_at`: `datetime` (UTC)
- `created_at`: `datetime` (UTC)

**Indexes**:
- `uq_refresh_tokens_jti`: `{ jti: 1 }` (`unique: true`) — fast lookup and revocation by JWT ID.
- `uq_refresh_tokens_token_hash`: `{ token_hash: 1 }` (`unique: true`) — prevents token replay across rotations.
- `idx_refresh_tokens_user_revoked`: `{ user_id: 1, revoked: 1 }` — revokes all active sessions for a user on password change.
- `ttl_refresh_tokens_expires_at`: `{ expires_at: 1 }` (`expireAfterSeconds: 0`) — automatic MongoDB TTL cleanup of expired tokens.

### 5. `gate_passes`
- `_id`: `ObjectId`
- `student_user_id`: `ObjectId` (`users._id`)
- `student_profile_id`: `ObjectId` (`students._id`)
- `student_name`: `string`
- `student_code`: `string | null`
- `department`: `string | null`
- `reason`: `string`
- `destination`: `string`
- `category`: `string` (`PERSONAL | MEDICAL | ACADEMIC | HOME | OTHER`)
- `departure_time`: `datetime` (UTC)
- `expected_return_time`: `datetime` (UTC; also pass expiry time)
- `status`: `string` (`PENDING_HOD | PENDING_PRINCIPAL | APPROVED | REJECTED | CANCELLED | EXPIRED`)
- `pass_state`: `string` (`NOT_ISSUED | ACTIVE | EXITED | COMPLETED | EXPIRED | CANCELLED`)
- `hod_decision`: `object | null` (`{ actor_user_id, actor_name, decision, comment, decided_at }`)
- `principal_decision`: `object | null` (`{ actor_user_id, actor_name, decision, comment, decided_at }`)
- `rejected_by_role`: `string | null`
- `rejection_reason`: `string | null`
- `cancelled_at`: `datetime | null`
- `pass_code`: `string | null` (human-readable pass code set on final approval)
- `pass_nonce`: `string | null` (256-bit random nonce used to derive QR token)
- `pass_token_hash`: `string | null` (SHA-256 digest of QR token; indexed for verification)
- `issued_at`: `datetime | null`
- `valid_from`: `datetime | null`
- `expires_at`: `datetime | null`
- `exited_at`: `datetime | null`
- `returned_at`: `datetime | null`
- `created_at`: `datetime` (UTC)
- `updated_at`: `datetime` (UTC)

**Indexes**:
- `uq_gate_passes_token_hash`: `{ pass_token_hash: 1 }` (`unique: true`, `sparse: true`) — O(1) QR token lookup during gate verification.
- `uq_gate_passes_pass_code`: `{ pass_code: 1 }` (`unique: true`, `sparse: true`) — unique public pass identifier and manual code verification.
- `idx_gate_passes_student_created`: `{ student_user_id: 1, created_at: -1 }` — student's own applications sorted newest first.
- `idx_gate_passes_student_status`: `{ student_user_id: 1, status: 1, created_at: -1 }` — student's status-filtered lists.
- `idx_gate_passes_status_created`: `{ status: 1, created_at: 1 }` — HOD & Principal pending review queues.
- `idx_gate_passes_status_dept_created`: `{ status: 1, department: 1, created_at: 1 }` — department-filtered HOD review queues.
- `idx_gate_passes_active_expiry`: `{ status: 1, pass_state: 1, expires_at: 1 }` — active pass lookups and expiry checks.

### 6. `approval_actions`
- `_id`: `ObjectId`
- `gate_pass_id`: `ObjectId` (`gate_passes._id`)
- `stage`: `string` (`HOD | PRINCIPAL`)
- `decision`: `string` (`APPROVED | REJECTED`)
- `actor_user_id`: `ObjectId` (`users._id`)
- `actor_name`: `string`
- `actor_role`: `string`
- `comment`: `string | null`
- `previous_status`: `string`
- `new_status`: `string`
- `created_at`: `datetime` (UTC)

**Indexes**:
- `idx_approval_actions_pass_created`: `{ gate_pass_id: 1, created_at: 1 }` — approval timeline for a pass.
- `idx_approval_actions_actor_created`: `{ actor_user_id: 1, created_at: -1 }` — decisions made by an approver.

### 7. `security_events`
- `_id`: `ObjectId`
- `gate_pass_id`: `ObjectId` (`gate_passes._id`)
- `student_user_id`: `ObjectId`
- `pass_code`: `string`
- `event_type`: `string` (`VERIFY | EXIT | RETURN | VERIFY_FAILED`)
- `outcome`: `string` (`ALLOWED | DENIED`)
- `reason`: `string | null`
- `security_user_id`: `ObjectId` (`users._id`)
- `security_user_name`: `string`
- `gate_name`: `string | null`
- `notes`: `string | null`
- `recorded_at`: `datetime` (UTC)

**Indexes**:
- `idx_security_events_pass_time`: `{ gate_pass_id: 1, recorded_at: 1 }` — gate event history for a pass.
- `uq_security_events_single_exit_return`: `{ single_use_key: 1 }` (`unique: true`, `sparse: true`, populated as `<gate_pass_id>:<EXIT|RETURN>` only when `outcome == "ALLOWED"`) — DB-level guard against duplicate exit or duplicate return.
- `idx_security_events_actor_time`: `{ security_user_id: 1, recorded_at: -1 }` — security officer's recorded event log.

### 8. `notifications`
- `_id`: `ObjectId`
- `recipient_user_id`: `ObjectId` (`users._id`)
- `event_type`: `string`
- `title`: `string`
- `message`: `string`
- `related_pass_id`: `ObjectId | null`
- `is_read`: `boolean`
- `read_at`: `datetime | null`
- `email_status`: `string` (`SKIPPED_NOT_CONFIGURED | SENT | FAILED`)
- `created_at`: `datetime` (UTC)

**Indexes**:
- `idx_notifications_recipient_created`: `{ recipient_user_id: 1, created_at: -1 }` — user notification inbox.
- `idx_notifications_recipient_unread`: `{ recipient_user_id: 1, is_read: 1, created_at: -1 }` — unread count and unread filter.

### 9. `audit_logs`
- `_id`: `ObjectId`
- `actor_user_id`: `ObjectId | null`
- `actor_role`: `string | null`
- `action`: `string`
- `target_type`: `string`
- `target_id`: `string`
- `metadata`: `object` (sanitized non-secret fields)
- `ip_address`: `string | null`
- `user_agent`: `string | null`
- `created_at`: `datetime` (UTC)

**Indexes**:
- `idx_audit_logs_created`: `{ created_at: -1 }` — chronological audit log queries.
- `idx_audit_logs_action_created`: `{ action: 1, created_at: -1 }` — filtering by audit action.
- `idx_audit_logs_actor_created`: `{ actor_user_id: 1, created_at: -1 }` — filtering by actor.
- `idx_audit_logs_target_created`: `{ target_type: 1, target_id: 1, created_at: -1 }` — filtering by target resource.
