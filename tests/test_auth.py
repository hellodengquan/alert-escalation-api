import pytest
from app.config import settings


def test_login_success(client):
    response = client.post(
        "/api/auth/login",
        data={"username": settings.admin_username, "password": settings.admin_password}
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["role"] == "admin"
    assert data["username"] == settings.admin_username
    assert data["expires_in"] > 0


def test_login_failure_wrong_password(client):
    response = client.post(
        "/api/auth/login",
        data={"username": settings.admin_username, "password": "wrong_password"}
    )
    assert response.status_code == 401


def test_login_json_success(client):
    response = client.post(
        "/api/auth/login-json",
        json={"username": settings.admin_username, "password": settings.admin_password}
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_get_current_user(client, auth_headers):
    response = client.get("/api/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == settings.admin_username
    assert data["role"] == "admin"


def test_access_without_auth(client):
    response = client.get("/api/duty-schedules")
    assert response.status_code == 401


def test_access_with_invalid_token(client):
    headers = {"Authorization": "Bearer invalid_token"}
    response = client.get("/api/duty-schedules", headers=headers)
    assert response.status_code == 401


def test_viewer_role_can_read(client, auth_headers):
    response = client.get("/api/duty-schedules", headers=auth_headers)
    assert response.status_code == 200


def test_admin_can_delete(client, auth_headers, test_duty_schedule):
    schedule_id = test_duty_schedule["id"]
    response = client.delete(
        f"/api/duty-schedules/{schedule_id}",
        headers=auth_headers
    )
    assert response.status_code == 200
