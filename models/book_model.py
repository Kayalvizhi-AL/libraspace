"""Book and category data access queries backed by MySQL."""

from typing import Any
from database import query_all, query_one


def get_categories_with_counts() -> list[dict[str, Any]]:
    """Return active categories along with active book counts."""
    return query_all(
        """
        SELECT c.id, c.name, c.slug, c.description, c.icon,
               COUNT(b.id) AS book_count
        FROM categories c
        LEFT JOIN books b ON b.category_id = c.id AND b.is_active = TRUE
        WHERE c.is_active = TRUE
        GROUP BY c.id, c.name, c.slug, c.description, c.icon
        ORDER BY c.name ASC
        """
    )


def get_featured_books(limit: int = 4) -> list[dict[str, Any]]:
    """Return featured active books."""
    return query_all(
        """
        SELECT b.*, c.name AS category_name, c.slug AS category_slug
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE b.is_active = TRUE AND b.is_featured = TRUE
        ORDER BY b.created_at DESC, b.id DESC
        LIMIT %s
        """,
        (limit,),
    )


def get_popular_books(limit: int = 4) -> list[dict[str, Any]]:
    """Return popular books ordered by total borrows then availability."""
    return query_all(
        """
        SELECT b.*, c.name AS category_name, c.slug AS category_slug,
               COUNT(br.id) AS borrow_count
        FROM books b
        JOIN categories c ON c.id = b.category_id
        LEFT JOIN borrow_records br ON br.book_id = b.id
        WHERE b.is_active = TRUE
        GROUP BY b.id, c.name, c.slug
        ORDER BY borrow_count DESC, b.is_featured DESC, b.id ASC
        LIMIT %s
        """,
        (limit,),
    )


def get_recent_books(limit: int = 4) -> list[dict[str, Any]]:
    """Return most recently added active books."""
    return query_all(
        """
        SELECT b.*, c.name AS category_name, c.slug AS category_slug
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE b.is_active = TRUE
        ORDER BY b.created_at DESC, b.id DESC
        LIMIT %s
        """,
        (limit,),
    )


def get_public_library_stats() -> dict[str, int]:
    """Return public high-level collection statistics."""
    row = query_one(
        """
        SELECT
            COUNT(*) AS total_titles,
            COALESCE(SUM(total_quantity), 0) AS total_copies,
            (SELECT COUNT(*) FROM categories WHERE is_active = TRUE) AS total_categories
        FROM books
        WHERE is_active = TRUE
        """
    )
    return row or {"total_titles": 0, "total_copies": 0, "total_categories": 0}


def search_catalogue(
    q: str = "",
    category_slug: str = "",
    availability: str = "",
    sort: str = "newest",
    page: int = 1,
    per_page: int = 12,
) -> tuple[list[dict[str, Any]], int]:
    """Search and paginate books with category, availability, and sorting filters."""
    where_clauses = ["b.is_active = TRUE"]
    params: list[Any] = []

    if q.strip():
        like = f"%{q.strip()}%"
        where_clauses.append("(b.title LIKE %s OR b.author LIKE %s OR b.isbn LIKE %s OR b.barcode LIKE %s)")
        params.extend([like, like, like, like])

    if category_slug.strip():
        where_clauses.append("c.slug = %s")
        params.append(category_slug.strip())

    if availability == "available":
        where_clauses.append("b.available_quantity > 0")
    elif availability == "unavailable":
        where_clauses.append("b.available_quantity = 0")

    where_sql = " AND ".join(where_clauses)

    sort_map = {
        "newest": "b.created_at DESC, b.id DESC",
        "title_asc": "b.title ASC",
        "author_asc": "b.author ASC",
        "available_desc": "b.available_quantity DESC, b.title ASC",
        "popular": "b.is_featured DESC, b.id ASC",
    }
    order_sql = sort_map.get(sort, sort_map["newest"])

    count_row = query_one(
        f"""
        SELECT COUNT(*) AS total
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE {where_sql}
        """,
        tuple(params),
    )
    total = int(count_row["total"]) if count_row else 0

    offset = max(0, (page - 1) * per_page)
    rows = query_all(
        f"""
        SELECT b.*, c.name AS category_name, c.slug AS category_slug
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT %s OFFSET %s
        """,
        tuple(params + [per_page, offset]),
    )
    return rows, total


def get_book_by_id(book_id: int) -> dict[str, Any] | None:
    """Return full details for a single active book."""
    return query_one(
        """
        SELECT b.*, c.name AS category_name, c.slug AS category_slug
        FROM books b
        JOIN categories c ON c.id = b.category_id
        WHERE b.id = %s AND b.is_active = TRUE
        """,
        (book_id,),
    )
