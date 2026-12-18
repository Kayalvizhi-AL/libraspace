"""MySQL connection helpers and ACID transaction management for LibraSpace."""

from contextlib import contextmanager
from typing import Any
import pymysql
from pymysql.cursors import DictCursor
from flask import current_app, has_app_context

from configuration import get_config


def _db_params(db_name: str | None = None, include_db: bool = True) -> dict[str, Any]:
    """Build PyMySQL connection parameters from active Flask config or env config."""
    if has_app_context():
        cfg = current_app.config
        host = cfg["DB_HOST"]
        port = int(cfg["DB_PORT"])
        user = cfg["DB_USER"]
        password = cfg["DB_PASSWORD"]
        database = db_name or cfg["DB_NAME"]
        charset = cfg.get("DB_CHARSET", "utf8mb4")
        ssl_enabled = cfg.get("DB_SSL_ENABLED", False)
        ssl_ca = cfg.get("DB_SSL_CA")
    else:
        cfg_cls = get_config()
        host = cfg_cls.DB_HOST
        port = int(cfg_cls.DB_PORT)
        user = cfg_cls.DB_USER
        password = cfg_cls.DB_PASSWORD
        database = db_name or cfg_cls.DB_NAME
        charset = cfg_cls.DB_CHARSET
        ssl_enabled = cfg_cls.DB_SSL_ENABLED
        ssl_ca = cfg_cls.DB_SSL_CA

    params: dict[str, Any] = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "charset": charset,
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }
    if ssl_enabled:
        if not ssl_ca:
            raise RuntimeError("DB_SSL_CA must point to a trusted CA certificate when DB_SSL_ENABLED is true.")
        params.update(
            ssl_ca=ssl_ca,
            ssl_verify_cert=True,
            ssl_verify_identity=True,
        )
    if include_db and database:
        params["database"] = database
    return params


def get_db_connection(db_name: str | None = None, include_db: bool = True) -> pymysql.connections.Connection:
    """Open a new MySQL connection using configured settings."""
    return pymysql.connect(**_db_params(db_name=db_name, include_db=include_db))


@contextmanager
def db_transaction(db_name: str | None = None):
    """Context manager providing an atomic MySQL transaction with DictCursor.

    Automatically commits on success and rolls back on any exception.
    """
    conn = get_db_connection(db_name=db_name)
    try:
        with conn.cursor() as cursor:
            yield conn, cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query_one(sql: str, params: tuple | list | dict | None = None) -> dict[str, Any] | None:
    """Execute a parameterized SELECT query and return a single row or None."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            return cursor.fetchone()
    finally:
        conn.close()


def query_all(sql: str, params: tuple | list | dict | None = None) -> list[dict[str, Any]]:
    """Execute a parameterized SELECT query and return all matching rows."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, params or ())
            return list(cursor.fetchall())
    finally:
        conn.close()


def execute_query(sql: str, params: tuple | list | dict | None = None) -> int:
    """Execute a parameterized INSERT/UPDATE/DELETE and return lastrowid or rowcount."""
    with db_transaction() as (_conn, cursor):
        cursor.execute(sql, params or ())
        return cursor.lastrowid or cursor.rowcount


def test_connection() -> tuple[bool, str]:
    """Verify MySQL connectivity and return (ok, message)."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT VERSION() AS version, DATABASE() AS db_name")
                row = cursor.fetchone()
                return True, f"Connected to MySQL {row['version']} (database: {row['db_name']})"
        finally:
            conn.close()
    except Exception as exc:
        return False, str(exc)
