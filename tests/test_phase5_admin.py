"""Phase 5 tests: Admin dashboard, book/category/staff/user CRUD, transactions, and exports."""

import uuid
import pytest
from app_factory import create_app
from database import query_one
from database.init_db import apply_schema, seed_initial_data


@pytest.fixture(scope="module")
def admin_app():
    apply_schema("libraspace_test_db")
    seed_initial_data("libraspace_test_db")
    return create_app("testing")


def _login_as(client, identifier, password):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=False,
    )


def test_admin_pages_enforce_rbac_and_load(admin_app):
    user_client = admin_app.test_client()
    _login_as(user_client, "kayalvizhi@libraspace.local", "User@12345")
    for route in ["/admin/dashboard", "/admin/books", "/admin/staff", "/admin/settings", "/admin/reports"]:
        assert user_client.get(route).status_code == 403

    admin_client = admin_app.test_client()
    _login_as(admin_client, "admin@libraspace.local", "Admin@12345")
    for route in [
        "/admin/dashboard",
        "/admin/books",
        "/admin/categories",
        "/admin/staff",
        "/admin/users",
        "/admin/borrows",
        "/admin/returns",
        "/admin/fines",
        "/admin/reservations",
        "/admin/reports",
        "/admin/announcements",
        "/admin/settings",
        "/admin/logs",
    ]:
        assert admin_client.get(route).status_code == 200


def test_admin_book_staff_borrow_return_and_exports(admin_app):
    client = admin_app.test_client()
    _login_as(client, "admin@libraspace.local", "Admin@12345")

    with admin_app.app_context():
        cat = query_one("SELECT id FROM categories LIMIT 1")

    isbn = f"978{uuid.uuid4().hex[:10]}"
    add_res = client.post(
        "/admin/books",
        data={
            "action": "create",
            "title": "Design Patterns in Practice",
            "author": "Erich Gamma",
            "isbn": isbn,
            "category_id": cat["id"],
            "total_quantity": 3,
        },
        follow_redirects=True,
    )
    assert add_res.status_code == 200
    with admin_app.app_context():
        book = query_one("SELECT * FROM books WHERE isbn = %s", (isbn,))
    assert book is not None
    assert book["available_quantity"] == 3

    # Create staff account via Admin
    staff_email = f"librarian_{uuid.uuid4().hex[:6]}@libraspace.local"
    stf_res = client.post(
        "/admin/staff",
        data={
            "action": "create",
            "full_name": "Meena Librarian",
            "email": staff_email,
            "phone": "+91 9876543211",
            "password": "StaffPass123",
            "department": "Reference",
            "designation": "Assistant Librarian",
        },
        follow_redirects=True,
    )
    assert stf_res.status_code == 200
    with admin_app.app_context():
        assert query_one("SELECT role FROM users WHERE email = %s", (staff_email,))["role"] == "STAFF"

    # Issue book and then return it
    with admin_app.app_context():
        member = query_one("SELECT id FROM users WHERE email = 'kayalvizhi@libraspace.local'")
    issue_res = client.post(
        "/admin/borrows",
        data={"action": "issue", "user_id": member["id"], "book_id": book["id"], "notes": "Admin issue test"},
        follow_redirects=True,
    )
    assert issue_res.status_code == 200
    with admin_app.app_context():
        assert query_one("SELECT available_quantity FROM books WHERE id = %s", (book["id"],))["available_quantity"] == 2
        borrow_rec = query_one(
            "SELECT id FROM borrow_records WHERE book_id = %s AND user_id = %s AND status = 'BORROWED'",
            (book["id"], member["id"]),
        )
    assert borrow_rec is not None

    ret_res = client.post(
        "/admin/returns",
        data={"borrow_id": borrow_rec["id"], "book_condition": "GOOD", "remarks": "Clean return"},
        follow_redirects=True,
    )
    assert ret_res.status_code == 200
    with admin_app.app_context():
        assert query_one("SELECT available_quantity FROM books WHERE id = %s", (book["id"],))["available_quantity"] == 3

    # Export Excel & PDF
    xlsx_res = client.get("/admin/reports/export/excel?type=books")
    assert xlsx_res.status_code == 200
    assert "spreadsheetml" in xlsx_res.content_type

    pdf_res = client.get("/admin/reports/export/pdf?type=borrows")
    assert pdf_res.status_code == 200
    assert pdf_res.content_type == "application/pdf"
    assert pdf_res.data.startswith(b"%PDF")
