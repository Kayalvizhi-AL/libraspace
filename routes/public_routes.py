"""Public web routes for landing page, book catalogue, and book details."""

import math
from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, url_for

from database import query_all

from models.book_model import (
    get_book_by_id,
    get_categories_with_counts,
    get_featured_books,
    get_popular_books,
    get_public_library_stats,
    get_recent_books,
    search_catalogue,
)
from models.user_dashboard_model import is_book_in_wishlist
from services.auth_service import get_dashboard_endpoint

public_bp = Blueprint("public", __name__)


@public_bp.get("/")
def landing():
    """Render the public LibraSpace landing page backed by MySQL data."""
    categories = get_categories_with_counts()
    featured_books = get_featured_books(limit=4)
    popular_books = get_popular_books(limit=4)
    recent_books = get_recent_books(limit=4)
    library_stats = get_public_library_stats()

    return render_template(
        "public/landing.html",
        categories=categories,
        featured_books=featured_books,
        popular_books=popular_books,
        recent_books=recent_books,
        library_stats=library_stats,
    )


@public_bp.get("/books")
def catalogue():
    """Render the searchable, filterable, paginated public book catalogue."""
    q = request.args.get("q", "").strip()
    category_slug = request.args.get("category", "").strip()
    availability = request.args.get("availability", "").strip()
    sort = request.args.get("sort", "newest").strip()
    page = max(1, request.args.get("page", 1, type=int) or 1)
    per_page = 9

    categories = get_categories_with_counts()
    total_all_books = sum(int(c["book_count"]) for c in categories)

    books, total_count = search_catalogue(
        q=q,
        category_slug=category_slug,
        availability=availability,
        sort=sort,
        page=page,
        per_page=per_page,
    )
    total_pages = max(1, math.ceil(total_count / per_page))

    return render_template(
        "public/catalogue.html",
        books=books,
        categories=categories,
        total_all_books=total_all_books,
        total_count=total_count,
        q=q,
        selected_category=category_slug,
        availability=availability,
        sort=sort,
        page=page,
        total_pages=total_pages,
    )


@public_bp.get("/books/<int:book_id>")
def book_details(book_id: int):
    """Render full details for a single book."""
    book = get_book_by_id(book_id)
    if not book:
        abort(404)
    in_wishlist = False
    if getattr(g, "current_user", None):
        in_wishlist = is_book_in_wishlist(g.current_user["id"], book_id)
    return render_template("public/book_details.html", book=book, in_wishlist=in_wishlist)


@public_bp.get("/api/search-suggestions")
def search_suggestions():
    """Return top matching book suggestions for live search autocomplete."""
    q = request.args.get("q", "").strip()
    if len(q) < 2:
        return jsonify({"suggestions": []})
    like = f"%{q}%"
    rows = query_all(
        """
        SELECT id, title, author, isbn, available_quantity
        FROM books
        WHERE is_active = TRUE
          AND (title LIKE %s OR author LIKE %s OR isbn LIKE %s OR barcode LIKE %s)
        ORDER BY is_featured DESC, available_quantity DESC, title ASC
        LIMIT 6
        """,
        (like, like, like, like),
    )
    return jsonify({"suggestions": rows})


@public_bp.get("/dashboard")
def dashboard_redirect():
    """Redirect authenticated users to their assigned role dashboard."""
    user = getattr(g, "current_user", None)
    if not user:
        return redirect(url_for("auth.login"))
    return redirect(url_for(get_dashboard_endpoint(user["role"])))
