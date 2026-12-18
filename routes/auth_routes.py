"""Authentication routes: register, login, logout, and password reset."""

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from configuration.extensions import limiter
from models.user_model import log_activity
from services.auth_service import (
    authenticate_user,
    complete_password_reset,
    get_dashboard_endpoint,
    is_safe_redirect_url,
    register_member,
    request_password_reset,
    verify_reset_token,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("15 per minute", methods=["POST"])
def login():
    """Authenticate an existing user and redirect to their role dashboard."""
    if getattr(g, "current_user", None):
        return redirect(url_for(get_dashboard_endpoint(g.current_user["role"])))

    if request.method == "POST":
        identifier = request.form.get("identifier", "")
        password = request.form.get("password", "")
        remember_me = request.form.get("remember_me") == "1"
        next_url = request.form.get("next", "")

        ok, message, user = authenticate_user(
            identifier=identifier,
            password=password,
            ip_address=request.remote_addr,
        )
        if not ok or not user:
            flash(message, "danger")
            return render_template("auth/login.html", identifier=identifier, next_url=next_url), 401

        # Regenerate session state on login to prevent session fixation
        session.clear()
        session["user_id"] = user["id"]
        session["user_role"] = user["role"]
        session["user_name"] = user["full_name"]
        session["password_revision"] = int(user["password_revision"])
        session.permanent = remember_me

        flash(message, "success")
        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for(get_dashboard_endpoint(user["role"])))

    next_url = request.args.get("next", "")
    return render_template("auth/login.html", next_url=next_url)


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def register():
    """Publicly register a regular USER member account."""
    if getattr(g, "current_user", None):
        return redirect(url_for(get_dashboard_endpoint(g.current_user["role"])))

    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        email = request.form.get("email", "")
        phone = request.form.get("phone", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        ok, message, _user = register_member(
            full_name=full_name,
            email=email,
            phone=phone,
            password=password,
            confirm_password=confirm_password,
            ip_address=request.remote_addr,
        )
        if not ok:
            flash(message, "danger")
            return (
                render_template(
                    "auth/register.html",
                    full_name=full_name,
                    email=email,
                    phone=phone,
                ),
                400,
            )

        flash(message, "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html")


@auth_bp.post("/logout")
def logout():
    """Terminate the authenticated user's session securely."""
    user = getattr(g, "current_user", None)
    if user:
        log_activity(
            action="USER_LOGOUT",
            description=f"{user['role']} logged out: {user['email']}",
            actor_id=user["id"],
            actor_role=user["role"],
            ip_address=request.remote_addr,
        )
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    """Generate a time-limited password reset token."""
    dev_reset_url = None
    if request.method == "POST":
        email = request.form.get("email", "")
        raw_token = request_password_reset(email=email, ip_address=request.remote_addr)

        if raw_token and (current_app.config.get("DEBUG") or current_app.config.get("TESTING")):
            dev_reset_url = url_for("auth.reset_password", token=raw_token, _external=True)

        flash(
            "If an active account exists for that email, password reset instructions have been generated.",
            "info",
        )
        return render_template("auth/forgot_password.html", dev_reset_url=dev_reset_url)

    return render_template("auth/forgot_password.html", dev_reset_url=dev_reset_url)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    """Verify token and allow the user to set a new password."""
    record = verify_reset_token(token)
    if not record:
        flash("That password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":
        new_password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        ok, message = complete_password_reset(
            raw_token=token,
            new_password=new_password,
            confirm_password=confirm_password,
            ip_address=request.remote_addr,
        )
        if not ok:
            flash(message, "danger")
            return render_template("auth/reset_password.html", token=token), 400

        flash(message, "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", token=token)
