"""User/Member dashboard queries: personal borrows, history, wishlist, recommendations, and notifications."""

from typing import Any
from database import execute_query, query_all, query_one


def get_user_dashboard_summary(user_id: int, default_limit: int = 5) -> dict[str, Any]:
    """Return personalized KPI counts and borrowing limit info for the logged-in user."""
    row = query_one(
        """
        SELECT
            u.max_borrow_limit,
            (SELECT COUNT(*) FROM borrow_records WHERE user_id = %s AND status IN ('PENDING', 'BORROWED', 'OVERDUE')) AS active_borrows,
            (SELECT COUNT(*) FROM reservations WHERE user_id = %s AND status IN ('WAITING', 'READY')) AS active_reservations,
            (SELECT COUNT(*) FROM wishlist WHERE user_id = %s) AS wishlist_count,
            (SELECT COUNT(*) FROM notifications WHERE user_id = %s AND is_read = FALSE) AS unread_notifications,
            (SELECT COALESCE(SUM(amount - paid_amount), 0) FROM fines WHERE user_id = %s AND status IN ('UNPAID', 'PARTIAL')) AS unpaid_fines
        FROM users u
        WHERE u.id = %s
        """,
        (user_id, user_id, user_id, user_id, user_id, user_id),
    )
    if not row:
        return {}
    limit = int(row["max_borrow_limit"] or default_limit)
    active = int(row["active_borrows"])
    row["borrow_limit"] = limit
    row["remaining_limit"] = max(0, limit - active)
    return row


def get_user_active_borrows(user_id: int) -> list[dict[str, Any]]:
    """Return currently borrowed/overdue/pending books for a specific user."""
    return query_all(
        """
        SELECT br.*, b.title, b.author, b.isbn, b.cover_image, c.name AS category_name,
               DATEDIFF(DATE(br.due_date), CURDATE()) AS days_remaining
        FROM borrow_records br
        JOIN books b ON b.id = br.book_id
        JOIN categories c ON c.id = b.category_id
        WHERE br.user_id = %s AND br.status IN ('PENDING', 'BORROWED', 'OVERDUE')
        ORDER BY br.due_date ASC, br.request_date DESC
        """,
        (user_id,),
    )


def get_user_borrowing_history(user_id: int) -> list[dict[str, Any]]:
    """Return completed/past borrow records for a specific user."""
    return query_all(
        """
        SELECT br.*, b.title, b.author, b.cover_image, c.name AS category_name,
               rr.book_condition, rr.fine_generated
        FROM borrow_records br
        JOIN books b ON b.id = br.book_id
        JOIN categories c ON c.id = b.category_id
        LEFT JOIN return_records rr ON rr.borrow_id = br.id
        WHERE br.user_id = %s AND br.status IN ('RETURNED', 'DAMAGED', 'LOST', 'CANCELLED')
        ORDER BY COALESCE(br.return_date, br.updated_at) DESC
        LIMIT 100
        """,
        (user_id,),
    )


def get_user_reservations(user_id: int) -> list[dict[str, Any]]:
    """Return personal book reservations for a user."""
    return query_all(
        """
        SELECT r.*, b.title, b.author, b.cover_image, b.available_quantity
        FROM reservations r
        JOIN books b ON b.id = r.book_id
        WHERE r.user_id = %s
        ORDER BY FIELD(r.status, 'READY', 'WAITING', 'FULFILLED', 'CANCELLED', 'EXPIRED'), r.reserved_at DESC
        """,
        (user_id,),
    )


def get_user_fines(user_id: int) -> list[dict[str, Any]]:
    """Return only the current user's fine records."""
    return query_all(
        """
        SELECT f.*, br.borrow_code, b.title AS book_title
        FROM fines f
        JOIN borrow_records br ON br.id = f.borrow_id
        JOIN books b ON b.id = br.book_id
        WHERE f.user_id = %s
        ORDER BY f.calculated_at DESC
        """,
        (user_id,),
    )


def get_user_wishlist(user_id: int) -> list[dict[str, Any]]:
    """Return books saved to the user's wishlist."""
    return query_all(
        """
        SELECT b.*, c.name AS category_name, w.created_at AS saved_at
        FROM wishlist w
        JOIN books b ON b.id = w.book_id
        JOIN categories c ON c.id = b.category_id
        WHERE w.user_id = %s AND b.is_active = TRUE
        ORDER BY w.created_at DESC
        """,
        (user_id,),
    )


def is_book_in_wishlist(user_id: int, book_id: int) -> bool:
    row = query_one("SELECT id FROM wishlist WHERE user_id = %s AND book_id = %s", (user_id, book_id))
    return row is not None


def toggle_wishlist_item(user_id: int, book_id: int) -> tuple[bool, str]:
    """Add or remove a book from the user's wishlist."""
    existing = query_one("SELECT id FROM wishlist WHERE user_id = %s AND book_id = %s", (user_id, book_id))
    if existing:
        execute_query("DELETE FROM wishlist WHERE id = %s AND user_id = %s", (existing["id"], user_id))
        return False, "Removed from your wishlist."
    execute_query("INSERT IGNORE INTO wishlist (user_id, book_id) VALUES (%s, %s)", (user_id, book_id))
    return True, "Added to your wishlist."


def get_recommended_books_for_user(user_id: int, limit: int = 4) -> list[dict[str, Any]]:
    """Recommend unread books matching categories the user previously borrowed or wishlisted."""
    recs = query_all(
        """
        SELECT DISTINCT b.*, c.name AS category_name
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE b.is_active = TRUE
          AND b.id NOT IN (SELECT book_id FROM borrow_records WHERE user_id = %s)
          AND b.category_id IN (
              SELECT DISTINCT b2.category_id
              FROM books b2
              WHERE b2.id IN (
                  SELECT book_id FROM borrow_records WHERE user_id = %s
                  UNION
                  SELECT book_id FROM wishlist WHERE user_id = %s
              )
          )
        ORDER BY b.is_featured DESC, b.available_quantity DESC, b.id DESC
        LIMIT %s
        """,
        (user_id, user_id, user_id, limit),
    )
    if len(recs) < limit:
        existing_ids = {r["id"] for r in recs}
        fallback = query_all(
            """
            SELECT b.*, c.name AS category_name
            FROM books b
            JOIN categories c ON c.id = b.category_id
            WHERE b.is_active = TRUE
              AND b.id NOT IN (SELECT book_id FROM borrow_records WHERE user_id = %s)
              AND b.id NOT IN (SELECT book_id FROM wishlist WHERE user_id = %s)
            ORDER BY b.is_featured DESC, b.available_quantity DESC, b.id ASC
            LIMIT %s
            """,
            (user_id, user_id, limit + len(existing_ids)),
        )
        for row in fallback:
            if row["id"] not in existing_ids and len(recs) < limit:
                recs.append(row)
    return recs


def get_user_notifications(user_id: int, category: str = "") -> list[dict[str, Any]]:
    """Return user notifications ordered newest first, optionally by category."""
    clauses = ["user_id = %s"]
    params: list[Any] = [user_id]
    if category.strip():
        clauses.append("category = %s")
        params.append(category.strip().upper())

    return query_all(
        f"""
        SELECT * FROM notifications
        WHERE {' AND '.join(clauses)}
        ORDER BY is_read ASC, created_at DESC
        LIMIT 80
        """,
        tuple(params),
    )


def mark_notification_read(notif_id: int, user_id: int) -> None:
    execute_query("UPDATE notifications SET is_read = TRUE WHERE id = %s AND user_id = %s", (notif_id, user_id))


def mark_all_notifications_read(user_id: int, category: str = "") -> None:
    clauses = ["user_id = %s", "is_read = FALSE"]
    params: list[Any] = [user_id]
    if category.strip():
        clauses.append("category = %s")
        params.append(category.strip().upper())
    execute_query(
        f"UPDATE notifications SET is_read = TRUE WHERE {' AND '.join(clauses)}",
        tuple(params),
    )


def update_user_profile(user_id: int, full_name: str, phone: str) -> tuple[bool, str]:
    clean_name = full_name.strip()
    clean_phone = phone.strip()
    if len(clean_name) < 2:
        return False, "Full name must be at least 2 characters."
    execute_query(
        "UPDATE users SET full_name = %s, phone = %s WHERE id = %s",
        (clean_name, clean_phone or None, user_id),
    )
    return True, "Profile updated successfully."
