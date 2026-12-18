"""Admin dashboard queries, CRUD operations, analytics, and reporting queries."""

from datetime import date
from typing import Any
from werkzeug.security import generate_password_hash

from database import db_transaction, execute_query, query_all, query_one
from models.user_model import log_activity


def get_admin_overview_stats() -> dict[str, Any]:
    """Return all KPI metrics for the Admin Dashboard overview."""
    row = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM books WHERE is_active = TRUE) AS total_books,
            (SELECT COALESCE(SUM(total_quantity), 0) FROM books WHERE is_active = TRUE) AS total_copies,
            (SELECT COALESCE(SUM(available_quantity), 0) FROM books WHERE is_active = TRUE) AS available_copies,
            (SELECT COUNT(*) FROM users WHERE role = 'USER') AS total_users,
            (SELECT COUNT(*) FROM users WHERE role = 'STAFF') AS total_staff,
            (SELECT COUNT(*) FROM borrow_records WHERE status IN ('BORROWED', 'OVERDUE')) AS issued_books,
            (SELECT COUNT(*) FROM borrow_records WHERE status = 'OVERDUE' OR (status = 'BORROWED' AND due_date < NOW())) AS overdue_books,
            (SELECT COUNT(*) FROM reservations WHERE status IN ('WAITING', 'READY')) AS reservations,
            (SELECT COALESCE(SUM(amount - paid_amount), 0) FROM fines WHERE status IN ('UNPAID', 'PARTIAL')) AS unpaid_fines,
            (SELECT COALESCE(SUM(paid_amount), 0) FROM fines WHERE status IN ('PAID', 'PARTIAL')) AS collected_fines
        """
    )
    return row or {}


def get_monthly_borrowing_analytics(months: int = 6) -> list[dict[str, Any]]:
    """Return monthly borrow & return counts for Chart.js."""
    return query_all(
        """
        SELECT DATE_FORMAT(COALESCE(issue_date, request_date), '%%Y-%%m') AS ym,
               DATE_FORMAT(COALESCE(issue_date, request_date), '%%b %%Y') AS label,
               COUNT(*) AS borrow_count,
               SUM(CASE WHEN status = 'RETURNED' THEN 1 ELSE 0 END) AS return_count
        FROM borrow_records
        WHERE COALESCE(issue_date, request_date) >= DATE_SUB(CURDATE(), INTERVAL %s MONTH)
        GROUP BY ym, label
        ORDER BY ym ASC
        """,
        (months,),
    )


def get_most_borrowed_books(limit: int = 5) -> list[dict[str, Any]]:
    """Return top borrowed books."""
    return query_all(
        """
        SELECT b.id, b.title, b.author, b.isbn, c.name AS category_name,
               b.available_quantity, b.total_quantity, COUNT(br.id) AS borrow_count
        FROM books b
        JOIN categories c ON c.id = b.category_id
        LEFT JOIN borrow_records br ON br.book_id = b.id
        WHERE b.is_active = TRUE
        GROUP BY b.id, c.name
        ORDER BY borrow_count DESC, b.title ASC
        LIMIT %s
        """,
        (limit,),
    )


def get_category_distribution() -> list[dict[str, Any]]:
    """Return book counts and borrow counts per category for analytics."""
    return query_all(
        """
        SELECT c.name, COUNT(DISTINCT b.id) AS book_titles,
               COALESCE(SUM(b.total_quantity), 0) AS total_copies,
               COUNT(br.id) AS borrow_count
        FROM categories c
        LEFT JOIN books b ON b.category_id = c.id AND b.is_active = TRUE
        LEFT JOIN borrow_records br ON br.book_id = b.id
        GROUP BY c.id, c.name
        ORDER BY book_titles DESC, c.name ASC
        """
    )


def get_all_books_admin(q: str = "", category_id: int | None = None) -> list[dict[str, Any]]:
    """List all books (including deactivated) for Admin book management."""
    clauses = ["1=1"]
    params: list[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(b.title LIKE %s OR b.author LIKE %s OR b.isbn LIKE %s OR b.barcode LIKE %s)")
        params.extend([like, like, like, like])
    if category_id:
        clauses.append("b.category_id = %s")
        params.append(category_id)

    return query_all(
        f"""
        SELECT b.*, c.name AS category_name
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE {' AND '.join(clauses)}
        ORDER BY b.is_active DESC, b.created_at DESC, b.id DESC
        """,
        tuple(params),
    )


def create_book(data: dict[str, Any], actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    """Create a new book record in MySQL."""
    total_qty = max(0, int(data.get("total_quantity", 1)))
    isbn = data["isbn"].strip()
    if query_one("SELECT id FROM books WHERE isbn = %s", (isbn,)):
        return False, "A book with this ISBN already exists."

    barcode = (data.get("barcode") or "").strip() or None
    if barcode and query_one("SELECT id FROM books WHERE barcode = %s", (barcode,)):
        return False, "A book with this barcode already exists."

    cover = (data.get("cover_image") or "").strip() or "/static/images/covers/default-cover.svg"
    pub_year = int(data["publication_year"]) if str(data.get("publication_year", "")).strip() else None

    new_id = execute_query(
        """
        INSERT INTO books (
            title, author, isbn, barcode, publisher, publication_year,
            category_id, description, cover_image, shelf_location,
            total_quantity, available_quantity, is_featured, is_active
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
        """,
        (
            data["title"].strip(),
            data["author"].strip(),
            isbn,
            barcode,
            (data.get("publisher") or "").strip() or None,
            pub_year,
            int(data["category_id"]),
            (data.get("description") or "").strip() or None,
            cover,
            (data.get("shelf_location") or "").strip() or None,
            total_qty,
            total_qty,
            bool(data.get("is_featured")),
        ),
    )
    log_activity(
        action="BOOK_CREATED",
        description=f"Added book '{data['title'].strip()}' (ISBN: {isbn}, Qty: {total_qty})",
        actor_id=actor_id,
        actor_role="ADMIN",
        entity_type="book",
        entity_id=new_id,
        ip_address=ip_address,
    )
    return True, f"Book '{data['title'].strip()}' added to catalogue."


def update_book(book_id: int, data: dict[str, Any], actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    """Update book metadata and adjust total/available quantities safely."""
    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT * FROM books WHERE id = %s FOR UPDATE", (book_id,))
        existing = cursor.fetchone()
        if not existing:
            return False, "Book not found."

        isbn = data["isbn"].strip()
        cursor.execute("SELECT id FROM books WHERE isbn = %s AND id != %s", (isbn, book_id))
        if cursor.fetchone():
            return False, "Another book already uses this ISBN."

        checked_out = int(existing["total_quantity"]) - int(existing["available_quantity"])
        new_total = max(0, int(data.get("total_quantity", existing["total_quantity"])))
        if new_total < checked_out:
            return False, f"Total quantity cannot be less than currently issued copies ({checked_out})."
        new_available = new_total - checked_out

        pub_year = int(data["publication_year"]) if str(data.get("publication_year", "")).strip() else None
        barcode = (data.get("barcode") or "").strip() or None
        cover = (data.get("cover_image") or "").strip() or existing["cover_image"]

        cursor.execute(
            """
            UPDATE books
            SET title = %s, author = %s, isbn = %s, barcode = %s, publisher = %s,
                publication_year = %s, category_id = %s, description = %s,
                cover_image = %s, shelf_location = %s, total_quantity = %s,
                available_quantity = %s, is_featured = %s
            WHERE id = %s
            """,
            (
                data["title"].strip(),
                data["author"].strip(),
                isbn,
                barcode,
                (data.get("publisher") or "").strip() or None,
                pub_year,
                int(data["category_id"]),
                (data.get("description") or "").strip() or None,
                cover,
                (data.get("shelf_location") or "").strip() or None,
                new_total,
                new_available,
                bool(data.get("is_featured")),
                book_id,
            ),
        )

    log_activity(
        action="BOOK_UPDATED",
        description=f"Updated book #{book_id} '{data['title'].strip()}' (Total: {new_total}, Avail: {new_available})",
        actor_id=actor_id,
        actor_role="ADMIN",
        entity_type="book",
        entity_id=book_id,
        ip_address=ip_address,
    )
    return True, f"Updated '{data['title'].strip()}' successfully."


def toggle_book_status(book_id: int, actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    """Activate or deactivate a book without deleting transaction history."""
    book = query_one("SELECT id, title, is_active FROM books WHERE id = %s", (book_id,))
    if not book:
        return False, "Book not found."
    next_state = not bool(book["is_active"])
    execute_query("UPDATE books SET is_active = %s WHERE id = %s", (next_state, book_id))
    label = "activated" if next_state else "deactivated"
    log_activity(
        action="BOOK_STATUS_CHANGED",
        description=f"Book '{book['title']}' {label}",
        actor_id=actor_id,
        actor_role="ADMIN",
        entity_type="book",
        entity_id=book_id,
        ip_address=ip_address,
    )
    return True, f"Book '{book['title']}' {label}."


def get_all_categories_admin() -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT c.*, COUNT(b.id) AS book_count
        FROM categories c
        LEFT JOIN books b ON b.category_id = c.id
        GROUP BY c.id
        ORDER BY c.name ASC
        """
    )


def save_category(name: str, description: str, icon: str, actor_id: int, cat_id: int | None = None, ip_address: str | None = None) -> tuple[bool, str]:
    clean_name = name.strip()
    if len(clean_name) < 2:
        return False, "Category name must be at least 2 characters."
    slug = "-".join(clean_name.lower().replace("&", "and").split())
    clean_icon = icon.strip() or "fa-book"

    if cat_id:
        execute_query(
            "UPDATE categories SET name = %s, slug = %s, description = %s, icon = %s WHERE id = %s",
            (clean_name, slug, description.strip() or None, clean_icon, cat_id),
        )
        msg = f"Category '{clean_name}' updated."
    else:
        if query_one("SELECT id FROM categories WHERE LOWER(name) = LOWER(%s) OR slug = %s", (clean_name, slug)):
            return False, "Category already exists."
        cat_id = execute_query(
            "INSERT INTO categories (name, slug, description, icon) VALUES (%s, %s, %s, %s)",
            (clean_name, slug, description.strip() or None, clean_icon),
        )
        msg = f"Category '{clean_name}' created."

    log_activity("CATEGORY_SAVED", msg, actor_id=actor_id, actor_role="ADMIN", entity_type="category", entity_id=cat_id, ip_address=ip_address)
    return True, msg


def toggle_category_status(cat_id: int, actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    cat = query_one("SELECT id, name, is_active FROM categories WHERE id = %s", (cat_id,))
    if not cat:
        return False, "Category not found."
    next_state = not bool(cat["is_active"])
    execute_query("UPDATE categories SET is_active = %s WHERE id = %s", (next_state, cat_id))
    label = "activated" if next_state else "deactivated"
    log_activity("CATEGORY_STATUS_CHANGED", f"Category '{cat['name']}' {label}", actor_id=actor_id, actor_role="ADMIN", entity_type="category", entity_id=cat_id, ip_address=ip_address)
    return True, f"Category '{cat['name']}' {label}."


def get_all_staff() -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT u.id AS user_id, u.member_code, u.full_name, u.email, u.username, u.phone,
               u.is_active, u.last_login_at, s.employee_code, s.department, s.designation, s.joined_date
        FROM users u
        LEFT JOIN staff s ON s.user_id = u.id
        WHERE u.role = 'STAFF'
        ORDER BY u.created_at DESC
        """
    )


def create_staff_account(
    full_name: str,
    email: str,
    phone: str,
    password: str,
    department: str,
    designation: str,
    actor_id: int,
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Authorized Admin-only creation of a STAFF user and linked staff profile."""
    clean_email = email.strip().lower()
    if len(password) < 8:
        return False, "Staff password must be at least 8 characters."
    if query_one("SELECT id FROM users WHERE LOWER(email) = %s", (clean_email,)):
        return False, "An account with this email already exists."

    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM users")
        next_num = int(cursor.fetchone()["next_id"])
        member_code = f"LIB-STF-{next_num:04d}"
        emp_code = f"EMP-STF-{next_num:04d}"
        username = clean_email.split("@")[0][:40]
        cursor.execute("SELECT COUNT(*) AS cnt FROM users WHERE username = %s", (username,))
        if cursor.fetchone()["cnt"] > 0:
            username = f"{username}_{next_num}"

        cursor.execute(
            """
            INSERT INTO users (member_code, full_name, email, username, phone, password_hash, role, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, 'STAFF', TRUE)
            """,
            (member_code, full_name.strip(), clean_email, username, phone.strip() or None, generate_password_hash(password)),
        )
        new_user_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO staff (user_id, employee_code, department, designation, joined_date, created_by)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (new_user_id, emp_code, department.strip() or "Circulation", designation.strip() or "Library Staff", date.today(), actor_id),
        )

    log_activity("STAFF_CREATED", f"Created staff account {clean_email} ({emp_code})", actor_id=actor_id, actor_role="ADMIN", entity_type="user", entity_id=new_user_id, ip_address=ip_address)
    return True, f"Staff account created for {full_name.strip()} ({emp_code})."


def get_all_users_admin(q: str = "") -> list[dict[str, Any]]:
    clauses = ["u.role = 'USER'"]
    params: list[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(u.full_name LIKE %s OR u.email LIKE %s OR u.member_code LIKE %s)")
        params.extend([like, like, like])

    return query_all(
        f"""
        SELECT u.*,
               (SELECT COUNT(*) FROM borrow_records br WHERE br.user_id = u.id AND br.status IN ('BORROWED', 'OVERDUE')) AS active_borrows,
               (SELECT COALESCE(SUM(f.amount - f.paid_amount), 0) FROM fines f WHERE f.user_id = u.id AND f.status IN ('UNPAID', 'PARTIAL')) AS unpaid_fines
        FROM users u
        WHERE {' AND '.join(clauses)}
        ORDER BY u.created_at DESC
        """,
        tuple(params),
    )


def toggle_user_active(target_user_id: int, actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    target = query_one("SELECT id, full_name, email, role, is_active FROM users WHERE id = %s", (target_user_id,))
    if not target:
        return False, "Account not found."
    if target["id"] == actor_id:
        return False, "You cannot deactivate your own active Admin account."

    next_state = not bool(target["is_active"])
    with db_transaction() as (_conn, cursor):
        cursor.execute("UPDATE users SET is_active = %s WHERE id = %s", (next_state, target_user_id))
        if target["role"] == "STAFF":
            cursor.execute("UPDATE staff SET is_active = %s WHERE user_id = %s", (next_state, target_user_id))

    label = "activated" if next_state else "deactivated"
    log_activity("USER_STATUS_CHANGED", f"Account {target['email']} ({target['role']}) {label}", actor_id=actor_id, actor_role="ADMIN", entity_type="user", entity_id=target_user_id, ip_address=ip_address)
    return True, f"{target['full_name']} has been {label}."


def get_borrow_records_admin(status_filter: str = "") -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if status_filter:
        clauses.append("br.status = %s")
        params.append(status_filter)

    return query_all(
        f"""
        SELECT br.*, u.full_name AS user_name, u.member_code, u.email AS user_email,
               b.title AS book_title, b.isbn
        FROM borrow_records br
        JOIN users u ON u.id = br.user_id
        JOIN books b ON b.id = br.book_id
        WHERE {' AND '.join(clauses)}
        ORDER BY br.created_at DESC, br.id DESC
        LIMIT 200
        """,
        tuple(params),
    )


def get_return_records_admin() -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT rr.*, br.borrow_code, u.full_name AS user_name, b.title AS book_title,
               rec.full_name AS received_by_name
        FROM return_records rr
        JOIN borrow_records br ON br.id = rr.borrow_id
        JOIN users u ON u.id = rr.user_id
        JOIN books b ON b.id = rr.book_id
        LEFT JOIN users rec ON rec.id = rr.received_by
        ORDER BY rr.returned_at DESC
        LIMIT 200
        """
    )


def get_fines_admin(status_filter: str = "") -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if status_filter:
        clauses.append("f.status = %s")
        params.append(status_filter)

    return query_all(
        f"""
        SELECT f.*, u.full_name AS user_name, u.email AS user_email, br.borrow_code, b.title AS book_title
        FROM fines f
        JOIN users u ON u.id = f.user_id
        JOIN borrow_records br ON br.id = f.borrow_id
        JOIN books b ON b.id = br.book_id
        WHERE {' AND '.join(clauses)}
        ORDER BY f.calculated_at DESC
        LIMIT 200
        """,
        tuple(params),
    )


def get_reservations_admin() -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT r.*, u.full_name AS user_name, u.member_code, b.title AS book_title, b.available_quantity
        FROM reservations r
        JOIN users u ON u.id = r.user_id
        JOIN books b ON b.id = r.book_id
        ORDER BY FIELD(r.status, 'READY', 'WAITING', 'FULFILLED', 'CANCELLED', 'EXPIRED'), r.reserved_at DESC
        LIMIT 200
        """
    )


def get_announcements_admin() -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT a.*, u.full_name AS author_name
        FROM announcements a
        LEFT JOIN users u ON u.id = a.created_by
        ORDER BY a.created_at DESC
        """
    )


def create_announcement(title: str, content: str, audience: str, actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    if len(title.strip()) < 3 or len(content.strip()) < 5:
        return False, "Announcement title and message are required."
    aud = audience if audience in {"ALL", "USERS", "STAFF"} else "ALL"

    with db_transaction() as (_conn, cursor):
        cursor.execute(
            "INSERT INTO announcements (title, content, audience, created_by) VALUES (%s, %s, %s, %s)",
            (title.strip(), content.strip(), aud, actor_id),
        )
        ann_id = cursor.lastrowid
        role_filter = "('USER', 'STAFF', 'ADMIN')" if aud == "ALL" else ("('USER')" if aud == "USERS" else "('STAFF')")
        cursor.execute(
            f"""
            INSERT INTO notifications (user_id, title, message, category)
            SELECT id, %s, %s, 'ANNOUNCEMENT'
            FROM users
            WHERE is_active = TRUE AND role IN {role_filter}
            """,
            (title.strip()[:140], content.strip()),
        )

    log_activity("ANNOUNCEMENT_PUBLISHED", f"Published announcement '{title.strip()}' to {aud}", actor_id=actor_id, actor_role="ADMIN", entity_type="announcement", entity_id=ann_id, ip_address=ip_address)
    return True, "Announcement published and notifications delivered."


def update_library_settings(updates: dict[str, str], actor_id: int, ip_address: str | None = None) -> tuple[bool, str]:
    with db_transaction() as (_conn, cursor):
        for key, value in updates.items():
            cursor.execute(
                """
                INSERT INTO library_settings (setting_key, setting_value, updated_by)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value), updated_by = VALUES(updated_by)
                """,
                (key, value.strip(), actor_id),
            )
    log_activity("SETTINGS_UPDATED", "Updated LibraSpace website & policy settings", actor_id=actor_id, actor_role="ADMIN", ip_address=ip_address)
    return True, "Website and library settings saved."


def get_activity_logs(role_filter: str = "", limit: int = 120) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if role_filter:
        clauses.append("al.actor_role = %s")
        params.append(role_filter)
    params.append(limit)

    return query_all(
        f"""
        SELECT al.*, u.full_name AS actor_name, u.email AS actor_email
        FROM activity_logs al
        LEFT JOIN users u ON u.id = al.actor_id
        WHERE {' AND '.join(clauses)}
        ORDER BY al.created_at DESC, al.id DESC
        LIMIT %s
        """,
        tuple(params),
    )
