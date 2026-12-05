# Smart Gate Pass Management System — Django + MySQL Backend

**Institution:** Indra Ganesan College of Engineering (IGCE)  
**API Base Path:** `/api/`  
**Interactive API Docs:** `/api/docs/` (Swagger UI), `/api/redoc/` (ReDoc), `/api/schema/` (OpenAPI YAML/JSON)

---

## 1. Architecture Overview

```text
backend/
├── manage.py
├── requirements.txt
├── pytest.ini
├── .env.example
├── config/          # Django settings, MySQL config, URLs, pagination, exceptions
├── accounts/        # Custom email User model, JWT + HttpOnly cookies, RBAC, AuditLog, provision_staff CLI
├── students/        # StudentProfile, HOD student management, photo upload validation, Student dashboard
├── gatepasses/      # GatePassApplication, atomic HOD approve/reject, HOD dashboard
├── qrpasses/        # Cryptographic random token generation, SHA-256 hashing, private PNG QR storage
├── security/        # GateExitRecord, GateReturnRecord, OUT/IN QR scan, manual return, outside list
├── notifications/   # In-app Notification + EmailLog delivery tracking + SMTP dispatch
├── reports/         # HOD analytics & CSV exports (with CSV injection sanitization)
└── tests/           # Automated pytest + pytest-django suite
```

---

## 2. Local Development Setup

### Prerequisites
- Python 3.12+ (tested on Python 3.15.2)
- MySQL 8.0+ running locally (or Docker MySQL)

### 2.1 Create & Activate Virtual Environment
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2.2 Configure Environment Variables
Copy `.env.example` to `.env` and set your MySQL & SMTP credentials:
```powershell
Copy-Item .env.example .env
```

### 2.3 MySQL Database Setup
Log into MySQL as an admin user and create the database & user:
```sql
CREATE DATABASE smart_gate_pass CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'sgp_user'@'localhost' IDENTIFIED BY 'change-me-db-password';
GRANT ALL PRIVILEGES ON smart_gate_pass.* TO 'sgp_user'@'localhost';
FLUSH PRIVILEGES;
```

### 2.4 Apply Migrations & Provision Staff Accounts
No public staff registration exists. Provision initial HOD and Security accounts via CLI:
```powershell
python manage.py migrate
python manage.py provision_staff --email hod.cse@igce.edu.in --role HOD
python manage.py provision_staff --email security.gate1@igce.edu.in --role SECURITY
```

### 2.5 Run Development Server
```powershell
python manage.py runserver 0.0.0.0:8000
```

---

## 3. Running Automated Tests

Run the full `pytest` suite (uses `config.test_settings`):
```powershell
.\.venv\Scripts\pytest.exe
```

To run the test suite directly against MySQL:
```powershell
$env:TEST_USE_MYSQL="True"
.\.venv\Scripts\pytest.exe
```

---

## 4. API Endpoint Summary

### Authentication (`/api/auth/`)
- `POST /api/auth/login/` — Email + password login (access JWT in JSON, refresh JWT in `HttpOnly` cookie)
- `POST /api/auth/token/refresh/` — Rotate refresh cookie & issue new access token
- `POST /api/auth/logout/` — Blacklist refresh token & clear cookie
- `GET /api/auth/profile/` — Current authenticated user profile
- `POST /api/auth/change-password/` — Authenticated password change
- `POST /api/auth/forgot-password/` — Request password reset email
- `POST /api/auth/reset-password/` — Confirm password reset with `uid` and `token`

### Student (`/api/student/`)
- `GET /api/student/dashboard/`
- `GET /api/student/profile/`
- `GET /api/student/applications/`
- `POST /api/student/applications/`
- `GET /api/student/applications/{id}/`
- `GET /api/student/qr-passes/`
- `GET /api/student/qr-passes/{id}/image/`
- `GET /api/student/notifications/`

### HOD (`/api/hod/`)
- `GET /api/hod/dashboard/`
- `GET /api/hod/students/` & `POST /api/hod/students/`
- `GET /api/hod/students/{id}/` & `PATCH /api/hod/students/{id}/`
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
- `POST /api/security/scan-out/`
- `POST /api/security/scan-in/`
- `GET /api/security/students-outside/`
- `POST /api/security/manual-return/`
- `GET /api/security/scan-history/`

### Notifications (`/api/notifications/`)
- `GET /api/notifications/`
- `PATCH /api/notifications/{id}/read/`
- `POST /api/notifications/read-all/`

---

## 5. Production Deployment Checklist

1. Set `DJANGO_DEBUG=False` and generate a strong 50+ char `DJANGO_SECRET_KEY`.
2. Configure `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, and `FRONTEND_URL` to your HTTPS production domain.
3. Set `JWT_COOKIE_SECURE=True`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`.
4. Configure production SMTP credentials (`EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`).
5. Run `python manage.py collectstatic --noinput` and `python manage.py migrate`.
6. Serve behind Gunicorn/Uvicorn + Nginx with TLS termination; never expose `qr_storage/` directly via Nginx static rules.
