# SMART GATE PASS — React + TypeScript Frontend Integration Guide

> **Note:** No existing React frontend directory was found inside `SGPS-Backend` during workspace inspection. Place `sgpsApiClient.ts` into your React project (e.g. `src/services/api.ts`) without altering your Premium White UI components.

---

## 1. Environment Configuration in React (Vite)

Add to your React `.env`:

```env
VITE_API_BASE_URL=http://localhost:8000/api
```

---

## 2. Authentication & Secure Token Flow

- **Access Token**: Kept in React memory (or auth context state) and attached as `Authorization: Bearer <access>` on requests.
- **Refresh Token**: Stored securely by Django in an **`HttpOnly` cookie** (`sgps_refresh_token`, scoped to `/api/auth/`). Never store refresh tokens or passwords in `localStorage`.
- Axios/Fetch requests **must** send credentials (`withCredentials: true` in Axios or `credentials: 'include'` in Fetch) so the `HttpOnly` refresh cookie is sent automatically to `/api/auth/token/refresh/` and `/api/auth/logout/`.

### Role-Based Redirect After `POST /api/auth/login/`

```ts
const { access, user } = await authApi.login(email, password);
// Redirect based on user.role:
// 'STUDENT'  -> /student/dashboard
// 'HOD'      -> /hod/dashboard
// 'SECURITY' -> /security/dashboard
```

---

## 3. Endpoint Quick Reference

### Authentication (`/api/auth/`)
- `POST /api/auth/login/`
- `POST /api/auth/token/refresh/`
- `POST /api/auth/logout/`
- `GET /api/auth/profile/`
- `POST /api/auth/change-password/`
- `POST /api/auth/forgot-password/`
- `POST /api/auth/reset-password/`

### Student (`/api/student/`)
- `GET /api/student/dashboard/`
- `GET /api/student/profile/`
- `GET /api/student/applications/`
- `POST /api/student/applications/`
- `GET /api/student/applications/{id}/`
- `GET /api/student/qr-passes/` (returns `qr_image_base64` for active QR display)
- `GET /api/student/notifications/`

### HOD (`/api/hod/`)
- `GET /api/hod/dashboard/`
- `GET /api/hod/students/` (`?search=`, `?department=`, `?section=`, `?academic_year=`, `?residence_type=`, `?is_active=`)
- `POST /api/hod/students/` (supports `multipart/form-data` for `profile_photo`)
- `GET /api/hod/students/{id}/`
- `PATCH /api/hod/students/{id}/`
- `GET /api/hod/applications/pending/`
- `POST /api/hod/applications/{id}/approve/`
- `POST /api/hod/applications/{id}/reject/`
- `GET /api/hod/applications/approved/`
- `GET /api/hod/applications/rejected/`
- `GET /api/hod/exit-records/`
- `GET /api/hod/return-records/`
- `GET /api/hod/students-outside/`
- `GET /api/hod/analytics/`
- `GET /api/hod/export/exit-csv/`
- `GET /api/hod/export/return-csv/`
- `GET /api/hod/export/student-history-csv/`
- `GET /api/hod/export/daily-csv/`
- `GET /api/hod/export/monthly-csv/`

### Security (`/api/security/`)
- `GET /api/security/dashboard/`
- `POST /api/security/scan-out/` (`{ token }`)
- `POST /api/security/scan-in/` (`{ token }`)
- `GET /api/security/students-outside/` (`?search=`)
- `POST /api/security/manual-return/` (`{ application_id }` or `{ application_number }` or `{ register_number }`)
- `GET /api/security/scan-history/`

### Notifications (`/api/notifications/`)
- `GET /api/notifications/`
- `PATCH /api/notifications/{id}/read/`
- `POST /api/notifications/read-all/`
