"""Admin blueprint: complete library management, analytics, exports, settings, and logs."""

from flask import Blueprint, flash, g, redirect, render_template, request, send_file, url_for

from models.admin_model import (
    create_announcement,
    create_book,
    create_staff_account,
    get_activity_logs,
    get_all_books_admin,
    get_all_categories_admin,
    get_all_staff,
    get_all_users_admin,
    get_announcements_admin,
    get_admin_overview_stats,
    get_borrow_records_admin,
    get_category_distribution,
    get_fines_admin,
    get_monthly_borrowing_analytics,
    get_most_borrowed_books,
    get_reservations_admin,
    get_return_records_admin,
    save_category,
    toggle_book_status,
    toggle_category_status,
    toggle_user_active,
    update_book,
    update_library_settings,
)
from models.settings_model import get_all_settings
from services.auth_service import roles_required
from services.export_service import generate_excel_report, generate_pdf_report
from services.library_service import (
    approve_pending_borrow,
    issue_book_transaction,
    return_book_transaction,
    settle_fine_transaction,
    sync_overdue_statuses,
    update_reservation_status,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.get("/dashboard")
@roles_required("ADMIN")
def dashboard():
    sync_overdue_statuses()
    stats = get_admin_overview_stats()
    monthly = get_monthly_borrowing_analytics(months=6)
    most_borrowed = get_most_borrowed_books(limit=5)
    recent_logs = get_activity_logs(limit=6)

    return render_template(
        "admin/dashboard.html",
        user=g.current_user,
        stats=stats,
        monthly=monthly,
        most_borrowed=most_borrowed,
        recent_logs=recent_logs,
    )


@admin_bp.route("/books", methods=["GET", "POST"])
@roles_required("ADMIN")
def books():
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "create":
            ok, msg = create_book(request.form.to_dict(), g.current_user["id"], request.remote_addr)
            flash(msg, "success" if ok else "danger")
        elif action == "update":
            book_id = int(request.form.get("book_id", 0))
            ok, msg = update_book(book_id, request.form.to_dict(), g.current_user["id"], request.remote_addr)
            flash(msg, "success" if ok else "danger")
        elif action == "toggle":
            book_id = int(request.form.get("book_id", 0))
            ok, msg = toggle_book_status(book_id, g.current_user["id"], request.remote_addr)
            flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.books"))

    q = request.args.get("q", "").strip()
    cat_id = request.args.get("category_id", type=int)
    book_list = get_all_books_admin(q=q, category_id=cat_id)
    categories = get_all_categories_admin()
    return render_template(
        "admin/books.html",
        user=g.current_user,
        books=book_list,
        categories=categories,
        q=q,
        selected_cat_id=cat_id,
    )


@admin_bp.route("/categories", methods=["GET", "POST"])
@roles_required("ADMIN")
def categories():
    if request.method == "POST":
        action = request.form.get("action", "save")
        if action == "toggle":
            cat_id = int(request.form.get("category_id", 0))
            ok, msg = toggle_category_status(cat_id, g.current_user["id"], request.remote_addr)
        else:
            cat_id = request.form.get("category_id", type=int)
            ok, msg = save_category(
                name=request.form.get("name", ""),
                description=request.form.get("description", ""),
                icon=request.form.get("icon", "fa-book"),
                actor_id=g.current_user["id"],
                cat_id=cat_id,
                ip_address=request.remote_addr,
            )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.categories"))

    return render_template(
        "admin/categories.html",
        user=g.current_user,
        categories=get_all_categories_admin(),
    )


@admin_bp.route("/staff", methods=["GET", "POST"])
@roles_required("ADMIN")
def staff():
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "create":
            ok, msg = create_staff_account(
                full_name=request.form.get("full_name", ""),
                email=request.form.get("email", ""),
                phone=request.form.get("phone", ""),
                password=request.form.get("password", ""),
                department=request.form.get("department", "Circulation"),
                designation=request.form.get("designation", "Library Staff"),
                actor_id=g.current_user["id"],
                ip_address=request.remote_addr,
            )
            flash(msg, "success" if ok else "danger")
        elif action == "toggle":
            uid = int(request.form.get("user_id", 0))
            ok, msg = toggle_user_active(uid, g.current_user["id"], request.remote_addr)
            flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.staff"))

    return render_template("admin/staff.html", user=g.current_user, staff_list=get_all_staff())


@admin_bp.route("/users", methods=["GET", "POST"])
@roles_required("ADMIN")
def users():
    if request.method == "POST":
        uid = int(request.form.get("user_id", 0))
        ok, msg = toggle_user_active(uid, g.current_user["id"], request.remote_addr)
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.users"))

    q = request.args.get("q", "").strip()
    return render_template("admin/users.html", user=g.current_user, users_list=get_all_users_admin(q=q), q=q)


@admin_bp.route("/borrows", methods=["GET", "POST"])
@roles_required("ADMIN")
def borrows():
    sync_overdue_statuses()
    if request.method == "POST":
        action = request.form.get("action", "issue")
        if action == "issue":
            ok, msg = issue_book_transaction(
                user_id=int(request.form.get("user_id", 0)),
                book_id=int(request.form.get("book_id", 0)),
                actor_id=g.current_user["id"],
                actor_role="ADMIN",
                ip_address=request.remote_addr,
                pending_only=False,
                notes=request.form.get("notes", ""),
            )
        elif action == "approve":
            ok, msg = approve_pending_borrow(
                borrow_id=int(request.form.get("borrow_id", 0)),
                actor_id=g.current_user["id"],
                actor_role="ADMIN",
                ip_address=request.remote_addr,
            )
        else:
            ok, msg = False, "Unsupported action."
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.borrows"))

    status_filter = request.args.get("status", "").strip()
    return render_template(
        "admin/borrows.html",
        user=g.current_user,
        borrows_list=get_borrow_records_admin(status_filter=status_filter),
        members=get_all_users_admin(),
        books=get_all_books_admin(),
        status_filter=status_filter,
    )


@admin_bp.route("/returns", methods=["GET", "POST"])
@roles_required("ADMIN")
def returns():
    sync_overdue_statuses()
    if request.method == "POST":
        ok, msg = return_book_transaction(
            borrow_id=int(request.form.get("borrow_id", 0)),
            received_by=g.current_user["id"],
            actor_role="ADMIN",
            book_condition=request.form.get("book_condition", "GOOD"),
            remarks=request.form.get("remarks", ""),
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.returns"))

    active_borrows = get_borrow_records_admin("BORROWED") + get_borrow_records_admin("OVERDUE")
    return render_template(
        "admin/returns.html",
        user=g.current_user,
        active_borrows=active_borrows,
        return_history=get_return_records_admin(),
    )


@admin_bp.route("/fines", methods=["GET", "POST"])
@roles_required("ADMIN")
def fines():
    if request.method == "POST":
        ok, msg = settle_fine_transaction(
            fine_id=int(request.form.get("fine_id", 0)),
            action=request.form.get("action", "PAID"),
            actor_id=g.current_user["id"],
            actor_role="ADMIN",
            notes=request.form.get("notes", ""),
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.fines"))

    status_filter = request.args.get("status", "").strip()
    return render_template(
        "admin/fines.html",
        user=g.current_user,
        fines_list=get_fines_admin(status_filter=status_filter),
        status_filter=status_filter,
    )


@admin_bp.route("/reservations", methods=["GET", "POST"])
@roles_required("ADMIN")
def reservations():
    if request.method == "POST":
        ok, msg = update_reservation_status(
            reservation_id=int(request.form.get("reservation_id", 0)),
            new_status=request.form.get("status", ""),
            actor_id=g.current_user["id"],
            actor_role="ADMIN",
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.reservations"))

    return render_template(
        "admin/reservations.html",
        user=g.current_user,
        reservations_list=get_reservations_admin(),
    )


@admin_bp.get("/reports")
@roles_required("ADMIN")
def reports():
    stats = get_admin_overview_stats()
    monthly = get_monthly_borrowing_analytics(months=12)
    most_borrowed = get_most_borrowed_books(limit=10)
    category_stats = get_category_distribution()
    return render_template(
        "admin/reports.html",
        user=g.current_user,
        stats=stats,
        monthly=monthly,
        most_borrowed=most_borrowed,
        category_stats=category_stats,
    )


@admin_bp.get("/reports/export/<fmt>")
@roles_required("ADMIN")
def export_report(fmt: str):
    report_type = request.args.get("type", "borrows")
    if report_type == "books":
        title = "Library Books Inventory"
        headers = ["ID", "Title", "Author", "ISBN", "Category", "Total", "Available", "Status"]
        data = [
            [b["id"], b["title"], b["author"], b["isbn"], b["category_name"], b["total_quantity"], b["available_quantity"], "Active" if b["is_active"] else "Inactive"]
            for b in get_all_books_admin()
        ]
    elif report_type == "fines":
        title = "Fines Summary Report"
        headers = ["ID", "Member", "Borrow Code", "Book", "Amount", "Paid", "Reason", "Status"]
        data = [
            [f["id"], f["user_name"], f["borrow_code"], f["book_title"], f["amount"], f["paid_amount"], f["reason"], f["status"]]
            for f in get_fines_admin()
        ]
    else:
        title = "Borrowing Transactions Report"
        headers = ["Code", "Member", "Book Title", "Status", "Issue Date", "Due Date", "Return Date"]
        data = [
            [r["borrow_code"], r["user_name"], r["book_title"], r["status"], r["issue_date"], r["due_date"], r["return_date"]]
            for r in get_borrow_records_admin()
        ]

    if fmt == "excel":
        stream = generate_excel_report(title, headers, data)
        return send_file(
            stream,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"libraspace_{report_type}.xlsx",
        )
    if fmt == "pdf":
        stream = generate_pdf_report(title, headers, data)
        return send_file(
            stream,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"libraspace_{report_type}.pdf",
        )
    flash("Unsupported export format.", "danger")
    return redirect(url_for("admin.reports"))


@admin_bp.route("/announcements", methods=["GET", "POST"])
@roles_required("ADMIN")
def announcements():
    if request.method == "POST":
        ok, msg = create_announcement(
            title=request.form.get("title", ""),
            content=request.form.get("content", ""),
            audience=request.form.get("audience", "ALL"),
            actor_id=g.current_user["id"],
            ip_address=request.remote_addr,
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.announcements"))

    return render_template(
        "admin/announcements.html",
        user=g.current_user,
        announcements_list=get_announcements_admin(),
    )


@admin_bp.route("/settings", methods=["GET", "POST"])
@roles_required("ADMIN")
def settings():
    if request.method == "POST":
        keys = [
            "library_name",
            "library_tagline",
            "max_borrow_limit",
            "loan_days",
            "max_renewals",
            "fine_per_day",
            "currency_symbol",
            "contact_email",
            "contact_phone",
            "library_address",
        ]
        updates = {k: request.form.get(k, "") for k in keys if k in request.form}
        ok, msg = update_library_settings(updates, g.current_user["id"], request.remote_addr)
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("admin.settings"))

    return render_template("admin/settings.html", user=g.current_user, settings=get_all_settings())


@admin_bp.get("/logs")
@roles_required("ADMIN")
def logs():
    role_filter = request.args.get("role", "").strip()
    return render_template(
        "admin/logs.html",
        user=g.current_user,
        logs_list=get_activity_logs(role_filter=role_filter),
        role_filter=role_filter,
    )
