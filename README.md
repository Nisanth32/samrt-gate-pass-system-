# Indra Ganesan College of Engineering — Smart Gate Pass System

Full-stack college Smart Gate Pass System organized into separate `backend/` and `frontend/` directories.

## Repository Structure

```text
Gate-pass-system-official/
├── backend/                     # Django + DRF + MongoDB Atlas (PyMongo) API
│   ├── apps/
│   │   ├── accounts/            # Auth, JWT, Email OTP password reset, staff CLI
│   │   ├── approvals/           # HOD approval & direct QR pass issuance
│   │   ├── audit/               # Immutable audit logs
│   │   ├── gatepass/            # Gate pass applications, analytics & CSV export
│   │   ├── notifications/       # In-app alerts, 5-min reminders, overdue alerts, SMTP
│   │   ├── security/            # QR token verification, gate EXIT / RETURN logging
│   │   ├── staff/               # Staff management
│   │   └── students/            # Student profiles & Excel/CSV bulk import
│   ├── common/                  # Shared exceptions, pagination, JSON responses, utils
│   ├── config/                  # Django settings, env loader, root URLs
│   ├── database/                # PyMongo client, indexes & repositories
│   ├── docs/                    # API, architecture, DB schema & Postman collection
│   ├── tests/                   # Automated pytest suite
│   ├── .env.example
│   ├── manage.py
│   ├── pytest.ini
│   ├── README.md
│   └── requirements.txt
├── frontend/                    # React + Vite monochrome institutional web app
│   ├── public/
│   │   └── igce-logo.jpg        # College logo
│   ├── src/
│   │   ├── components/          # Role portals (Student, HOD, Security, Principal) & OTP modal
│   │   ├── services/
│   │   │   └── api.js           # Axios client with JWT refresh interceptor
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   └── style.css
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── .gitignore                   # Root Git ignore rules (Python, Node, .env)
└── README.md                    # Root project overview & quick start
```

## Quick Start

### 1. Backend
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py ensure_indexes
.\.venv\Scripts\python.exe manage.py create_staff
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001
```

### 2. Frontend
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```
