"""Phase 3 tests: Public landing page, catalogue search/filter, book details, and auth views."""

from app_factory import create_app


def test_public_pages_render_with_real_db_data():
    app = create_app("testing")
    app.config["DB_NAME"] = "libraspace_db"
    client = app.test_client()

    # Landing Page
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Every Book Opens a New World." in html
    assert "Clean Code" in html

    # Catalogue Search & Filter
    res_cat = client.get("/books?q=Clean")
    assert res_cat.status_code == 200
    assert "Clean Code" in res_cat.get_data(as_text=True)

    # Book Details
    res_detail = client.get("/books/1")
    assert res_detail.status_code == 200
    detail_html = res_detail.get_data(as_text=True)
    assert "9780132350884" in detail_html or "Clean Code" in detail_html

    # Auth Pages (GET)
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/forgot-password").status_code == 200

    # Custom 404
    assert client.get("/books/999999").status_code == 404
