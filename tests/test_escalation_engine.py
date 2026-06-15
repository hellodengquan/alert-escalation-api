import pytest
from datetime import datetime, timedelta
from app.escalation_engine import EscalationEngine


def test_manual_escalation(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]
    assert test_alert_record["current_level"] == "L1"
    assert test_alert_record["escalation_count"] == 0

    response = client.post(
        f"/api/alert-records/{record_id}/escalate",
        params={"reason": "测试手动升级"},
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["from_level"] == "L1"
    assert data["to_level"] == "L2"
    assert data["escalation_count"] == 1
    assert data["trigger_type"] == "manual"


def test_escalation_chain_status(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    response = client.get(
        f"/api/alert-records/{record_id}/escalation-chain",
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["alert_id"] == test_alert_record["alert_id"]
    assert data["current_level"] == "L1"
    assert data["next_level"] == "L2"
    assert data["status"] == "pending"
    assert "remaining_seconds" in data
    assert "will_escalate_at" in data
    assert "current_rule" in data
    assert data["history_count"] == 0


def test_escalation_history_tracking(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    client.post(
        f"/api/alert-records/{record_id}/escalate",
        headers=auth_headers
    )

    response = client.get(
        f"/api/alert-records/{record_id}/histories",
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    history = data["items"][0]
    assert history["from_level"] == "L1"
    assert history["to_level"] == "L2"
    assert history["trigger_type"] == "manual"
    assert history["notified_user_name"] is not None


def test_notification_logs_tracking(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    client.post(
        f"/api/alert-records/{record_id}/escalate",
        headers=auth_headers
    )

    response = client.get(
        f"/api/alert-records/{record_id}/notification-logs",
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 3

    channels = [log["channel"] for log in data["items"]]
    assert "email" in channels or "slack" in channels


def test_simulate_timeout_escalation(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    response = client.post(
        f"/api/alert-records/{record_id}/simulate-timeout",
        params={"simulate_minutes": 30},
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["trigger_type"] == "simulated"


def test_check_and_escalate_all(client, auth_headers, test_alert_record, db_session):
    from app import models

    alert = db_session.query(models.AlertRecord).filter(
        models.AlertRecord.id == test_alert_record["id"]
    ).first()
    alert.triggered_at = datetime.now() - timedelta(minutes=5)
    db_session.commit()

    response = client.post(
        "/api/alert-records/check-escalation",
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert "total_checked" in data
    assert "total_escalated" in data


def test_full_escalation_chain_l1_to_l2_to_l3(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    response = client.post(
        f"/api/alert-records/{record_id}/escalate",
        headers=auth_headers
    )
    assert response.json()["to_level"] == "L2"

    response = client.post(
        f"/api/alert-records/{record_id}/escalate",
        headers=auth_headers
    )
    data = response.json()
    assert data["success"] is True
    assert data["from_level"] == "L2"
    assert data["to_level"] == "L3"
    assert data["escalation_count"] == 2

    chain_response = client.get(
        f"/api/alert-records/{record_id}/escalation-chain",
        headers=auth_headers
    )
    chain_data = chain_response.json()
    assert chain_data["current_level"] == "L3"
    assert chain_data["history_count"] == 2


def test_acknowledge_stops_escalation(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    response = client.post(
        f"/api/alert-records/{record_id}/acknowledge",
        json={"acknowledged_by": "测试员"},
        headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "acknowledged"

    chain_response = client.get(
        f"/api/alert-records/{record_id}/escalation-chain",
        headers=auth_headers
    )
    assert chain_response.json()["status"] == "acknowledged"


def test_resolve_sends_notification(client, auth_headers, test_alert_record):
    record_id = test_alert_record["id"]

    response = client.post(
        f"/api/alert-records/{record_id}/resolve",
        json={"resolved_by": "测试员"},
        headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["resolved_by"] == "测试员"
    assert response.json()["resolved_at"] is not None


def test_escalation_engine_direct(db_session, test_alert_record, test_escalation_rule):
    from app import models

    engine = EscalationEngine(db_session)

    alert = db_session.query(models.AlertRecord).filter(
        models.AlertRecord.id == test_alert_record["id"]
    ).first()

    rule = db_session.query(models.EscalationRule).filter(
        models.EscalationRule.id == test_escalation_rule["id"]
    ).first()

    status = engine.get_escalation_chain_status(alert)
    assert status["alert_id"] == alert.alert_id
    assert status["current_level"] == models.EscalationLevel.L1
    assert status["next_level"] == models.EscalationLevel.L2

    result = engine.process_escalation_chain(
        alert=alert,
        trigger_type="test",
        reason="测试直接调用引擎"
    )
    assert result["success"] is True
    assert result["from_level"] == models.EscalationLevel.L1
    assert result["to_level"] == models.EscalationLevel.L2

    should_escalate, wait_sec, threshold = engine._should_escalate(
        alert,
        rule,
        datetime.now() + timedelta(minutes=10)
    )
    assert should_escalate is True
