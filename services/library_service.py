"""Transactional library operations with MySQL row-level locking."""

from datetime import datetime, timedelta
import math
import uuid
from typing import Any

from database import db_transaction, execute_query
from models.settings_model import get_all_settings
from models.user_model import log_activity


def _code(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def sync_overdue_statuses() -> int:
    """Mark active BORROWED records past due_date as OVERDUE."""
    return execute_query(
        """
        UPDATE borrow_records
        SET status = 'OVERDUE'
        WHERE status = 'BORROWED' AND due_date < NOW()
        """
    )


def generate_due_date_reminders() -> int:
    """Create once-per-day DUE_REMINDER notifications for loans due within 48 hours."""
    return execute_query(
        """
        INSERT INTO notifications (user_id, title, message, category)
        SELECT br.user_id,
               'Upcoming Book Due Date',
               CONCAT("Reminder: '", b.title, "' (", br.borrow_code, ") is due on ", DATE_FORMAT(br.due_date, '%%d %%b %%Y'), "."),
               'DUE_REMINDER'
        FROM borrow_records br
        JOIN books b ON b.id = br.book_id
        WHERE br.status = 'BORROWED'
          AND br.due_date BETWEEN NOW() AND DATE_ADD(NOW(), INTERVAL 2 DAY)
          AND NOT EXISTS (
              SELECT 1 FROM notifications n
              WHERE n.user_id = br.user_id
                AND n.category = 'DUE_REMINDER'
                AND n.message LIKE CONCAT('%%', br.borrow_code, '%%')
                AND DATE(n.created_at) = CURDATE()
          )
        """
    )


def issue_book_transaction(
    user_id: int,
    book_id: int,
    actor_id: int | None = None,
    actor_role: str | None = None,
    ip_address: str | None = None,
    pending_only: bool = False,
    notes: str = "",
) -> tuple[bool, str]:
    """Issue a book (or create a PENDING borrow request) atomically with FOR UPDATE locking."""
    settings = get_all_settings()
    default_limit = int(settings.get("max_borrow_limit", 5))
    loan_days = int(settings.get("loan_days", 14))

    with db_transaction() as (_conn, cursor):
        # Lock member row to safely enforce active status and borrow limit
        cursor.execute(
            "SELECT id, full_name, email, role, max_borrow_limit, is_active FROM users WHERE id = %s FOR UPDATE",
            (user_id,),
        )
        member = cursor.fetchone()
        if not member or not member["is_active"]:
            return False, "Selected member account does not exist or is inactive."

        # Check unpaid fines block if any severe unpaid balance exists? Allow unless locked? Keep clear rule:
        limit = int(member["max_borrow_limit"] or default_limit)
        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM borrow_records
            WHERE user_id = %s AND status IN ('PENDING', 'BORROWED', 'OVERDUE')
            """,
            (user_id,),
        )
        active_count = int(cursor.fetchone()["cnt"])
        if active_count >= limit:
            return False, f"Borrowing limit reached ({active_count}/{limit} active books or requests)."

        # Prevent duplicate active borrow/request for the same book by the same user
        cursor.execute(
            """
            SELECT id FROM borrow_records
            WHERE user_id = %s AND book_id = %s AND status IN ('PENDING', 'BORROWED', 'OVERDUE')
            LIMIT 1
            """,
            (user_id, book_id),
        )
        if cursor.fetchone():
            return False, "This member already has an active borrow or pending request for this book."

        # Lock the book row so concurrent requests cannot double-allocate the last copy
        cursor.execute(
            "SELECT id, title, available_quantity, is_active FROM books WHERE id = %s FOR UPDATE",
            (book_id,),
        )
        book = cursor.fetchone()
        if not book or not book["is_active"]:
            return False, "Selected book is unavailable or deactivated."

        if book["available_quantity"] <= 0:
            return False, "No available copies left. Please reserve this book instead."

        borrow_code = _code("BRW")
        now = datetime.now()

        if pending_only:
            cursor.execute(
                """
                INSERT INTO borrow_records (borrow_code, user_id, book_id, issued_by, status, request_date, notes)
                VALUES (%s, %s, %s, NULL, 'PENDING', %s, %s)
                """,
                (borrow_code, user_id, book_id, now, notes[:255] if notes else None),
            )
            cursor.execute(
                """
                INSERT INTO notifications (user_id, title, message, category)
                VALUES (%s, %s, %s, 'BORROW')
                """,
                (
                    user_id,
                    "Borrow Request Submitted",
                    f"Your borrow request ({borrow_code}) for '{book['title']}' is awaiting staff approval.",
                ),
            )
            msg = f"Borrow request {borrow_code} submitted for '{book['title']}'."
        else:
            due_date = now + timedelta(days=loan_days)
            cursor.execute(
                "UPDATE books SET available_quantity = available_quantity - 1 WHERE id = %s AND available_quantity > 0",
                (book_id,),
            )
            if cursor.rowcount == 0:
                return False, "No available copies left."

            cursor.execute(
                """
                INSERT INTO borrow_records (
                    borrow_code, user_id, book_id, issued_by, status,
                    request_date, issue_date, due_date, notes
                ) VALUES (%s, %s, %s, %s, 'BORROWED', %s, %s, %s, %s)
                """,
                (borrow_code, user_id, book_id, actor_id, now, now, due_date, notes[:255] if notes else None),
            )
            # Mark any READY/WAITING reservation by this user for this book as FULFILLED
            cursor.execute(
                """
                UPDATE reservations
                SET status = 'FULFILLED', handled_by = %s
                WHERE user_id = %s AND book_id = %s AND status IN ('WAITING', 'READY')
                """,
                (actor_id, user_id, book_id),
            )
            cursor.execute(
                """
                INSERT INTO notifications (user_id, title, message, category)
                VALUES (%s, %s, %s, 'BORROW')
                """,
                (
                    user_id,
                    "Book Issued",
                    f"'{book['title']}' ({borrow_code}) has been issued to you. Due on {due_date.strftime('%d %b %Y')}.",
                ),
            )
            msg = f"Issued '{book['title']}' to {member['full_name']} (Code: {borrow_code})."

    log_activity(
        action="BOOK_BORROW_REQUEST" if pending_only else "BOOK_ISSUED",
        description=msg,
        actor_id=actor_id or user_id,
        actor_role=actor_role,
        entity_type="book",
        entity_id=book_id,
        ip_address=ip_address,
    )
    return True, msg


def approve_pending_borrow(
    borrow_id: int,
    actor_id: int,
    actor_role: str,
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Approve a PENDING borrow request atomically and decrement available stock."""
    settings = get_all_settings()
    loan_days = int(settings.get("loan_days", 14))

    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT * FROM borrow_records WHERE id = %s FOR UPDATE", (borrow_id,))
        rec = cursor.fetchone()
        if not rec or rec["status"] != "PENDING":
            return False, "Only pending borrow requests can be approved."

        cursor.execute("SELECT id, title, available_quantity FROM books WHERE id = %s FOR UPDATE", (rec["book_id"],))
        book = cursor.fetchone()
        if not book or book["available_quantity"] <= 0:
            return False, "Cannot approve request: zero copies currently available."

        now = datetime.now()
        due_date = now + timedelta(days=loan_days)

        cursor.execute(
            "UPDATE books SET available_quantity = available_quantity - 1 WHERE id = %s AND available_quantity > 0",
            (book["id"],),
        )
        cursor.execute(
            """
            UPDATE borrow_records
            SET status = 'BORROWED', issued_by = %s, issue_date = %s, due_date = %s
            WHERE id = %s
            """,
            (actor_id, now, due_date, borrow_id),
        )
        cursor.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (%s, %s, %s, 'BORROW')
            """,
            (
                rec["user_id"],
                "Borrow Request Approved",
                f"Your request for '{book['title']}' was approved. Due on {due_date.strftime('%d %b %Y')}.",
            ),
        )

    log_activity(
        action="BORROW_APPROVED",
        description=f"Approved borrow {rec['borrow_code']} for '{book['title']}'",
        actor_id=actor_id,
        actor_role=actor_role,
        entity_type="borrow_record",
        entity_id=borrow_id,
        ip_address=ip_address,
    )
    return True, f"Borrow request {rec['borrow_code']} approved and issued."


def return_book_transaction(
    borrow_id: int,
    received_by: int,
    actor_role: str,
    book_condition: str = "GOOD",
    remarks: str = "",
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Process a book return, restore stock (unless LOST), calculate overdue/damage fine, and notify."""
    settings = get_all_settings()
    fine_per_day = float(settings.get("fine_per_day", 5.0))
    currency = settings.get("currency_symbol", "₹")
    cond = book_condition.upper() if book_condition.upper() in {"GOOD", "DAMAGED", "LOST"} else "GOOD"

    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT * FROM borrow_records WHERE id = %s FOR UPDATE", (borrow_id,))
        rec = cursor.fetchone()
        if not rec or rec["status"] not in {"BORROWED", "OVERDUE"}:
            return False, "This record is not currently checked out."

        cursor.execute("SELECT id, title, available_quantity, total_quantity FROM books WHERE id = %s FOR UPDATE", (rec["book_id"],))
        book = cursor.fetchone()

        now = datetime.now()
        days_overdue = 0
        if rec["due_date"] and now > rec["due_date"]:
            delta_seconds = (now - rec["due_date"]).total_seconds()
            days_overdue = max(1, math.ceil(delta_seconds / 86400))

        fine_amount = round(days_overdue * fine_per_day, 2)
        if cond == "DAMAGED" and fine_amount == 0:
            fine_amount = 100.00
        elif cond == "LOST":
            fine_amount = max(fine_amount, 500.00)

        new_borrow_status = "RETURNED" if cond == "GOOD" else cond

        cursor.execute(
            """
            UPDATE borrow_records
            SET status = %s, return_date = %s
            WHERE id = %s
            """,
            (new_borrow_status, now, borrow_id),
        )

        cursor.execute(
            """
            INSERT INTO return_records (borrow_id, book_id, user_id, received_by, returned_at, book_condition, days_overdue, fine_generated, remarks)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (borrow_id, rec["book_id"], rec["user_id"], received_by, now, cond, days_overdue, fine_amount, remarks[:255] if remarks else None),
        )

        if cond != "LOST":
            cursor.execute(
                """
                UPDATE books
                SET available_quantity = LEAST(total_quantity, available_quantity + 1)
                WHERE id = %s
                """,
                (book["id"],),
            )
            # Promote first waiting reservation to READY if any exist
            cursor.execute(
                """
                SELECT id, user_id, reservation_code
                FROM reservations
                WHERE book_id = %s AND status = 'WAITING'
                ORDER BY queue_position ASC, reserved_at ASC
                LIMIT 1
                FOR UPDATE
                """,
                (book["id"],),
            )
            next_res = cursor.fetchone()
            if next_res:
                cursor.execute(
                    """
                    UPDATE reservations
                    SET status = 'READY', expires_at = %s, handled_by = %s
                    WHERE id = %s
                    """,
                    (now + timedelta(days=2), received_by, next_res["id"]),
                )
                cursor.execute(
                    """
                    INSERT INTO notifications (user_id, title, message, category)
                    VALUES (%s, %s, %s, 'RESERVATION')
                    """,
                    (
                        next_res["user_id"],
                        "Reserved Book Ready!",
                        f"'{book['title']}' ({next_res['reservation_code']}) is now available for pickup within 48 hours.",
                    ),
                )
        else:
            # Book lost: reduce total_quantity permanently by 1 (minimum 0)
            cursor.execute(
                "UPDATE books SET total_quantity = GREATEST(0, total_quantity - 1) WHERE id = %s",
                (book["id"],),
            )

        if fine_amount > 0:
            fine_reason = "OVERDUE" if (cond == "GOOD" and days_overdue > 0) else cond
            cursor.execute(
                """
                INSERT INTO fines (user_id, borrow_id, amount, reason, status, notes)
                VALUES (%s, %s, %s, %s, 'UNPAID', %s)
                """,
                (
                    rec["user_id"],
                    borrow_id,
                    fine_amount,
                    fine_reason,
                    f"{days_overdue} day(s) overdue; condition: {cond}",
                ),
            )
            cursor.execute(
                """
                INSERT INTO notifications (user_id, title, message, category)
                VALUES (%s, %s, %s, 'FINE')
                """,
                (
                    rec["user_id"],
                    "Fine Assessed on Return",
                    f"A fine of {currency}{fine_amount:.2f} was recorded for '{book['title']}' ({fine_reason}).",
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO notifications (user_id, title, message, category)
                VALUES (%s, %s, %s, 'BORROW')
                """,
                (
                    rec["user_id"],
                    "Book Returned",
                    f"Thank you for returning '{book['title']}' ({rec['borrow_code']}) on time.",
                ),
            )

    summary = f"Returned '{book['title']}' ({rec['borrow_code']}, condition: {cond})"
    if fine_amount > 0:
        summary += f" — Fine: {currency}{fine_amount:.2f}"

    log_activity(
        action="BOOK_RETURNED",
        description=summary,
        actor_id=received_by,
        actor_role=actor_role,
        entity_type="borrow_record",
        entity_id=borrow_id,
        ip_address=ip_address,
    )
    return True, summary


def renew_borrow_transaction(
    borrow_id: int,
    user_id: int,
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Extend due date for an eligible active borrow owned by user_id."""
    settings = get_all_settings()
    max_renewals = int(settings.get("max_renewals", 2))
    loan_days = int(settings.get("loan_days", 14))

    with db_transaction() as (_conn, cursor):
        cursor.execute(
            "SELECT * FROM borrow_records WHERE id = %s AND user_id = %s FOR UPDATE",
            (borrow_id, user_id),
        )
        rec = cursor.fetchone()
        if not rec or rec["status"] != "BORROWED":
            return False, "Only active, non-overdue borrowed books can be renewed."
        if rec["renewal_count"] >= max_renewals:
            return False, f"Renewal limit ({max_renewals}) reached for this borrow."

        # Block renewal if someone else is waiting in the reservation queue
        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM reservations WHERE book_id = %s AND status IN ('WAITING', 'READY')",
            (rec["book_id"],),
        )
        if cursor.fetchone()["cnt"] > 0:
            return False, "Cannot renew because another member has reserved this title."

        new_due = (rec["due_date"] or datetime.now()) + timedelta(days=loan_days)
        cursor.execute(
            """
            UPDATE borrow_records
            SET due_date = %s, renewal_count = renewal_count + 1
            WHERE id = %s
            """,
            (new_due, borrow_id),
        )
        cursor.execute("SELECT title FROM books WHERE id = %s", (rec["book_id"],))
        book = cursor.fetchone()
        cursor.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (%s, %s, %s, 'DUE_REMINDER')
            """,
            (
                user_id,
                "Book Renewed",
                f"'{book['title']}' due date extended to {new_due.strftime('%d %b %Y')}.",
            ),
        )

    log_activity(
        action="BOOK_RENEWED",
        description=f"Renewed borrow {rec['borrow_code']} until {new_due.strftime('%Y-%m-%d')}",
        actor_id=user_id,
        actor_role="USER",
        entity_type="borrow_record",
        entity_id=borrow_id,
        ip_address=ip_address,
    )
    return True, f"Renewed successfully! New due date: {new_due.strftime('%d %b %Y')}."


def reserve_book_transaction(
    user_id: int,
    book_id: int,
    actor_id: int | None = None,
    actor_role: str | None = None,
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Place a reservation on an unavailable book atomically."""
    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT id, title, available_quantity, is_active FROM books WHERE id = %s FOR UPDATE", (book_id,))
        book = cursor.fetchone()
        if not book or not book["is_active"]:
            return False, "Book is not active."

        cursor.execute(
            """
            SELECT id FROM reservations
            WHERE user_id = %s AND book_id = %s AND status IN ('WAITING', 'READY')
            LIMIT 1
            """,
            (user_id, book_id),
        )
        if cursor.fetchone():
            return False, "You already have an active reservation for this book."

        cursor.execute(
            """
            SELECT COALESCE(MAX(queue_position), 0) + 1 AS next_pos
            FROM reservations
            WHERE book_id = %s AND status IN ('WAITING', 'READY')
            """,
            (book_id,),
        )
        queue_pos = int(cursor.fetchone()["next_pos"])
        res_code = _code("RES")
        status = "READY" if book["available_quantity"] > 0 else "WAITING"
        expires_at = datetime.now() + timedelta(days=2) if status == "READY" else None

        cursor.execute(
            """
            INSERT INTO reservations (reservation_code, user_id, book_id, status, queue_position, expires_at, handled_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (res_code, user_id, book_id, status, queue_pos, expires_at, actor_id),
        )
        cursor.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (%s, %s, %s, 'RESERVATION')
            """,
            (
                user_id,
                "Reservation Confirmed",
                f"Reservation {res_code} placed for '{book['title']}' (Queue #{queue_pos}, Status: {status}).",
            ),
        )

    log_activity(
        action="BOOK_RESERVED",
        description=f"Reservation {res_code} created for '{book['title']}'",
        actor_id=actor_id or user_id,
        actor_role=actor_role,
        entity_type="book",
        entity_id=book_id,
        ip_address=ip_address,
    )
    return True, f"Reserved '{book['title']}' successfully (Code: {res_code}, Position #{queue_pos})."


def update_reservation_status(
    reservation_id: int,
    new_status: str,
    actor_id: int,
    actor_role: str,
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Update reservation status (READY, FULFILLED, CANCELLED, EXPIRED)."""
    allowed = {"READY", "FULFILLED", "CANCELLED", "EXPIRED"}
    if new_status not in allowed:
        return False, "Invalid reservation status."

    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT * FROM reservations WHERE id = %s FOR UPDATE", (reservation_id,))
        res = cursor.fetchone()
        if not res:
            return False, "Reservation not found."
        if actor_role == "USER" and (res["user_id"] != actor_id or new_status != "CANCELLED"):
            return False, "Unauthorized reservation update."

        expires_at = datetime.now() + timedelta(days=2) if new_status == "READY" else res["expires_at"]
        cursor.execute(
            """
            UPDATE reservations
            SET status = %s, expires_at = %s, handled_by = %s
            WHERE id = %s
            """,
            (new_status, expires_at, actor_id, reservation_id),
        )
        cursor.execute("SELECT title FROM books WHERE id = %s", (res["book_id"],))
        book = cursor.fetchone()
        cursor.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (%s, %s, %s, 'RESERVATION')
            """,
            (
                res["user_id"],
                f"Reservation {new_status.title()}",
                f"Your reservation {res['reservation_code']} for '{book['title']}' is now {new_status}.",
            ),
        )

    log_activity(
        action="RESERVATION_UPDATED",
        description=f"Reservation {res['reservation_code']} -> {new_status}",
        actor_id=actor_id,
        actor_role=actor_role,
        entity_type="reservation",
        entity_id=reservation_id,
        ip_address=ip_address,
    )
    return True, f"Reservation {res['reservation_code']} marked as {new_status}."


def settle_fine_transaction(
    fine_id: int,
    action: str,
    actor_id: int,
    actor_role: str,
    notes: str = "",
    ip_address: str | None = None,
) -> tuple[bool, str]:
    """Mark a fine as PAID or WAIVED atomically."""
    if action not in {"PAID", "WAIVED"}:
        return False, "Invalid fine settlement action."

    with db_transaction() as (_conn, cursor):
        cursor.execute("SELECT * FROM fines WHERE id = %s FOR UPDATE", (fine_id,))
        fine = cursor.fetchone()
        if not fine:
            return False, "Fine record not found."
        if fine["status"] in {"PAID", "WAIVED"}:
            return False, "This fine has already been settled."

        paid_amt = fine["amount"] if action == "PAID" else 0.00
        cursor.execute(
            """
            UPDATE fines
            SET status = %s, paid_amount = %s, paid_at = NOW(), processed_by = %s, notes = COALESCE(NULLIF(%s, ''), notes)
            WHERE id = %s
            """,
            (action, paid_amt, actor_id, notes[:255], fine_id),
        )
        cursor.execute(
            """
            INSERT INTO notifications (user_id, title, message, category)
            VALUES (%s, %s, %s, 'FINE')
            """,
            (
                fine["user_id"],
                f"Fine {action.title()}",
                f"Fine #{fine_id} has been marked as {action}.",
            ),
        )

    log_activity(
        action=f"FINE_{action}",
        description=f"Fine #{fine_id} marked {action}",
        actor_id=actor_id,
        actor_role=actor_role,
        entity_type="fine",
        entity_id=fine_id,
        ip_address=ip_address,
    )
    return True, f"Fine #{fine_id} marked as {action}."
