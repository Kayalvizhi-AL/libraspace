"""Staff circulation desk queries: daily overview, barcode/ISBN lookup, overdue & history."""

from typing import Any
from database import query_all, query_one


def get_staff_daily_overview() -> dict[str, Any]:
    """Return today's circulation metrics for the Staff Dashboard."""
    row = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM borrow_records WHERE DATE(issue_date) = CURDATE()) AS today_issued,
            (SELECT COUNT(*) FROM return_records WHERE DATE(returned_at) = CURDATE()) AS today_returned,
            (SELECT COUNT(*) FROM reservations WHERE status IN ('WAITING', 'READY')) AS open_reservations,
            (SELECT COUNT(*) FROM borrow_records WHERE status IN ('BORROWED', 'OVERDUE') AND due_date < NOW()) AS overdue_count,
            (SELECT COUNT(*) FROM borrow_records WHERE status = 'PENDING') AS pending_requests
        """
    )
    return row or {}


def lookup_book_by_code(code: str) -> dict[str, Any] | None:
    """Look up an active book by ISBN or Barcode."""
    clean = code.strip()
    if not clean:
        return None
    return query_one(
        """
        SELECT b.*, c.name AS category_name
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE b.is_active = TRUE AND (b.isbn = %s OR b.barcode = %s)
        LIMIT 1
        """,
        (clean, clean),
    )


def search_books_staff(q: str = "") -> list[dict[str, Any]]:
    """Search books and live availability by title, author, ISBN, or barcode."""
    clauses = ["b.is_active = TRUE"]
    params: list[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(b.title LIKE %s OR b.author LIKE %s OR b.isbn LIKE %s OR b.barcode LIKE %s)")
        params.extend([like, like, like, like])

    return query_all(
        f"""
        SELECT b.*, c.name AS category_name
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE {' AND '.join(clauses)}
        ORDER BY b.title ASC
        LIMIT 200
        """,
        tuple(params),
    )


def get_active_members_for_desk(q: str = "") -> list[dict[str, Any]]:
    """List regular USER members for issue/desk registration."""
    clauses = ["u.role = 'USER'"]
    params: list[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(u.full_name LIKE %s OR u.email LIKE %s OR u.member_code LIKE %s OR u.phone LIKE %s)")
        params.extend([like, like, like, like])

    return query_all(
        f"""
        SELECT u.id, u.member_code, u.full_name, u.email, u.phone, u.is_active, u.created_at,
               (SELECT COUNT(*) FROM borrow_records br WHERE br.user_id = u.id AND br.status IN ('BORROWED', 'OVERDUE')) AS active_borrows
        FROM users u
        WHERE {' AND '.join(clauses)}
        ORDER BY u.created_at DESC
        LIMIT 200
        """,
        tuple(params),
    )


def get_pending_borrow_requests() -> list[dict[str, Any]]:
    """Return pending member borrow requests awaiting staff approval."""
    return query_all(
        """
        SELECT br.*, u.full_name AS user_name, u.member_code,
               b.title AS book_title, b.isbn, b.available_quantity
        FROM borrow_records br
        JOIN users u ON u.id = br.user_id
        JOIN books b ON b.id = br.book_id
        WHERE br.status = 'PENDING'
        ORDER BY br.request_date ASC
        """
    )


def get_active_checked_out(q: str = "") -> list[dict[str, Any]]:
    """Return currently borrowed/overdue records for return processing."""
    clauses = ["br.status IN ('BORROWED', 'OVERDUE')"]
    params: list[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(br.borrow_code LIKE %s OR u.full_name LIKE %s OR u.member_code LIKE %s OR b.title LIKE %s OR b.isbn LIKE %s OR b.barcode LIKE %s)")
        params.extend([like, like, like, like, like, like])

    return query_all(
        f"""
        SELECT br.*, u.full_name AS user_name, u.member_code,
               b.title AS book_title, b.isbn, b.barcode,
               GREATEST(0, DATEDIFF(CURDATE(), DATE(br.due_date))) AS overdue_days
        FROM borrow_records br
        JOIN users u ON u.id = br.user_id
        JOIN books b ON b.id = br.book_id
        WHERE {' AND '.join(clauses)}
        ORDER BY br.due_date ASC
        LIMIT 200
        """,
        tuple(params),
    )


def get_overdue_books_with_preview(fine_per_day: float) -> list[dict[str, Any]]:
    """Return overdue checkouts along with dynamically computed estimated fine."""
    return query_all(
        """
        SELECT br.*, u.full_name AS user_name, u.member_code, u.phone,
               b.title AS book_title, b.isbn,
               GREATEST(1, CEIL(TIMESTAMPDIFF(SECOND, br.due_date, NOW()) / 86400)) AS overdue_days,
               ROUND(GREATEST(1, CEIL(TIMESTAMPDIFF(SECOND, br.due_date, NOW()) / 86400)) * %s, 2) AS estimated_fine
        FROM borrow_records br
        JOIN users u ON u.id = br.user_id
        JOIN books b ON b.id = br.book_id
        WHERE br.status IN ('BORROWED', 'OVERDUE') AND br.due_date < NOW()
        ORDER BY br.due_date ASC
        """,
        (fine_per_day,),
    )


def get_staff_fines_list() -> list[dict[str, Any]]:
    """List recorded fines for staff desk collection."""
    return query_all(
        """
        SELECT f.*, u.full_name AS user_name, u.member_code, br.borrow_code, b.title AS book_title
        FROM fines f
        JOIN users u ON u.id = f.user_id
        JOIN borrow_records br ON br.id = f.borrow_id
        JOIN books b ON b.id = br.book_id
        ORDER BY FIELD(f.status, 'UNPAID', 'PARTIAL', 'PAID', 'WAIVED'), f.calculated_at DESC
        LIMIT 200
        """
    )


def get_circulation_history() -> list[dict[str, Any]]:
    """Return combined borrowing & return history."""
    return query_all(
        """
        SELECT br.borrow_code, br.status, br.issue_date, br.due_date, br.return_date,
               u.full_name AS user_name, u.member_code,
               b.title AS book_title, b.isbn,
               rr.book_condition, rr.fine_generated
        FROM borrow_records br
        JOIN users u ON u.id = br.user_id
        JOIN books b ON b.id = br.book_id
        LEFT JOIN return_records rr ON rr.borrow_id = br.id
        ORDER BY br.created_at DESC, br.id DESC
        LIMIT 250
        """
    )
