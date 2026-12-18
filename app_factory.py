"""Flask application factory for LibraSpace."""

import os
import secrets
from flask import Flask, flash, g, jsonify, redirect, render_template, request, url_for

from configuration import get_config
from configuration.config import ProductionConfig
from configuration.extensions import csrf, limiter
from models.settings_model import get_all_settings
from models.user_dashboard_model import get_user_dashboard_summary
from routes.admin_routes import admin_bp
from routes.auth_routes import auth_bp
from routes.public_routes import public_bp
from routes.staff_routes import staff_bp
from routes.user_routes import user_bp
from services.auth_service import load_current_user


def create_app(env_name: str | None = None) -> Flask:
    """Create and configure the LibraSpace Flask application."""
    base_dir = os.path.abspath(os.path.dirname(__file__))
    app = Flask(
        __name__,
        template_folder=os.path.join(base_dir, "templates"),
        static_folder=os.path.join(base_dir, "static"),
    )

    config_cls = get_config(env_name)
    app.config.from_object(config_cls)

    if isinstance(config_cls, type) and issubclass(config_cls, ProductionConfig):
        if app.config["RATELIMIT_STORAGE_URI"] == "memory://":
            raise RuntimeError(
                "Production requires a shared RATELIMIT_STORAGE_URI; configure Redis or another shared backend."
            )

    if app.config.get("ENV") == "production" or not app.config.get("DEBUG"):
        secret = app.config.get("SECRET_KEY", "")
        if (
            not secret
            or len(secret) < 32
            or secret == "dev-only-change-before-production-key"
            or secret.startswith("replace-with-")
        ):
            if not app.config.get("TESTING"):
                raise RuntimeError(
                    "SECRET_KEY must be set to a random value of at least 32 characters in production."
                )

    csrf.init_app(app)
    limiter.init_app(app)

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(user_bp)

    @app.before_request
    def sync_logged_in_user():
        g.csp_nonce = secrets.token_urlsafe(16)
        load_current_user()

    @app.context_processor
    def inject_global_context():
        context = {"site_settings": get_all_settings()}
        user = getattr(g, "current_user", None)
        if user and user["role"] == "USER":
            summary = get_user_dashboard_summary(user["id"])
            context["unread_notification_count"] = int(summary.get("unread_notifications", 0))
        else:
            context["unread_notification_count"] = 0
        return context

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.config.get("ENV") == "production" or not app.config.get("DEBUG"):
            nonce = getattr(g, "csp_nonce", None)
            if nonce is None:
                nonce = secrets.token_urlsafe(16)
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; "
                f"script-src 'self' 'nonce-{nonce}' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
                "style-src 'self' https://fonts.googleapis.com https://cdnjs.cloudflare.com 'unsafe-inline'; "
                "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; "
                "img-src 'self' data: https:; "
                "connect-src 'self'",
            )
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    @app.errorhandler(403)
    def forbidden_error(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found_error(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(429)
    def rate_limit_error(_error):
        flash("Too many attempts. Please wait a minute and try again.", "danger")
        if request.path.startswith("/login"):
            return redirect(url_for("auth.login"))
        return render_template("errors/403.html"), 429

    @app.errorhandler(500)
    def internal_error(_error):
        return render_template("errors/500.html"), 500

    @app.get("/health")
    def health_check():
        return jsonify(
            {
                "status": "ok",
                "app": app.config["APP_NAME"],
                "tagline": app.config["APP_TAGLINE"],
            }
        )

    return app
