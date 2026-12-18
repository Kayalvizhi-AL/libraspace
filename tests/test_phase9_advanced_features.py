"""Phase 9 tests: advanced search, notifications, recommendations, and analytics surfaces."""

import pytest

from app_factory import create_app
from database import execute_query, query_one
from database.init_db import apply_schema, seed_initial_data
from models.user_dashboard_model import get_recommended_books_for_user


@pytest.fixture(scope="module")
def phase9_app():
    apply_schema("libraspace_test_db")
    seed_initial_data("libraspace_test_db")
    return create_app("testing")


def _login(client, identifier, password):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=False,
    )


def test_phase9_live_search_notifications_and_recommendations(phase9_app):
    client = phase9_app.test_client()
    _login(client, "kayalvizhi@libraspace.local", "User@12345")

    suggestions = client.get("/api/search-suggestions?q=LS-BK-1002")
    assert suggestions.status_code == 200
    payload = suggestions.get_json()["suggestions"]
    assert any(item["title"] == "Python Programming" for item in payload)

    page = client.get("/user/notifications")
    assert page.status_code == 200
    assert b"Your Alerts" in page.data
    assert b"All" in page.data

    with phase9_app.app_context():
        user = query_one("SELECT id FROM users WHERE email = 'kayalvizhi@libraspace.local'")
        borrowed = query_one(
            """
            SELECT br.book_id
            FROM borrow_records br
            WHERE br.user_id = %s
            LIMIT 1
            """,
            (user["id"],),
        )
        recommendations = get_recommended_books_for_user(user["id"], limit=4)

    if borrowed:
        assert borrowed["book_id"] not in {book["id"] for book in recommendations}


def test_phase9_notification_category_filter_and_admin_analytics(phase9_app):
    client = phase9_app.test_client()
    _login(client, "kayalvizhi@libraspace.local", "User@12345")

    unread = client.get("/user/notifications?category=SYSTEM")
    assert unread.status_code == 200
    mark_all = client.post(
        "/user/notifications",
        data={"action": "read_all", "category": "SYSTEM"},
        follow_redirects=False,
    )
    assert mark_all.status_code == 302

    admin = phase9_app.test_client()
    _login(admin, "admin@libraspace.local", "Admin@12345")
    assert admin.get("/admin/dashboard").status_code == 200
    assert admin.get("/admin/reports").status_code == 200
    assert admin.get("/admin/reports/export/excel?type=books").status_code == 200
