"""Phase 2 tests: MySQL connection, schema tables, constraints, and seeding."""

import os
import pytest
from database.connection import get_db_connection
from database.init_db import apply_schema, seed_initial_data


EXPECTED_TABLES = {
    "users",
    "staff",
    "categories",
    "books",
    "borrow_records",
    "return_records",
    "reservations",
    "fines",
    "notifications",
    "wishlist",
    "activity_logs",
    "library_settings",
    "announcements",
    "password_reset_tokens",
}


def _mysql_available() -> bool:
    try:
        conn = get_db_connection(include_db=False)
        conn.close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _mysql_available(), reason="MySQL credentials not configured in .env")
def test_schema_tables_and_seed_data():
    test_db = os.environ.get("TEST_DB_NAME", "libraspace_test_db")
    apply_schema(test_db)
    seed_initial_data(test_db)

    conn = get_db_connection(db_name=test_db)
    try:
        with conn.cursor() as cursor:
            cursor.execute("SHOW TABLES")
            tables = {list(row.values())[0] for row in cursor.fetchall()}
            assert EXPECTED_TABLES.issubset(tables)

            cursor.execute("SELECT COUNT(*) AS cnt FROM categories")
            assert cursor.fetchone()["cnt"] >= 6

            cursor.execute("SELECT COUNT(*) AS cnt FROM books")
            assert cursor.fetchone()["cnt"] >= 10

            cursor.execute("SELECT role, COUNT(*) AS cnt FROM users GROUP BY role")
            roles = {row["role"]: row["cnt"] for row in cursor.fetchall()}
            assert roles.get("ADMIN", 0) >= 1
            assert roles.get("STAFF", 0) >= 1
            assert roles.get("USER", 0) >= 2
    finally:
        conn.close()
