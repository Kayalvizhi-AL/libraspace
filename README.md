# LibraSpace — Full-Stack Multi-User Library Management Platform

> **"Every Book Opens a New World. Find Yours Here."**

LibraSpace is a modern, multi-user, role-based Library Management System built with **HTML5, CSS3, JavaScript, Python (Flask), and MySQL**.

---

## Project Folder Structure

```text
libraspace/
├── run.py                      # Application entry point (local & production WSGI)
├── app_factory.py              # Flask app factory, extensions, security headers
├── requirements.txt            # Python package dependencies
├── .env.example                # Safe template for environment variables
├── .gitignore                  # Excludes secrets, virtualenvs, cache, logs
├── configuration/
│   ├── __init__.py
│   └── config.py               # Development, Testing, and Production configs
├── database/
│   └── __init__.py             # MySQL connection pool, schema.sql, seed data (Phase 2)
├── models/
│   └── __init__.py             # Database model queries (Phase 2+)
├── services/
│   └── __init__.py             # Business logic & transactional workflows (Phase 4+)
├── routes/
│   └── __init__.py             # Flask Blueprints for Public, Auth, Admin, Staff, User
├── templates/                  # Jinja2 HTML templates & reusable components (Phase 3+)
├── static/
│   ├── css/                    # Design system stylesheets & dark/light themes
│   ├── js/                     # Frontend interactivity, Chart.js, barcode scanner
│   └── images/                 # Book covers, brand icons, illustrations
└── tests/                      # Automated pytest suite
```

---

## Local Setup (Phase 1)

### 1. Create and Activate a Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.)*

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and update `SECRET_KEY` and your MySQL credentials (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`).

---

## Railway Deployment (Phase 12)

Railway's current setup is configured in the Railway dashboard. Create a project from this GitHub repository, then provision MySQL and Redis services. In the web service's settings, set the start command to `gunicorn --bind 0.0.0.0:$PORT run:app` and health check path to `/health`.

Set these variables on the web service using the provider's private/internal connection details where available:

| Variable | Value |
|---|---|
| `FLASK_ENV` | `production` |
| `SECRET_KEY` | A newly generated random secret (at least 32 characters) |
| `SESSION_COOKIE_SECURE` | `true` |
| `WTF_CSRF_ENABLED` | `true` |
| `RATELIMIT_STORAGE_URI` | Reference the Redis service's `REDIS_URL` |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Reference MySQL service variables `MYSQLHOST`, `MYSQLPORT`, `MYSQLDATABASE`, `MYSQLUSER`, `MYSQLPASSWORD`, respectively |
| `SEED_ADMIN_PASSWORD`, `SEED_STAFF_PASSWORD`, `SEED_USER_PASSWORD` | Unique strong passwords to use if applying the initial seed |

Never put production credentials in GitHub or commit a real `.env` file. Configure these values in the hosting provider's secret/environment-variable settings.

After confirming the MySQL service and variables are available, run `python -m database.init_db` once from the deployed service environment to create the schema and seed the initial accounts. Deploy the web service and wait for its `/health` check to pass; then test HTTPS login, role-based pages, MySQL-backed catalogue access, and rate limiting before sharing the URL.

Dashboard instructions prepare the service but do not create cloud resources or deploy automatically. Phase 12 remains in progress until the database, Redis service, environment variables, public HTTPS URL, and smoke tests are confirmed.

Generate a secret locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## Development Progress Tracker

- [x] **Phase 1** – Project Setup & Architecture
- [x] **Phase 2** – MySQL Database Schema & Connectivity
- [x] **Phase 3** – Frontend Design System, Landing Page, Login & Register
- [x] **Phase 4** – Authentication & Role-Based Access Control
- [x] **Phase 5** – Admin Dashboard
- [x] **Phase 6** – Staff Dashboard
- [x] **Phase 7** – User Dashboard & Book Discovery
- [x] **Phase 8** – Library Transactions (Issue, Return, Renew, Fines)
- [x] **Phase 9** – Advanced Features (Notifications, Analytics, Barcode, Recommendations)
- [x] **Phase 10** – Security Audit & Multi-User Testing
- [x] **Phase 11** – GitHub Preparation
- [ ] **Phase 12** – Public HTTPS Cloud Deployment (configuration prepared; cloud setup pending)
