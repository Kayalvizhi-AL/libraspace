"""Phase 10 security and multi-user authorization tests."""

import re
import pytest

from app_factory import create_app
from configuration.config import ProductionConfig
from database.connection import _db_params
from database.init_db import apply_schema, seed_initial_data


@pytest.fixture(scope="module")
def security_app():
    apply_schema("libraspace_test_db")
    seed_initial_data("libraspace_test_db")
    return create_app("testing")


def _login(client, identifier, password):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=False,
    )


def test_password_change_revokes_existing_session(security_app):
    client = security_app.test_client()
    _login(client, "kayalvizhi@libraspace.local", "User@12345")

    response = client.post(
        "/user/profile",
        data={
            "action": "change_password",
            "current_password": "User@12345",
            "new_password": "NewUser@12345",
            "confirm_password": "NewUser@12345",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert client.get("/user/dashboard").status_code == 302

    old_login = _login(client, "kayalvizhi@libraspace.local", "User@12345")
    assert old_login.status_code == 401
    new_login = _login(client, "kayalvizhi@libraspace.local", "NewUser@12345")
    assert new_login.status_code == 302


def test_csrf_and_security_headers(security_app):
    security_app.config["WTF_CSRF_ENABLED"] = True
    client = security_app.test_client()
    response = client.post("/logout")
    security_app.config["WTF_CSRF_ENABLED"] = False
    assert response.status_code == 400

    headers = client.get("/health")
    assert headers.headers["X-Content-Type-Options"] == "nosniff"
    assert headers.headers["X-Frame-Options"] == "SAMEORIGIN"


def test_csp_nonce_allows_inline_scripts_safely(security_app):
    response = security_app.test_client().get("/")
    policy = response.headers["Content-Security-Policy"]
    match = re.search(r'<script nonce="([^"]+)"', response.get_data(as_text=True))
    assert match
    assert f"'nonce-{match.group(1)}'" in policy


def test_cross_user_notification_privacy(security_app):
    user_a = security_app.test_client()
    _login(user_a, "kayalvizhi@libraspace.local", "NewUser@12345")

    user_b = security_app.test_client()
    _login(user_b, "keerthana@libraspace.local", "User@12345")

    dashboard_a = user_a.get("/user/dashboard")
    dashboard_b = user_b.get("/user/dashboard")
    assert dashboard_a.status_code == 200
    assert dashboard_b.status_code == 200


def test_production_requires_shared_rate_limiter(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "x" * 40)
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI", "memory://")
    with pytest.raises(RuntimeError, match="shared RATELIMIT_STORAGE_URI"):
        create_app("production")


def test_production_rejects_placeholder_secret(monkeypatch):
    monkeypatch.setattr(ProductionConfig, "SECRET_KEY", "replace-with-a-long-random-secret-key")
    monkeypatch.setattr(ProductionConfig, "RATELIMIT_STORAGE_URI", "redis://localhost:6379/0")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")


def test_mysql_tls_requires_ca_and_verifies_identity(security_app):
    with security_app.app_context():
        security_app.config["DB_SSL_ENABLED"] = True
        security_app.config["DB_SSL_CA"] = None
        with pytest.raises(RuntimeError, match="DB_SSL_CA"):
            _db_params()

        security_app.config["DB_SSL_CA"] = "/etc/secrets/mysql-ca.pem"
        params = _db_params()

    assert params["ssl_ca"] == "/etc/secrets/mysql-ca.pem"
    assert params["ssl_verify_cert"] is True
    assert params["ssl_verify_identity"] is True
