from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    IntegrationError,
    NotFoundError,
    RateLimitError,
)


def test_app_error_defaults():
    err = AppError(message="boom")
    assert err.message == "boom"
    assert err.code == "app_error"
    assert err.status_code == 400


def test_not_found_error():
    assert NotFoundError().status_code == 404


def test_conflict_error():
    assert ConflictError().status_code == 409


def test_forbidden_error():
    assert ForbiddenError().status_code == 403


def test_rate_limit_error():
    assert RateLimitError().status_code == 429


def test_integration_error():
    assert IntegrationError().status_code == 502


def test_request_validation_error_is_serializable(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Tester",
            "email": "admin@getchatflow",
            "password": "Admin1234",
            "plan": "starter",
        },
    )
    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "request_validation_error"
