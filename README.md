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

## Render Deployment (Phase 12)

Render can host the Flask web service and a Redis-compatible Key Value service. Render's managed SQL database is PostgreSQL, so LibraSpace also needs a MySQL database from an external provider that permits connections from Render and supports TLS. Keep services in the same region where possible.

1. In the Render Dashboard, create a **Web Service** from this GitHub repository. Set the build command to `pip install -r requirements.txt` and the start command to `gunicorn --bind 0.0.0.0:$PORT run:app`. Set the health check path to `/health`.
2. Create a **Key Value** service in the same region. Copy its internal URL from **Connect → Internal** for the web service's `RATELIMIT_STORAGE_URI`.
3. Provision a TLS-enabled external MySQL database. Configure `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` on the web service. Allow connections from Render according to your database provider's network rules.
4. Download the MySQL provider's CA certificate and add it under the web service's **Environment → Secret Files**, with filename `mysql-ca.pem`. Set `DB_SSL_ENABLED=true` and `DB_SSL_CA=/etc/secrets/mysql-ca.pem`; the connection code verifies both the certificate and server identity.
5. Add `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=true`, and `WTF_CSRF_ENABLED=true`. Set `SECRET_KEY` to a new random value of at least 32 characters. For first-time database setup, also set unique strong `SEED_ADMIN_PASSWORD`, `SEED_STAFF_PASSWORD`, and `SEED_USER_PASSWORD` values.
6. Deploy. From the web service's **Shell** page (available for paid web services), run `python -m database.init_db` once. Alternatively, run it from a machine that can securely reach the external database. Then check `/health` and test HTTPS login, role access, database features, and rate limiting.

Never put production credentials or CA certificates in GitHub. Enter them through Render's environment-variable and secret-file settings. Generate a secret locally with:

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Render configuration does not provision the external MySQL database or deploy automatically. Phase 12 remains in progress until all services, credentials, the public HTTPS URL, and smoke tests are confirmed. See Render's [Flask deployment](https://render.com/docs/deploy-flask), [Key Value](https://render.com/docs/key-value), and [secret files](https://render.com/docs/configure-environment-variables#secret-files) documentation.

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
- [ ] **Phase 12** – Public HTTPS Cloud Deployment (Render selected; cloud setup pending)
