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

Run the Flask web service, MySQL, and Redis in the **same Railway project and environment**. The app can then use Railway's private network for database and rate-limiter connections; do not enable public TCP access for MySQL or Redis.

1. In Railway, create a project and add a service from this GitHub repository (`Kayalvizhi-AL/libraspace`, branch `master`). Railway should detect the Python project from `requirements.txt`.
2. Add **MySQL** and **Redis** services to the same project and environment. Name the services `MySQL` and `Redis` to match the references below.
3. In the app service's settings, set the start command to `gunicorn --bind 0.0.0.0:$PORT run:app` and health check path to `/health`.
4. In the app service's **Variables** tab, add these environment variables. Use Railway's reference-variable picker or the shown syntax:

   | Variable | Value |
   |---|---|
   | `FLASK_ENV` | `production` |
   | `SECRET_KEY` | A new random secret (at least 32 characters) |
   | `SESSION_COOKIE_SECURE` | `true` |
   | `WTF_CSRF_ENABLED` | `true` |
   | `DB_HOST` | `${{MySQL.MYSQLHOST}}` |
   | `DB_PORT` | `${{MySQL.MYSQLPORT}}` |
   | `DB_NAME` | `${{MySQL.MYSQLDATABASE}}` |
   | `DB_USER` | `${{MySQL.MYSQLUSER}}` |
   | `DB_PASSWORD` | `${{MySQL.MYSQLPASSWORD}}` |
   | `RATELIMIT_STORAGE_URI` | `${{Redis.REDIS_URL}}` |
   | `SEED_ADMIN_PASSWORD`, `SEED_STAFF_PASSWORD`, `SEED_USER_PASSWORD` | Unique strong passwords for the first seed |

5. Apply the staged variable changes and deploy the app. In the app service shell, run `python -m database.init_db` once to create the schema and seed initial accounts. Railway CLI users can run `railway ssh -s <app-service-name> -- python -m database.init_db` after linking the project and authenticating. Avoid rerunning the seed with defaults.
6. In the app service's **Settings → Networking**, generate a public domain. Check `/health` and test HTTPS login, role access, catalogue/database features, and rate limiting.

Keep MySQL and Redis on private networking. Never put production credentials in GitHub or commit a real `.env` file. Generate a secret locally with:

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Railway's config-as-code is deprecated for newly created services, so use the dashboard's build/start and environment settings. Phase 12 remains in progress until the app is deployed, the public HTTPS domain is verified, and smoke tests pass. See Railway's [services](https://docs.railway.com/services), [MySQL](https://docs.railway.com/databases/mysql), [Redis](https://docs.railway.com/databases/redis), [variables](https://docs.railway.com/variables), and [SSH](https://docs.railway.com/cli/ssh) documentation.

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
- [ ] **Phase 12** – Public HTTPS Cloud Deployment (Railway selected; cloud setup pending)
