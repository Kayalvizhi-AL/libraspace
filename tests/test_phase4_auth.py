"""Phase 4 tests: Registration, Login, Logout, Password Reset, and RBAC guards."""

import re
import uuid
import pytest
from app_factory import create_app
from database.connection import execute_query
from database.init_db import apply_schema, seed_initial_data


@pytest.fixture(scope="module")
def test_app():
    apply_schema("libraspace_test_db")
    seed_initial_data("libraspace_test_db")
    app = create_app("testing")
    return app


def test_user_registration_and_privilege_escalation_blocked(test_app):
    client = test_app.test_client()
    unique_email = f"member_{uuid.uuid4().hex[:8]}@example.com"

    # Attempt registration even with an injected role='ADMIN' form parameter
    res = client.post(
        "/register",
        data={
            "full_name": "Test Student",
            "email": unique_email,
            "phone": "+91 9876501234",
            "password": "Password123",
            "confirm_password": "Password123",
            "role": "ADMIN",
        },
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert "/login" in res.headers["Location"]

    # Duplicate email must fail
    dup = client.post(
        "/register",
        data={
            "full_name": "Duplicate Student",
            "email": unique_email,
            "phone": "+91 9876501234",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert dup.status_code == 400

    # Login with newly registered account -> must go to /user/dashboard (NOT admin)
    login_res = client.post(
        "/login",
        data={"identifier": unique_email, "password": "Password123"},
        follow_redirects=False,
    )
    assert login_res.status_code == 302
    assert "/user/dashboard" in login_res.headers["Location"]

    # Trying to access /admin/dashboard or /staff/dashboard must return 403
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/staff/dashboard").status_code == 403
    assert client.get("/user/dashboard").status_code == 200


def test_rbac_for_admin_staff_and_unauthenticated_users(test_app):
    anon = test_app.test_client()
    assert anon.get("/admin/dashboard").status_code == 302
    assert anon.get("/staff/dashboard").status_code == 302
    assert anon.get("/user/dashboard").status_code == 302

    # Staff login (using username 'staff')
    staff_client = test_app.test_client()
    res = staff_client.post(
        "/login",
        data={"identifier": "staff", "password": "Staff@12345"},
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert "/staff/dashboard" in res.headers["Location"]
    assert staff_client.get("/staff/dashboard").status_code == 200
    assert staff_client.get("/admin/dashboard").status_code == 403

    # Admin login (using email)
    admin_client = test_app.test_client()
    res_adm = admin_client.post(
        "/login",
        data={"identifier": "admin@libraspace.local", "password": "Admin@12345"},
        follow_redirects=False,
    )
    assert res_adm.status_code == 302
    assert "/admin/dashboard" in res_adm.headers["Location"]
    assert admin_client.get("/admin/dashboard").status_code == 200

    # Logout clears session
    logout_res = admin_client.post("/logout", follow_redirects=False)
    assert logout_res.status_code == 302
    assert admin_client.get("/admin/dashboard").status_code == 302


def test_password_reset_flow_and_token_single_use(test_app):
    client = test_app.test_client()
    email = f"reset_{uuid.uuid4().hex[:8]}@example.com"

    client.post(
        "/register",
        data={
            "full_name": "Reset Tester",
            "email": email,
            "phone": "+91 9876509999",
            "password": "OldPassword1",
            "confirm_password": "OldPassword1",
        },
    )

    fp_res = client.post("/forgot-password", data={"email": email})
    assert fp_res.status_code == 200
    match = re.search(r"/reset-password/([A-Za-z0-9_\-]+)", fp_res.get_data(as_text=True))
    assert match is not None
    token = match.group(1)

    # Complete reset
    reset_res = client.post(
        f"/reset-password/{token}",
        data={"password": "NewPassword9", "confirm_password": "NewPassword9"},
        follow_redirects=False,
    )
    assert reset_res.status_code == 302
    assert "/login" in reset_res.headers["Location"]

    # Old password fails, new password succeeds
    assert client.post("/login", data={"identifier": email, "password": "OldPassword1"}).status_code == 401
    ok_login = client.post(
        "/login",
        data={"identifier": email, "password": "NewPassword9"},
        follow_redirects=False,
    )
    assert ok_login.status_code == 302
    assert "/user/dashboard" in ok_login.headers["Location"]

    # Token cannot be reused
    reuse = client.get(f"/reset-password/{token}", follow_redirects=False)
    assert reuse.status_code == 302
    assert "/forgot-password" in reuse.headers["Location"]
