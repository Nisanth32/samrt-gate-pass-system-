# SMART GATE PASS — Database, Local Development & Production Deployment Guide

**Institution:** Indra Ganesan College of Engineering  
**Stack:** Python 3.15+, Django 6.1, Django REST Framework, SimpleJWT, MySQL 8+

---

## 1. MySQL Database Setup (Required Before Running Live Server)

1. Install **MySQL Server 8.0+** (or MariaDB 10.6+) and ensure the MySQL service is running on `127.0.0.1:3306`.
2. Connect as MySQL `root` and create the database and dedicated user:

```sql
CREATE DATABASE smart_gate_pass_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER 'sgps_user'@'localhost' IDENTIFIED BY 'STRONG_DB_PASSWORD';
GRANT ALL PRIVILEGES ON smart_gate_pass_db.* TO 'sgps_user'@'localhost';
FLUSH PRIVILEGES;
```

3. Update `smart_gate_pass/.env` (copy from `.env.example`):

```env
DB_ENGINE=django.db.backends.mysql
DB_NAME=smart_gate_pass_db
DB_USER=sgps_user
DB_PASSWORD=STRONG_DB_PASSWORD
DB_HOST=127.0.0.1
DB_PORT=3306
```

---

## 2. Local Development Setup

```powershell
cd smart_gate_pass
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Apply migrations to MySQL
python manage.py migrate

# Provision initial HOD and Security staff accounts (no public staff signup exists)
python manage.py provision_staff --email hod@igce.edu.in --role HOD --password "StrongHodPassword#2026" --staff
python manage.py provision_staff --email security@igce.edu.in --role SECURITY --password "StrongSecPassword#2026"

# Start development server
python manage.py runserver 0.0.0.0:8000
```

API Documentation URLs when server is running:
- Swagger UI: `http://localhost:8000/api/docs/`
- ReDoc: `http://localhost:8000/api/redoc/`
- OpenAPI YAML Schema: `http://localhost:8000/api/schema/`

---

## 3. Running Automated Tests

Tests use `pytest` + `pytest-django`:

```powershell
cd smart_gate_pass
.\venv\Scripts\pytest.exe
```

To run tests directly against a MySQL test database (when MySQL is installed and `sgps_user` has `CREATE DATABASE` privileges):

```powershell
$env:TEST_USE_MYSQL="true"
.\venv\Scripts\pytest.exe
```

---

## 4. Production Deployment Checklist

1. **Environment Variables**:
   - Set `DJANGO_DEBUG=False`
   - Set a strong 50+ char random `DJANGO_SECRET_KEY`
   - Set `DJANGO_ALLOWED_HOSTS=api.yourcollege.edu.in`
   - Set `FRONTEND_URL=https://gatepass.yourcollege.edu.in`
   - Set `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` strictly to your HTTPS React domain.
   - Set `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `JWT_REFRESH_COOKIE_SECURE=True`.
2. **SMTP Email**:
   - Set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
   - Configure `EMAIL_HOST`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (SMTP App Password).
3. **WSGI/ASGI Application Server & Reverse Proxy**:
   - Run behind Nginx + Gunicorn (`gunicorn backend.wsgi:application --bind 127.0.0.1:8000 --workers 4`) or Uvicorn with TLS termination at Nginx.
   - Collect static files (`python manage.py collectstatic --noinput`) and serve `/static/` and `/media/` via Nginx.
   - Never expose `private_media/qr_codes/` publicly in Nginx; active QR images are served exclusively through the authenticated `/api/student/qr-passes/<id>/image/` endpoint.
4. **Database Backups & Monitoring**:
   - Schedule automated daily `mysqldump --single-transaction` backups of `smart_gate_pass_db`.
   - Enable `django.core.management.commands.flushexpiredtokens` as a daily cron job to prune expired blacklisted JWT refresh tokens.
