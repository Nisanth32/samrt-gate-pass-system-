# Smart Gate Pass System — Backend

A production-structured Django + Django REST Framework backend for a college **Smart Gate Pass System**, powered exclusively by **MongoDB Atlas via PyMongo** (no Django ORM, no SQLite/MySQL) with stateless **JWT authentication** and **cryptographically random QR pass verification**.

> **Note on Project Root**: Because this workspace was initialized as the dedicated backend directory, `manage.py`, `config/`, `apps/`, `database/`, `common/`, `tests/`, and `docs/` reside directly in the workspace root rather than a nested `backend/` folder.

---

## Architecture Highlights

- **Database**: MongoDB Atlas via `pymongo` (`database/mongodb.py`), using atomic `find_one_and_update` transitions for approvals and gate exit/return events.
- **No ORM Data Layer**: `DATABASES = {}` in `config/settings.py`. Django ORM, Django Admin, ORM auth, and ORM sessions are disabled.
- **Roles**: `STUDENT`, `HOD`, `PRINCIPAL`, `SECURITY`.
- **Approval Workflow**: `PENDING_HOD` -> `PENDING_PRINCIPAL` -> `APPROVED` (with terminal states `REJECTED`, `CANCELLED`, `EXPIRED`).
- **QR Pass Security**:
  - Pass QR codes encode only an opaque cryptographically random token (`secrets.token_urlsafe(32)`), never PII or database credentials.
  - Only the SHA-256 (or HMAC-SHA256 with `QR_TOKEN_PEPPER`) digest is stored in MongoDB (`pass_token_hash`).
  - One approved pass permits one `EXIT` and one `RETURN` within the approved validity window.
- **Audit & Notifications**: In-app notifications (with optional SMTP email delivery) and non-modifiable audit logs for all sensitive actions.

---

## Prerequisites

- **OS**: Windows (PowerShell)
- **Python**: Python 3.12+ (verified on Python 3.15.2 via `py`)
- **Database**: MongoDB Atlas cluster URI (or MongoDB server) for live operation

---

## Setup & Installation (PowerShell)

1. **Create and activate a virtual environment**:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If script execution is restricted in PowerShell, you can run commands directly using `.\.venv\Scripts\python.exe` without activating.)*

2. **Install dependencies**:
   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. **Configure environment variables**:
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` and set strong random secrets and your MongoDB Atlas connection string:
   - `DJANGO_SECRET_KEY`
   - `JWT_SIGNING_SECRET`
   - `MONGODB_URI`
   - `MONGODB_DB_NAME`

4. **Create MongoDB indexes** (once `.env` points to your MongoDB Atlas cluster):
   ```powershell
   .\.venv\Scripts\python.exe manage.py ensure_indexes
   ```

5. **Bootstrap initial Staff accounts (`HOD`, `PRINCIPAL`, `SECURITY`)**:
   ```powershell
   .\.venv\Scripts\python.exe manage.py create_staff
   ```
   This command interactively prompts for role, email, full name, and a masked password (`getpass`).

6. **Run the development server**:
   ```powershell
   .\.venv\Scripts\python.exe manage.py runserver
   ```

---

## Running Tests & Verification

Automated tests run in complete isolation using `mongomock` (never touching production Atlas data):

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

You can also run Django system checks:

```powershell
.\.venv\Scripts\python.exe manage.py check
```

---

## Documentation

- [Architecture Overview](docs/architecture.md)
- [MongoDB Database Schema & Indexes](docs/database-schema.md)
- [REST API Endpoints & Postman Guide](docs/api-endpoints.md)
