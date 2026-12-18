"""Initialize LibraSpace MySQL database schema and seed starter data."""

import os
from datetime import date
from werkzeug.security import generate_password_hash

from configuration import get_config
from database.connection import get_db_connection


SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def apply_schema(db_name: str | None = None) -> str:
    """Create the MySQL database (if missing) and execute all DDL statements."""
    cfg = get_config()
    target_db = db_name or cfg.DB_NAME

    # Test databases must start from a clean state for deterministic fixtures.
    # Production and development databases are never dropped.
    if target_db.startswith("libraspace_test"):
        reset_conn = get_db_connection(db_name=None, include_db=False)
        try:
            with reset_conn.cursor() as cursor:
                cursor.execute(f"DROP DATABASE IF EXISTS `{target_db}`")
        finally:
            reset_conn.commit()
            reset_conn.close()

    with open(SCHEMA_PATH, "r", encoding="utf-8") as fh:
        raw_sql = fh.read()

    # Replace default schema database name when initializing a custom/test DB
    if target_db != "libraspace_db":
        raw_sql = raw_sql.replace("libraspace_db", target_db)

    statements = []
    current_stmt = []
    for line in raw_sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        current_stmt.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(current_stmt))
            current_stmt = []

    conn = get_db_connection(db_name=None, include_db=False)
    try:
        with conn.cursor() as cursor:
            for stmt in statements:
                cursor.execute(stmt)
            cursor.execute(
                """
                SELECT COUNT(*) AS column_count
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = %s
                  AND TABLE_NAME = 'users'
                  AND COLUMN_NAME = 'password_revision'
                """,
                (target_db,),
            )
            if cursor.fetchone()["column_count"] == 0:
                cursor.execute(
                    f"ALTER TABLE `{target_db}`.`users` "
                    "ADD COLUMN password_revision INT UNSIGNED NOT NULL DEFAULT 0 AFTER password_hash"
                )
        conn.commit()
    finally:
        conn.close()

    return target_db


def seed_initial_data(db_name: str | None = None) -> dict[str, int]:
    """Insert starter categories, books, settings, and demo accounts idempotently."""
    cfg = get_config()
    target_db = db_name or cfg.DB_NAME

    admin_pwd = os.environ.get("SEED_ADMIN_PASSWORD", "Admin@12345")
    staff_pwd = os.environ.get("SEED_STAFF_PASSWORD", "Staff@12345")
    user_pwd = os.environ.get("SEED_USER_PASSWORD", "User@12345")

    categories = [
        ("Computer Science", "computer-science", "Programming, software engineering, algorithms, and AI.", "fa-laptop-code"),
        ("Science & Tech", "science-tech", "Physics, mathematics, engineering, and emerging technology.", "fa-atom"),
        ("Fiction", "fiction", "Literary fiction, classics, and contemporary novels.", "fa-feather-pointed"),
        ("History", "history", "World history, civilizations, and historical biographies.", "fa-landmark"),
        ("Self-Help & Business", "self-help-business", "Productivity, habits, leadership, and personal growth.", "fa-lightbulb"),
        ("Others", "others", "General knowledge, arts, philosophy, and reference works.", "fa-book-open"),
    ]

    books = [
        {
            "title": "Clean Code",
            "author": "Robert C. Martin",
            "isbn": "9780132350884",
            "barcode": "LS-BK-1001",
            "publisher": "Prentice Hall",
            "publication_year": 2008,
            "category_slug": "computer-science",
            "description": "A handbook of agile software craftsmanship, essential for every developer.",
            "cover_image": "/static/images/covers/clean-code.svg",
            "shelf_location": "CS-A1",
            "total_quantity": 10,
            "available_quantity": 10,
            "is_featured": True,
        },
        {
            "title": "Python Programming",
            "author": "Guido van Rossum & Contributors",
            "isbn": "9781491957660",
            "barcode": "LS-BK-1002",
            "publisher": "O'Reilly Media",
            "publication_year": 2022,
            "category_slug": "computer-science",
            "description": "Comprehensive introduction to modern Python syntax, data structures, and web tooling.",
            "cover_image": "/static/images/covers/python-programming.svg",
            "shelf_location": "CS-A2",
            "total_quantity": 8,
            "available_quantity": 8,
            "is_featured": True,
        },
        {
            "title": "The Alchemist",
            "author": "Paulo Coelho",
            "isbn": "9780062315007",
            "barcode": "LS-BK-1003",
            "publisher": "HarperOne",
            "publication_year": 1993,
            "category_slug": "fiction",
            "description": "An inspiring story about following your dreams and listening to your heart.",
            "cover_image": "/static/images/covers/the-alchemist.svg",
            "shelf_location": "FIC-B1",
            "total_quantity": 7,
            "available_quantity": 7,
            "is_featured": True,
        },
        {
            "title": "Atomic Habits",
            "author": "James Clear",
            "isbn": "9780735211292",
            "barcode": "LS-BK-1004",
            "publisher": "Avery",
            "publication_year": 2018,
            "category_slug": "self-help-business",
            "description": "An easy and proven way to build good habits and break bad ones through tiny changes.",
            "cover_image": "/static/images/covers/atomic-habits.svg",
            "shelf_location": "SH-C1",
            "total_quantity": 9,
            "available_quantity": 9,
            "is_featured": True,
        },
        {
            "title": "Introduction to Algorithms",
            "author": "Thomas H. Cormen",
            "isbn": "9780262046305",
            "barcode": "LS-BK-1005",
            "publisher": "MIT Press",
            "publication_year": 2022,
            "category_slug": "computer-science",
            "description": "The authoritative guide to algorithms, complexity analysis, graphs, and dynamic programming.",
            "cover_image": "/static/images/covers/intro-algorithms.svg",
            "shelf_location": "CS-A4",
            "total_quantity": 5,
            "available_quantity": 5,
            "is_featured": False,
        },
        {
            "title": "Sapiens: A Brief History of Humankind",
            "author": "Yuval Noah Harari",
            "isbn": "9780062316097",
            "barcode": "LS-BK-1006",
            "publisher": "Harper",
            "publication_year": 2015,
            "category_slug": "history",
            "description": "A sweeping narrative exploring how Homo sapiens shaped civilizations, culture, and science.",
            "cover_image": "/static/images/covers/sapiens.svg",
            "shelf_location": "HIS-D1",
            "total_quantity": 6,
            "available_quantity": 6,
            "is_featured": True,
        },
        {
            "title": "A Brief History of Time",
            "author": "Stephen Hawking",
            "isbn": "9780553380163",
            "barcode": "LS-BK-1007",
            "publisher": "Bantam",
            "publication_year": 1998,
            "category_slug": "science-tech",
            "description": "A landmark exploration of black holes, relativity, and the origin of the universe.",
            "cover_image": "/static/images/covers/brief-history-time.svg",
            "shelf_location": "SCI-E1",
            "total_quantity": 5,
            "available_quantity": 5,
            "is_featured": True,
        },
        {
            "title": "The Pragmatic Programmer",
            "author": "David Thomas & Andrew Hunt",
            "isbn": "9780135957059",
            "barcode": "LS-BK-1008",
            "publisher": "Addison-Wesley",
            "publication_year": 2019,
            "category_slug": "computer-science",
            "description": "Timeless lessons from journey to mastery for modern software engineers.",
            "cover_image": "/static/images/covers/pragmatic-programmer.svg",
            "shelf_location": "CS-A3",
            "total_quantity": 6,
            "available_quantity": 6,
            "is_featured": False,
        },
        {
            "title": "Deep Work",
            "author": "Cal Newport",
            "isbn": "9781455586691",
            "barcode": "LS-BK-1009",
            "publisher": "Grand Central Publishing",
            "publication_year": 2016,
            "category_slug": "self-help-business",
            "description": "Rules for focused success in a distracted world.",
            "cover_image": "/static/images/covers/deep-work.svg",
            "shelf_location": "SH-C2",
            "total_quantity": 4,
            "available_quantity": 4,
            "is_featured": False,
        },
        {
            "title": "1984",
            "author": "George Orwell",
            "isbn": "9780451524935",
            "barcode": "LS-BK-1010",
            "publisher": "Signet Classics",
            "publication_year": 1950,
            "category_slug": "fiction",
            "description": "A gripping dystopian classic about truth, surveillance, and individual freedom.",
            "cover_image": "/static/images/covers/1984.svg",
            "shelf_location": "FIC-B3",
            "total_quantity": 6,
            "available_quantity": 6,
            "is_featured": False,
        },
    ]

    settings = [
        ("library_name", "LibraSpace", "Public library display name"),
        ("library_tagline", "Every Book Opens a New World. Find Yours Here.", "Brand tagline"),
        ("max_borrow_limit", str(cfg.DEFAULT_MAX_BORROW_LIMIT), "Maximum active books per member"),
        ("loan_days", str(cfg.DEFAULT_LOAN_DAYS), "Standard borrowing duration in days"),
        ("max_renewals", str(cfg.DEFAULT_MAX_RENEWALS), "Maximum renewals allowed per borrow"),
        ("fine_per_day", f"{cfg.DEFAULT_FINE_PER_DAY:.2f}", "Daily overdue fine amount"),
        ("currency_symbol", cfg.DEFAULT_CURRENCY_SYMBOL, "Display currency symbol"),
        ("contact_email", "support@libraspace.local", "Public contact email"),
        ("contact_phone", "+91 98765 43210", "Public contact phone"),
        ("library_address", "Knowledge Avenue, Central Campus, Block B", "Library physical address"),
    ]

    conn = get_db_connection(db_name=target_db)
    counts = {"categories": 0, "books": 0, "users": 0, "settings": 0}
    try:
        with conn.cursor() as cursor:
            for name, slug, desc, icon in categories:
                cursor.execute(
                    """
                    INSERT INTO categories (name, slug, description, icon)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE description = VALUES(description), icon = VALUES(icon)
                    """,
                    (name, slug, desc, icon),
                )
                counts["categories"] += 1

            cursor.execute("SELECT id, slug FROM categories")
            cat_map = {row["slug"]: row["id"] for row in cursor.fetchall()}

            for book in books:
                cursor.execute(
                    """
                    INSERT IGNORE INTO books (
                        title, author, isbn, barcode, publisher, publication_year,
                        category_id, description, cover_image, shelf_location,
                        total_quantity, available_quantity, is_featured
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        book["title"],
                        book["author"],
                        book["isbn"],
                        book["barcode"],
                        book["publisher"],
                        book["publication_year"],
                        cat_map[book["category_slug"]],
                        book["description"],
                        book["cover_image"],
                        book["shelf_location"],
                        book["total_quantity"],
                        book["available_quantity"],
                        book["is_featured"],
                    ),
                )
                counts["books"] += cursor.rowcount

            demo_users = [
                ("LIB-ADM-0001", "LibraSpace Admin", "admin@libraspace.local", "admin", "+91 90000 00001", admin_pwd, "ADMIN"),
                ("LIB-STF-0001", "Arjun Staff", "staff@libraspace.local", "staff", "+91 90000 00002", staff_pwd, "STAFF"),
                ("LIB-USR-0001", "Kayalvizhi", "kayalvizhi@libraspace.local", "kayalvizhi", "+91 90000 00003", user_pwd, "USER"),
                ("LIB-USR-0002", "Keerthana", "keerthana@libraspace.local", "keerthana", "+91 90000 00004", user_pwd, "USER"),
            ]

            for m_code, full_name, email, username, phone, raw_pwd, role in demo_users:
                cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
                existing = cursor.fetchone()
                if not existing:
                    cursor.execute(
                        """
                        INSERT INTO users (member_code, full_name, email, username, phone, password_hash, role)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (m_code, full_name, email, username, phone, generate_password_hash(raw_pwd), role),
                    )
                    user_id = cursor.lastrowid
                    counts["users"] += 1
                    if role in ("ADMIN", "STAFF"):
                        emp_code = "EMP-ADM-01" if role == "ADMIN" else "EMP-STF-01"
                        designation = "Chief Administrator" if role == "ADMIN" else "Circulation Librarian"
                        cursor.execute(
                            """
                            INSERT IGNORE INTO staff (user_id, employee_code, department, designation, joined_date)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (user_id, emp_code, "Library Operations", designation, date.today()),
                        )

            for key, val, desc in settings:
                cursor.execute(
                    """
                    INSERT IGNORE INTO library_settings (setting_key, setting_value, description)
                    VALUES (%s, %s, %s)
                    """,
                    (key, val, desc),
                )
                counts["settings"] += cursor.rowcount

            cursor.execute("SELECT COUNT(*) AS cnt FROM announcements")
            if cursor.fetchone()["cnt"] == 0:
                cursor.execute("SELECT id FROM users WHERE role = 'ADMIN' LIMIT 1")
                adm = cursor.fetchone()
                cursor.execute(
                    """
                    INSERT INTO announcements (title, content, audience, created_by)
                    VALUES (%s, %s, 'ALL', %s)
                    """,
                    (
                        "Welcome to LibraSpace!",
                        "Browse our updated digital catalog, borrow up to 5 books for 14 days, and reserve unavailable titles anytime.",
                        adm["id"] if adm else None,
                    ),
                )

        conn.commit()
    finally:
        conn.close()

    return counts


if __name__ == "__main__":
    db = apply_schema()
    result = seed_initial_data(db)
    print(f"Schema applied to database '{db}'. Seeded -> {result}")
