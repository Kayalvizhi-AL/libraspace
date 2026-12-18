"""Phase 6 tests: Staff dashboard, barcode/ISBN lookup, issue/return/damaged, member registration, and RBAC."""

import uuid
import pytest
from app_factory import create_app
from database import query_one
from database.init_db import apply_schema, seed_initial_data


@pytest.fixture(scope="module")
def staff_app():
    apply_schema("libraspace_test_db")
    seed_initial_data("libraspace_test_db")
    return create_app("testing")


def _login(client, identifier, password):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=False,
    )


def test_staff_rbac_and_all_staff_routes(staff_app):
    user_client = staff_app.test_client()
    _login(user_client, "kayalvizhi@libraspace.local", "User@12345")
    for path in ["/staff/dashboard", "/staff/issue", "/staff/return", "/staff/books", "/staff/members", "/staff/fines"]:
        assert user_client.get(path).status_code == 403

    staff_client = staff_app.test_client()
    _login(staff_client, "staff@libraspace.local", "Staff@12345")
    for path in [
        "/staff/dashboard",
        "/staff/issue",
        "/staff/return",
        "/staff/books",
        "/staff/reservations",
        "/staff/members",
        "/staff/fines",
        "/staff/history",
    ]:
        assert staff_client.get(path).status_code == 200

    # Staff still blocked from Admin settings & staff creation
    assert staff_client.get("/admin/settings").status_code == 403
    assert staff_client.get("/admin/staff").status_code == 403


def test_staff_barcode_lookup_member_registration_and_damaged_return(staff_app):
    client = staff_app.test_client()
    _login(client, "staff@libraspace.local", "Staff@12345")

    # Barcode / ISBN lookup API
    lookup = client.get("/staff/api/lookup?code=LS-BK-1002")
    assert lookup.status_code == 200
    payload = lookup.get_json()
    assert payload["found"] is True
    assert payload["title"] == "Python Programming"

    # Register a new member from Staff desk (must always become USER)
    new_email = f"desk_student_{uuid.uuid4().hex[:6]}@example.com"
    reg_res = client.post(
        "/staff/members",
        data={
            "full_name": "Desk Registered Student",
            "email": new_email,
            "phone": "+91 9876511111",
            "password": "Student123",
            "confirm_password": "Student123",
        },
        follow_redirects=True,
    )
    assert reg_res.status_code == 200

    with staff_app.app_context():
        member = query_one("SELECT id, role FROM users WHERE email = %s", (new_email,))
        book = query_one("SELECT id, available_quantity FROM books WHERE barcode = 'LS-BK-1002'")
    assert member is not None
    assert member["role"] == "USER"
    initial_avail = book["available_quantity"]

    # Issue book using barcode scan_code
    issue_res = client.post(
        "/staff/issue",
        data={"action": "issue", "user_id": member["id"], "scan_code": "LS-BK-1002", "notes": "Scanned at desk"},
        follow_redirects=True,
    )
    assert issue_res.status_code == 200

    with staff_app.app_context():
        after_issue = query_one("SELECT available_quantity FROM books WHERE id = %s", (book["id"],))["available_quantity"]
        borrow = query_one(
            "SELECT id FROM borrow_records WHERE user_id = %s AND book_id = %s AND status = 'BORROWED'",
            (member["id"], book["id"]),
        )
    assert after_issue == initial_avail - 1
    assert borrow is not None

    # Return as DAMAGED -> triggers fine record & restores copy
    ret_res = client.post(
        "/staff/return",
        data={"borrow_id": borrow["id"], "book_condition": "DAMAGED", "remarks": "Cover torn"},
        follow_redirects=True,
    )
    assert ret_res.status_code == 200

    with staff_app.app_context():
        after_ret = query_one("SELECT available_quantity FROM books WHERE id = %s", (book["id"],))["available_quantity"]
        fine = query_one("SELECT * FROM fines WHERE borrow_id = %s", (borrow["id"],))
    assert after_ret == initial_avail
    assert fine is not None
    assert fine["reason"] == "DAMAGED"
    assert fine["status"] == "UNPAID"

    # Collect fine payment at Staff desk
    pay_res = client.post("/staff/fines", data={"fine_id": fine["id"], "notes": "Paid cash"}, follow_redirects=True)
    assert pay_res.status_code == 200
    with staff_app.app_context():
        assert query_one("SELECT status FROM fines WHERE id = %s", (fine["id"],))["status"] == "PAID"
