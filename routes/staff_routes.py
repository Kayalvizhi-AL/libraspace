"""Staff blueprint: circulation desk operations, barcode/ISBN lookup, reservations, and fines."""

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from models.admin_model import get_reservations_admin
from models.settings_model import get_all_settings
from models.staff_model import (
    get_active_checked_out,
    get_active_members_for_desk,
    get_circulation_history,
    get_overdue_books_with_preview,
    get_pending_borrow_requests,
    get_staff_daily_overview,
    get_staff_fines_list,
    lookup_book_by_code,
    search_books_staff,
)
from services.auth_service import register_member, roles_required
from services.library_service import (
    approve_pending_borrow,
    issue_book_transaction,
    return_book_transaction,
    settle_fine_transaction,
    sync_overdue_statuses,
    update_reservation_status,
)

staff_bp = Blueprint("staff", __name__, url_prefix="/staff")


@staff_bp.get("/dashboard")
@roles_required("STAFF", "ADMIN")
def dashboard():
    sync_overdue_statuses()
    overview = get_staff_daily_overview()
    pending = get_pending_borrow_requests()
    return render_template(
        "staff/dashboard.html",
        user=g.current_user,
        stats=overview,
        pending_requests=pending[:5],
    )


@staff_bp.route("/issue", methods=["GET", "POST"])
@roles_required("STAFF", "ADMIN")
def issue():
    if request.method == "POST":
        action = request.form.get("action", "issue")
        if action == "approve":
            ok, msg = approve_pending_borrow(
                borrow_id=int(request.form.get("borrow_id", 0)),
                actor_id=g.current_user["id"],
                actor_role=g.current_user["role"],
                ip_address=request.remote_addr,
            )
        else:
            book_id = request.form.get("book_id", type=int)
            scan_code = request.form.get("scan_code", "").strip()
            if not book_id and scan_code:
                matched = lookup_book_by_code(scan_code)
                if matched:
                    book_id = matched["id"]
            if not book_id:
                flash("Please select a book or enter a valid ISBN / Barcode.", "danger")
                return redirect(url_for("staff.issue"))

            ok, msg = issue_book_transaction(
                user_id=int(request.form.get("user_id", 0)),
                book_id=book_id,
                actor_id=g.current_user["id"],
                actor_role=g.current_user["role"],
                ip_address=request.remote_addr,
                pending_only=False,
                notes=request.form.get("notes", ""),
            )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("staff.issue"))

    return render_template(
        "staff/issue.html",
        user=g.current_user,
        members=[m for m in get_active_members_for_desk() if m["is_active"]],
        books=[b for b in search_books_staff() if b["available_quantity"] > 0],
        pending_requests=get_pending_borrow_requests(),
    )


@staff_bp.route("/return", methods=["GET", "POST"])
@roles_required("STAFF", "ADMIN")
def return_book():
    sync_overdue_statuses()
    if request.method == "POST":
        ok, msg = return_book_transaction(
            borrow_id=int(request.form.get("borrow_id", 0)),
            received_by=g.current_user["id"],
            actor_role=g.current_user["role"],
            book_condition=request.form.get("book_condition", "GOOD"),
            remarks=request.form.get("remarks", ""),
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("staff.return_book"))

    q = request.args.get("q", "").strip()
    return render_template(
        "staff/return.html",
        user=g.current_user,
        active_loans=get_active_checked_out(q=q),
        q=q,
    )


@staff_bp.get("/books")
@roles_required("STAFF", "ADMIN")
def books():
    q = request.args.get("q", "").strip()
    return render_template(
        "staff/books.html",
        user=g.current_user,
        books=search_books_staff(q=q),
        q=q,
    )


@staff_bp.route("/reservations", methods=["GET", "POST"])
@roles_required("STAFF", "ADMIN")
def reservations():
    if request.method == "POST":
        ok, msg = update_reservation_status(
            reservation_id=int(request.form.get("reservation_id", 0)),
            new_status=request.form.get("status", ""),
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("staff.reservations"))

    return render_template(
        "staff/reservations.html",
        user=g.current_user,
        reservations_list=get_reservations_admin(),
    )


@staff_bp.route("/members", methods=["GET", "POST"])
@roles_required("STAFF", "ADMIN")
def members():
    if request.method == "POST":
        # Staff can only register regular USER accounts (never STAFF or ADMIN)
        ok, msg, _member = register_member(
            full_name=request.form.get("full_name", ""),
            email=request.form.get("email", ""),
            phone=request.form.get("phone", ""),
            password=request.form.get("password", ""),
            confirm_password=request.form.get("confirm_password", ""),
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("staff.members"))

    q = request.args.get("q", "").strip()
    return render_template(
        "staff/members.html",
        user=g.current_user,
        members_list=get_active_members_for_desk(q=q),
        q=q,
    )


@staff_bp.route("/fines", methods=["GET", "POST"])
@roles_required("STAFF", "ADMIN")
def fines():
    sync_overdue_statuses()
    if request.method == "POST":
        # Staff are permitted to collect payment ('PAID'); waiving fines remains Admin-only
        ok, msg = settle_fine_transaction(
            fine_id=int(request.form.get("fine_id", 0)),
            action="PAID",
            actor_id=g.current_user["id"],
            actor_role=g.current_user["role"],
            notes=request.form.get("notes", "Collected at circulation desk"),
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("staff.fines"))

    settings = get_all_settings()
    fine_per_day = float(settings.get("fine_per_day", 5.0))
    return render_template(
        "staff/fines.html",
        user=g.current_user,
        overdue_list=get_overdue_books_with_preview(fine_per_day),
        fines_list=get_staff_fines_list(),
        fine_per_day=fine_per_day,
    )


@staff_bp.get("/history")
@roles_required("STAFF", "ADMIN")
def history():
    return render_template(
        "staff/history.html",
        user=g.current_user,
        history_list=get_circulation_history(),
    )


@staff_bp.get("/api/lookup")
@roles_required("STAFF", "ADMIN")
def api_lookup_code():
    """AJAX barcode or ISBN scanner lookup endpoint."""
    code = request.args.get("code", "").strip()
    book = lookup_book_by_code(code)
    if not book:
        return jsonify({"found": False, "message": "No active book matched that ISBN or Barcode."}), 404
    return jsonify(
        {
            "found": True,
            "id": book["id"],
            "title": book["title"],
            "author": book["author"],
            "isbn": book["isbn"],
            "barcode": book["barcode"],
            "available_quantity": book["available_quantity"],
            "total_quantity": book["total_quantity"],
            "shelf_location": book["shelf_location"],
        }
    )
