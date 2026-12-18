"""User/Member blueprint: dashboard, My Books, borrow/reserve/renew, wishlist, notifications, profile."""

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from models.book_model import get_featured_books, get_popular_books, get_recent_books
from models.settings_model import get_all_settings
from models.user_dashboard_model import (
    get_recommended_books_for_user,
    get_user_active_borrows,
    get_user_borrowing_history,
    get_user_dashboard_summary,
    get_user_fines,
    get_user_notifications,
    get_user_reservations,
    get_user_wishlist,
    mark_all_notifications_read,
    mark_notification_read,
    toggle_wishlist_item,
    update_user_profile,
)
from models.user_model import get_user_by_identifier, log_activity, update_user_password
from services.auth_service import login_required, roles_required, validate_password_strength
from services.library_service import (
    generate_due_date_reminders,
    issue_book_transaction,
    renew_borrow_transaction,
    reserve_book_transaction,
    sync_overdue_statuses,
    update_reservation_status,
)

user_bp = Blueprint("user", __name__, url_prefix="/user")


@user_bp.get("/dashboard")
@roles_required("USER")
def dashboard():
    sync_overdue_statuses()
    generate_due_date_reminders()
    settings = get_all_settings()
    default_limit = int(settings.get("max_borrow_limit", 5))
    summary = get_user_dashboard_summary(g.current_user["id"], default_limit=default_limit)
    active_borrows = get_user_active_borrows(g.current_user["id"])
    reservations = get_user_reservations(g.current_user["id"])
    recommended = get_recommended_books_for_user(g.current_user["id"], limit=4)
    popular = get_popular_books(limit=4)
    recent = get_recent_books(limit=4)

    return render_template(
        "user/dashboard.html",
        user=g.current_user,
        stats=summary,
        active_borrows=active_borrows,
        reservations=reservations[:4],
        recommended_books=recommended,
        popular_books=popular,
        recent_books=recent,
    )


@user_bp.get("/my-books")
@roles_required("USER")
def my_books():
    sync_overdue_statuses()
    active_borrows = get_user_active_borrows(g.current_user["id"])
    history = get_user_borrowing_history(g.current_user["id"])
    fines = get_user_fines(g.current_user["id"])
    return render_template(
        "user/my_books.html",
        user=g.current_user,
        active_borrows=active_borrows,
        history=history,
        fines=fines,
    )


@user_bp.post("/borrow/<int:book_id>")
@login_required
def borrow_book(book_id: int):
    """Borrow an available book atomically (ROW-LOCKED to prevent concurrent double-borrows)."""
    ok, msg = issue_book_transaction(
        user_id=g.current_user["id"],
        book_id=book_id,
        actor_id=g.current_user["id"],
        actor_role=g.current_user["role"],
        ip_address=request.remote_addr,
        pending_only=False,
        notes="Self-borrowed online",
    )
    flash(msg, "success" if ok else "danger")
    return redirect(request.referrer or url_for("public.book_details", book_id=book_id))


@user_bp.post("/reserve/<int:book_id>")
@login_required
def reserve_book(book_id: int):
    ok, msg = reserve_book_transaction(
        user_id=g.current_user["id"],
        book_id=book_id,
        actor_id=g.current_user["id"],
        actor_role=g.current_user["role"],
        ip_address=request.remote_addr,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(request.referrer or url_for("public.book_details", book_id=book_id))


@user_bp.post("/renew/<int:borrow_id>")
@roles_required("USER")
def renew_book(borrow_id: int):
    ok, msg = renew_borrow_transaction(
        borrow_id=borrow_id,
        user_id=g.current_user["id"],
        ip_address=request.remote_addr,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("user.my_books"))


@user_bp.get("/reservations")
@roles_required("USER")
def reservations():
    return render_template(
        "user/reservations.html",
        user=g.current_user,
        reservations_list=get_user_reservations(g.current_user["id"]),
    )


@user_bp.post("/reservations/<int:res_id>/cancel")
@roles_required("USER")
def cancel_reservation(res_id: int):
    ok, msg = update_reservation_status(
        reservation_id=res_id,
        new_status="CANCELLED",
        actor_id=g.current_user["id"],
        actor_role="USER",
        ip_address=request.remote_addr,
    )
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("user.reservations"))


@user_bp.get("/wishlist")
@roles_required("USER")
def wishlist():
    return render_template(
        "user/wishlist.html",
        user=g.current_user,
        wishlist_books=get_user_wishlist(g.current_user["id"]),
    )


@user_bp.post("/wishlist/toggle/<int:book_id>")
@login_required
def toggle_wishlist(book_id: int):
    _added, msg = toggle_wishlist_item(g.current_user["id"], book_id)
    flash(msg, "info")
    return redirect(request.referrer or url_for("user.wishlist"))


@user_bp.route("/notifications", methods=["GET", "POST"])
@login_required
def notifications():
    if request.method == "POST":
        action = request.form.get("action", "read_all")
        category = request.form.get("category", "").strip()
        if action == "read_one":
            mark_notification_read(int(request.form.get("notification_id", 0)), g.current_user["id"])
        else:
            mark_all_notifications_read(g.current_user["id"], category)
        return redirect(url_for("user.notifications", category=category))

    category = request.args.get("category", "").strip()
    return render_template(
        "user/notifications.html",
        user=g.current_user,
        notifications_list=get_user_notifications(g.current_user["id"], category),
        selected_category=category,
    )


@user_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        action = request.form.get("action", "update_profile")
        if action == "update_profile":
            ok, msg = update_user_profile(
                user_id=g.current_user["id"],
                full_name=request.form.get("full_name", ""),
                phone=request.form.get("phone", ""),
            )
            if ok:
                session["user_name"] = request.form.get("full_name", "").strip()
            flash(msg, "success" if ok else "danger")
        elif action == "change_password":
            current_pwd = request.form.get("current_password", "")
            new_pwd = request.form.get("new_password", "")
            confirm_pwd = request.form.get("confirm_password", "")
            db_user = get_user_by_identifier(g.current_user["email"])
            if not db_user or not check_password_hash(db_user["password_hash"], current_pwd):
                flash("Current password is incorrect.", "danger")
            elif validate_password_strength(new_pwd):
                flash(validate_password_strength(new_pwd), "danger")
            elif new_pwd != confirm_pwd:
                flash("New passwords do not match.", "danger")
            else:
                update_user_password(g.current_user["id"], generate_password_hash(new_pwd))
                log_activity("PASSWORD_CHANGED", "User changed password from profile", actor_id=g.current_user["id"], actor_role=g.current_user["role"], ip_address=request.remote_addr)
                flash("Password changed successfully.", "success")
                session.clear()
                return redirect(url_for("auth.login"))
        return redirect(url_for("user.profile"))

    return render_template(
        "user/profile.html",
        user=g.current_user,
        fines=get_user_fines(g.current_user["id"]),
    )
