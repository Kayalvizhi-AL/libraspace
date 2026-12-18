"""Phase 7 & 8 tests: User dashboard, borrow/renew/reserve, wishlist, privacy isolation, and concurrency."""

from concurrent.futures import ThreadPoolExecutor
import uuid
import pytest
from app_factory import create_app
from database import execute_query, query_one
from database.init_db import apply_schema, seed_initial_data
from services.library_service import issue_book_transaction


@pytest.fixture(scope="module")
def user_app():
    apply_schema("libraspace_test_db")
    seed_initial_data("libraspace_test_db")
    return create_app("testing")


def _login(client, identifier, password):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=False,
    )


def test_user_dashboard_borrow_renew_wishlist_and_privacy_isolation(user_app):
    client_a = user_app.test_client()
    _login(client_a, "kayalvizhi@libraspace.local", "User@12345")

    for path in ["/user/dashboard", "/user/my-books", "/user/reservations", "/user/wishlist", "/user/notifications", "/user/profile"]:
        assert client_a.get(path).status_code == 200

    with user_app.app_context():
        cat = query_one("SELECT id FROM categories LIMIT 1")
        book_id = execute_query(
            """
            INSERT INTO books (title, author, isbn, category_id, total_quantity, available_quantity, is_active)
            VALUES (%s, %s, %s, %s, 2, 2, TRUE)
            """,
            ("Concurrent Systems", "Andrew Tanenbaum", f"978{uuid.uuid4().hex[:10]}", cat["id"]),
        )

    # Toggle wishlist on & off
    w1 = client_a.post(f"/user/wishlist/toggle/{book_id}", follow_redirects=True)
    assert w1.status_code == 200
    assert "Concurrent Systems" in client_a.get("/user/wishlist").get_data(as_text=True)

    # Borrow the book
    br = client_a.post(f"/user/borrow/{book_id}", follow_redirects=True)
    assert br.status_code == 200
    with user_app.app_context():
        user_a = query_one("SELECT id FROM users WHERE email = 'kayalvizhi@libraspace.local'")
        borrow_row = query_one(
            "SELECT id, renewal_count FROM borrow_records WHERE user_id = %s AND book_id = %s AND status = 'BORROWED'",
            (user_a["id"], book_id),
        )
    assert borrow_row is not None
    assert borrow_row["renewal_count"] == 0

    # Renew by owner succeeds
    rn = client_a.post(f"/user/renew/{borrow_row['id']}", follow_redirects=True)
    assert rn.status_code == 200
    with user_app.app_context():
        updated = query_one("SELECT renewal_count FROM borrow_records WHERE id = %s", (borrow_row["id"],))
    assert updated["renewal_count"] == 1

    # Another user (Keerthana) must NOT be able to renew User A's borrow record
    client_b = user_app.test_client()
    _login(client_b, "keerthana@libraspace.local", "User@12345")
    client_b.post(f"/user/renew/{borrow_row['id']}", follow_redirects=True)
    with user_app.app_context():
        still_one = query_one("SELECT renewal_count FROM borrow_records WHERE id = %s", (borrow_row["id"],))
    assert still_one["renewal_count"] == 1


def test_concurrent_borrow_prevents_double_issuing_last_copy(user_app):
    with user_app.app_context():
        cat = query_one("SELECT id FROM categories LIMIT 1")
        last_copy_book_id = execute_query(
            """
            INSERT INTO books (title, author, isbn, category_id, total_quantity, available_quantity, is_active)
            VALUES (%s, %s, %s, %s, 1, 1, TRUE)
            """,
            ("Single Copy Book", "Race Guard", f"978{uuid.uuid4().hex[:10]}", cat["id"]),
        )
        u1 = query_one("SELECT id FROM users WHERE email = 'kayalvizhi@libraspace.local'")["id"]
        u2 = query_one("SELECT id FROM users WHERE email = 'keerthana@libraspace.local'")["id"]

    def attempt(uid):
        with user_app.app_context():
            return issue_book_transaction(user_id=uid, book_id=last_copy_book_id, actor_id=uid, actor_role="USER")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, [u1, u2]))

    successes = [r for r in results if r[0] is True]
    failures = [r for r in results if r[0] is False]
    assert len(successes) == 1
    assert len(failures) == 1

    with user_app.app_context():
        final_avail = query_one("SELECT available_quantity FROM books WHERE id = %s", (last_copy_book_id,))["available_quantity"]
    assert final_avail == 0
