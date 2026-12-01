from fastapi.testclient import TestClient

from app.main import api_app, app


def test_registration_preflight_allows_local_vite_origin(client):
    response = client.options(
        "/api/v1/auth/register",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"].lower()


def test_registration_response_has_cors_headers_for_local_vite_origin(client):
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": "http://localhost:5173"},
        json={
            "full_name": "CORS Test Citizen",
            "email": "cors-test@example.in",
            "phone": "+919876543219",
            "password": "secure-password-123",
        },
    )

    assert response.status_code == 201, response.text
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_loopback_alias_is_allowed_but_unlisted_origins_are_not(client):
    allowed = client.get("/health", headers={"Origin": "http://127.0.0.1:5173"})
    rejected = client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "access-control-allow-origin" not in rejected.headers


def test_unhandled_error_response_has_cors_headers():
    async def fail_for_cors_test():
        raise RuntimeError("intentional CORS middleware test error")

    api_app.add_api_route("/__test__/cors-error", fail_for_cors_test, methods=["GET"])
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            response = test_client.get(
                "/__test__/cors-error", headers={"Origin": "http://localhost:5173"}
            )
    finally:
        api_app.router.routes = [
            route for route in api_app.router.routes
            if getattr(route, "path", None) != "/__test__/cors-error"
        ]

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
