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

## Development Progress Tracker

- [x] **Phase 1** – Project Setup & Architecture
- [ ] **Phase 2** – MySQL Database Schema & Connectivity
- [ ] **Phase 3** – Frontend Design System, Landing Page, Login & Register
- [ ] **Phase 4** – Authentication & Role-Based Access Control
- [ ] **Phase 5** – Admin Dashboard
- [ ] **Phase 6** – Staff Dashboard
- [ ] **Phase 7** – User Dashboard & Book Discovery
- [ ] **Phase 8** – Library Transactions (Issue, Return, Renew, Fines)
- [x] **Phase 9** – Advanced Features (Notifications, Analytics, Barcode, Recommendations)
- [x] **Phase 10** – Security Audit & Multi-User Testing
- [x] **Phase 11** – GitHub Preparation
- [ ] **Phase 12** – Public HTTPS Cloud Deployment
