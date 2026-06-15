import pytest
from datetime import datetime, timedelta


def test_create_duty_schedule(client, auth_headers):
    response = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "张三",
            "user_email": "zhangsan@example.com",
            "user_phone": "13800138000",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-20T23:59:59",
            "team": "运维组",
            "description": "测试值班"
        },
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["user_name"] == "张三"
    assert data["team"] == "运维组"
    assert data["duty_type"] == "primary"


def test_check_conflicts_no_conflict(client, auth_headers):
    response = client.get(
        "/api/duty-schedules/check-conflicts",
        params={
            "user_name": "新人",
            "start_time": "2026-07-01T00:00:00",
            "end_time": "2026-07-05T23:59:59"
        },
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["has_conflict"] is False
    assert len(data["conflicts"]) == 0


def test_check_conflicts_has_conflict(client, auth_headers, test_duty_schedule):
    response = client.get(
        "/api/duty-schedules/check-conflicts",
        params={
            "user_name": "测试员",
            "start_time": "2026-06-17T00:00:00",
            "end_time": "2026-06-22T23:59:59"
        },
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["has_conflict"] is True
    assert len(data["conflicts"]) > 0


def test_create_with_conflict_reject_strategy(client, auth_headers, test_duty_schedule):
    response = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "测试员",
            "user_email": "test@example.com",
            "duty_type": "secondary",
            "start_time": "2026-06-17T00:00:00",
            "end_time": "2026-06-22T23:59:59",
            "team": "测试组"
        },
        params={"conflict_strategy": "reject"},
        headers=auth_headers
    )
    assert response.status_code == 409


def test_create_with_conflict_keep_newest(client, auth_headers, test_duty_schedule):
    response = client.post(
        "/api/duty-schedules/create-with-resolve",
        params={"conflict_strategy": "keep_newest"},
        json={
            "user_name": "测试员",
            "user_email": "test@example.com",
            "duty_type": "secondary",
            "start_time": "2026-06-17T00:00:00",
            "end_time": "2026-06-18T23:59:59",
            "team": "测试组"
        },
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert "conflict_resolution" in data
    assert data["conflict_resolution"]["can_create"] is True


def test_get_current_on_duty(client, auth_headers, test_duty_schedule):
    response = client.get(
        "/api/duty-schedules/current",
        params={"team": "测试组"},
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert any(item["user_name"] == "测试员" for item in data["items"])


def test_resolve_conflicts_preview(client, auth_headers, test_duty_schedule):
    response = client.post(
        "/api/duty-schedules/resolve-conflicts",
        params={"strategy": "reject"},
        json={
            "user_name": "测试员",
            "user_email": "test@example.com",
            "duty_type": "secondary",
            "start_time": "2026-06-17T00:00:00",
            "end_time": "2026-06-22T23:59:59",
            "team": "测试组"
        },
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["can_create"] is False
    assert len(data["conflicts"]) > 0
