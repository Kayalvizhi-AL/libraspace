"""Authentication, input validation, password reset, and RBAC guards."""

import hashlib
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps
from typing import Any
from urllib.parse import urlparse

from flask import abort, flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from models.user_model import (
    consume_reset_token,
    create_password_reset_token,
    create_regular_user,
    get_user_by_email,
    get_user_by_id,
    get_user_by_identifier,
    get_valid_reset_token,
    log_activity,
    update_last_login,
)

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^[0-9+\-\s()]{7,25}$")


def get_dashboard_endpoint(role: str) -> str:
    """Map an authenticated role to its dashboard endpoint."""
    mapping = {
        "ADMIN": "admin.dashboard",
        "STAFF": "staff.dashboard",
        "USER": "user.dashboard",
    }
    return mapping.get(role, "public.landing")


def is_safe_redirect_url(target: str | None) -> bool:
    """Allow only local relative URLs to prevent open redirects."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


def load_current_user() -> dict[str, Any] | None:
    """Synchronize g.current_user from the active session and database."""
    user_id = session.get("user_id")
    if not user_id:
        g.current_user = None
        return None

    user = get_user_by_id(int(user_id))
    if not user or not user["is_active"]:
        session.clear()
        g.current_user = None
        return None
    if session.get("password_revision") != int(user["password_revision"]):
        session.clear()
        g.current_user = None
        return None

    g.current_user = user
    return user


def login_required(view_func):
    """Ensure the visitor is authenticated with an active account."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = getattr(g, "current_user", None) or load_current_user()
        if not user:
            flash("Please log in to access that page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles: str):
    """Enforce backend role authorization; returns HTTP 403 on unauthorized roles."""
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            user = g.current_user
            if user["role"] not in allowed_roles:
                log_activity(
                    action="UNAUTHORIZED_ACCESS_ATTEMPT",
                    description=f"User {user['email']} ({user['role']}) attempted to access {request.path}",
                    actor_id=user["id"],
                    actor_role=user["role"],
                    ip_address=request.remote_addr,
                )
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def validate_password_strength(password: str) -> str | None:
    """Validate password strength rules and return an error message or None."""
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return "Password must include at least one letter and one number."
    return None


def register_member(
    full_name: str,
    email: str,
    phone: str,
    password: str,
    confirm_password: str,
    ip_address: str | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Validate inputs and register a new regular USER account."""
    clean_name = full_name.strip()
    clean_email = email.strip().lower()
    clean_phone = phone.strip()

    if len(clean_name) < 2 or len(clean_name) > 120:
        return False, "Full name must be between 2 and 120 characters.", None
    if not EMAIL_REGEX.match(clean_email):
        return False, "Please enter a valid email address.", None
    if not PHONE_REGEX.match(clean_phone):
        return False, "Please enter a valid phone number (7–25 digits).", None

    pwd_error = validate_password_strength(password)
    if pwd_error:
        return False, pwd_error, None
    if password != confirm_password:
        return False, "Password and confirm password do not match.", None

    if get_user_by_email(clean_email):
        return False, "An account with this email address already exists.", None

    pwd_hash = generate_password_hash(password)
    user = create_regular_user(
        full_name=clean_name,
        email=clean_email,
        phone=clean_phone,
        password_hash=pwd_hash,
    )

    log_activity(
        action="USER_REGISTERED",
        description=f"New member registered: {user['email']} ({user['member_code']})",
        actor_id=user["id"],
        actor_role="USER",
        entity_type="user",
        entity_id=user["id"],
        ip_address=ip_address,
    )
    return True, "Account created successfully! Please log in with your credentials.", user


def authenticate_user(
    identifier: str,
    password: str,
    ip_address: str | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Authenticate an email/username + password pair and enforce account active status."""
    if not identifier.strip() or not password:
        return False, "Email/username and password are required.", None

    user = get_user_by_identifier(identifier)
    if not user or not check_password_hash(user["password_hash"], password):
        log_activity(
            action="LOGIN_FAILED",
            description=f"Failed login attempt for '{identifier.strip()[:80]}'",
            ip_address=ip_address,
        )
        return False, "Invalid email/username or password.", None

    if not user["is_active"]:
        return False, "Your account is currently deactivated. Please contact library administration.", None

    update_last_login(user["id"])
    log_activity(
        action="USER_LOGIN",
        description=f"{user['role']} logged in: {user['email']}",
        actor_id=user["id"],
        actor_role=user["role"],
        entity_type="user",
        entity_id=user["id"],
        ip_address=ip_address,
    )
    return True, f"Welcome back, {user['full_name']}!", user


def request_password_reset(email: str, ip_address: str | None = None) -> str | None:
    """Create a 30-minute password reset token if email belongs to an active user."""
    clean_email = email.strip().lower()
    if not EMAIL_REGEX.match(clean_email):
        return None

    user = get_user_by_email(clean_email)
    if not user or not user["is_active"]:
        return None

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = datetime.now() + timedelta(minutes=30)

    create_password_reset_token(user["id"], token_hash, expires_at)
    log_activity(
        action="PASSWORD_RESET_REQUESTED",
        description=f"Password reset token issued for {user['email']}",
        actor_id=user["id"],
        actor_role=user["role"],
        entity_type="user",
        entity_id=user["id"],
        ip_address=ip_address,
    )
    return raw_token


def verify_reset_token(raw_token: str) -> dict[str, Any] | None:
    """Validate raw reset token against hashed DB tokens."""
    if not raw_token:
        return None
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    record = get_valid_reset_token(token_hash)
    if not record or not record["is_active"]:
        return None
    return record


def complete_password_reset(
    raw_token: str,
    new_password: str,
    confirm_password: str,
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Verify token and update password atomically."""
    record = verify_reset_token(raw_token)
    if not record:
        return False, "This password reset link is invalid or has expired."

    pwd_error = validate_password_strength(new_password)
    if pwd_error:
        return False, pwd_error
    if new_password != confirm_password:
        return False, "New password and confirm password do not match."

    consume_reset_token(record["id"], record["user_id"], generate_password_hash(new_password))
    log_activity(
        action="PASSWORD_RESET_COMPLETED",
        description=f"Password updated via reset token for {record['email']}",
        actor_id=record["user_id"],
        entity_type="user",
        entity_id=record["user_id"],
        ip_address=ip_address,
    )
    return True, "Your password has been reset. You can now log in."
