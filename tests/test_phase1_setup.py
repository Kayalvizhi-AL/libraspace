"""Phase 1 smoke tests: configuration and Flask app factory."""

from app_factory import create_app


def test_app_boots_and_health_endpoint_works():
    app = create_app("testing")
    client = app.test_client()
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["status"] == "ok"
    assert payload["app"] == "LibraSpace"
