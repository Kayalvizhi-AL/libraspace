"""User, password reset, and activity log data access queries backed by MySQL."""

from datetime import datetime
from typing import Any
from database import db_transaction, execute_query, query_one


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    """Fetch a user account by primary key."""
    return query_one(
        """
        SELECT id, member_code, full_name, email, username, phone, role,
               max_borrow_limit, is_active, password_revision, last_login_at, created_at
        FROM users
        WHERE id = %s
        """,
        (user_id,),
    )


def get_user_by_identifier(identifier: str) -> dict[str, Any] | None:
    """Fetch user (including password_hash) by email or username."""
    cleaned = identifier.strip().lower()
    return query_one(
        """
        SELECT id, member_code, full_name, email, username, phone,
               password_hash, role, max_borrow_limit, is_active, password_revision
        FROM users
        WHERE LOWER(email) = %s OR LOWER(username) = %s
        LIMIT 1
        """,
        (cleaned, cleaned),
    )


def get_user_by_email(email: str) -> dict[str, Any] | None:
    """Fetch user by normalized email address."""
    return query_one(
        """
        SELECT id, member_code, full_name, email, username, phone, role, is_active
        FROM users
        WHERE LOWER(email) = %s
        LIMIT 1
        """,
        (email.strip().lower(),),
    )


def create_regular_user(
    full_name: str,
    email: str,
    phone: str,
    password_hash: str,
) -> dict[str, Any]:
    """Create a standard USER account inside an atomic MySQL transaction.

    Role is intentionally hard-coded to 'USER' and cannot be escalated here.
    """
    normalized_email = email.strip().lower()
    base_username = normalized_email.split("@")[0][:40]

    with db_transaction() as (_conn, cursor):
        # Ensure unique username fallback derived from email prefix
        cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE username = %s", (base_username,))
        if cursor.fetchone()["cnt"] > 0:
            cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM users")
            next_num = cursor.fetchone()["next_id"]
            username = f"{base_username}_{next_num}"
        else:
            username = base_username

        cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM users")
        next_id = int(cursor.fetchone()["next_id"])
        member_code = f"LIB-USR-{next_id:04d}"

        cursor.execute(
            """
            INSERT INTO users (member_code, full_name, email, username, phone, password_hash, role, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, 'USER', TRUE)
            """,
            (member_code, full_name.strip(), normalized_email, username, phone.strip(), password_hash),
        )
        new_user_id = cursor.lastrowid

        cursor.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (%s, %s, %s, 'SYSTEM')
            """,
            (
                new_user_id,
                "Welcome to LibraSpace!",
                "Your member account is active. Start exploring our catalogue and borrow or reserve books anytime.",
            ),
        )

    return get_user_by_id(new_user_id)


def update_last_login(user_id: int) -> None:
    """Record user's latest login timestamp."""
    execute_query("UPDATE users SET last_login_at = NOW() WHERE id = %s", (user_id,))


def update_user_password(user_id: int, password_hash: str) -> None:
    """Update a password and revoke every existing session."""
    execute_query(
        "UPDATE users SET password_hash = %s, password_revision = password_revision + 1 WHERE id = %s",
        (password_hash, user_id),
    )


def create_password_reset_token(user_id: int, token_hash: str, expires_at: datetime) -> None:
    """Invalidate older reset tokens and store a new hashed token."""
    with db_transaction() as (_conn, cursor):
        cursor.execute(
            "UPDATE password_reset_tokens SET used_at = COALESCE(used_at, NOW()) WHERE user_id = %s AND used_at IS NULL",
            (user_id,),
        )
        cursor.execute(
            """
            INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
            VALUES (%s, %s, %s)
            """,
            (user_id, token_hash, expires_at),
        )


def get_valid_reset_token(token_hash: str) -> dict[str, Any] | None:
    """Fetch an unused, non-expired reset token record."""
    return query_one(
        """
        SELECT prt.id, prt.user_id, prt.expires_at, u.email, u.full_name, u.is_active
        FROM password_reset_tokens prt
        JOIN users u ON u.id = prt.user_id
        WHERE prt.token_hash = %s
          AND prt.used_at IS NULL
          AND prt.expires_at > NOW()
        LIMIT 1
        """,
        (token_hash,),
    )


def consume_reset_token(token_id: int, user_id: int, new_password_hash: str) -> None:
    """Atomically update user password and mark the reset token as used."""
    with db_transaction() as (_conn, cursor):
        cursor.execute(
            "UPDATE users SET password_hash = %s, password_revision = password_revision + 1 WHERE id = %s",
            (new_password_hash, user_id),
        )
        cursor.execute("UPDATE password_reset_tokens SET used_at = NOW() WHERE id = %s", (token_id,))
        cursor.execute(
            "UPDATE password_reset_tokens SET used_at = COALESCE(used_at, NOW()) WHERE user_id = %s AND used_at IS NULL",
            (user_id,),
        )


def log_activity(
    action: str,
    description: str,
    actor_id: int | None = None,
    actor_role: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    ip_address: str | None = None,
) -> None:
    """Write an audit trail entry to activity_logs."""
    try:
        execute_query(
            """
            INSERT INTO activity_logs (actor_id, actor_role, action, entity_type, entity_id, description, ip_address)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (actor_id, actor_role, action, entity_type, entity_id, description[:500], ip_address),
        )
    except Exception:
        # Never crash primary request solely due to auxiliary audit logging
        pass
