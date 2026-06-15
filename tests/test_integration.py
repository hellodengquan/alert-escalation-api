import pytest
from datetime import datetime, timedelta


def test_full_integration_flow(client, auth_headers):
    """
    完整端到端集成测试:
    1. 创建值班排班
    2. 创建升级规则
    3. 创建告警
    4. 检查升级链状态
    5. 模拟超时升级
    6. 确认告警
    7. 解决告警
    8. 验证通知日志和升级历史
    """

    # 1. 创建值班排班
    duty_response = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "集成测试员",
            "user_email": "integration@example.com",
            "user_phone": "13800138000",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "集成测试组",
            "description": "集成测试值班"
        },
        headers=auth_headers
    )
    assert duty_response.status_code == 200
    duty_id = duty_response.json()["id"]

    # 2. 创建升级规则 L1
    rule_l1_response = client.post(
        "/api/escalation-rules",
        json={
            "name": "集成测试L1规则",
            "description": "集成测试用L1",
            "level": "L1",
            "wait_minutes": 1,
            "duty_schedule_id": duty_id,
            "notify_email": "ops@example.com",
            "notify_webhook": "https://example.com/webhook",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    )
    assert rule_l1_response.status_code == 200
    rule_l1_id = rule_l1_response.json()["id"]

    # 3. 创建升级规则 L2
    rule_l2_response = client.post(
        "/api/escalation-rules",
        json={
            "name": "集成测试L2规则",
            "description": "集成测试用L2",
            "level": "L2",
            "wait_minutes": 2,
            "duty_schedule_id": duty_id,
            "notify_email": "manager@example.com",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    )
    assert rule_l2_response.status_code == 200
    rule_l2_id = rule_l2_response.json()["id"]

    # 4. 创建告警
    alert_response = client.post(
        "/api/alert-records",
        json={
            "alert_id": "INTEGRATION-TEST-001",
            "title": "集成测试告警: 数据库CPU过高",
            "severity": "critical",
            "source": "Prometheus",
            "status": "pending",
            "escalation_rule_id": rule_l1_id,
            "current_level": "L1",
            "details": "数据库实例 db-prod-01 CPU 使用率 98%"
        },
        headers=auth_headers
    )
    assert alert_response.status_code == 200
    alert_id = alert_response.json()["id"]

    # 5. 检查升级链状态
    chain_response = client.get(
        f"/api/alert-records/{alert_id}/escalation-chain",
        headers=auth_headers
    )
    assert chain_response.status_code == 200
    chain_data = chain_response.json()
    assert chain_data["current_level"] == "L1"
    assert chain_data["next_level"] == "L2"
    assert chain_data["status"] == "pending"
    assert chain_data["wait_threshold_seconds"] == 60
    assert chain_data["current_rule"]["id"] == rule_l1_id
    assert chain_data["next_rule"]["id"] == rule_l2_id

    # 6. 第一次升级 (L1 -> L2)
    escalate_response = client.post(
        f"/api/alert-records/{alert_id}/escalate",
        params={"reason": "集成测试升级1"},
        headers=auth_headers
    )
    assert escalate_response.status_code == 200
    esc_data = escalate_response.json()
    assert esc_data["success"] is True
    assert esc_data["from_level"] == "L1"
    assert esc_data["to_level"] == "L2"
    assert len(esc_data["notifications"]) >= 1

    # 7. 检查升级历史
    history_response = client.get(
        f"/api/alert-records/{alert_id}/histories",
        headers=auth_headers
    )
    assert history_response.status_code == 200
    history_data = history_response.json()
    assert history_data["total"] == 1
    assert history_data["items"][0]["trigger_type"] == "manual"
    assert history_data["items"][0]["reason"] == "集成测试升级1"

    # 8. 检查通知日志
    logs_response = client.get(
        f"/api/alert-records/{alert_id}/notification-logs",
        headers=auth_headers
    )
    assert logs_response.status_code == 200
    logs_data = logs_response.json()
    assert logs_data["total"] >= 3
    channels = set(log["channel"] for log in logs_data["items"])
    assert "email" in channels or "webhook" in channels or "slack" in channels

    # 9. 第二次升级 (L2 -> L3)
    escalate2_response = client.post(
        f"/api/alert-records/{alert_id}/escalate",
        params={"reason": "集成测试升级2"},
        headers=auth_headers
    )
    assert escalate2_response.status_code == 200
    esc2_data = escalate2_response.json()
    assert esc2_data["from_level"] == "L2"
    assert esc2_data["to_level"] == "L3"
    assert esc2_data["escalation_count"] == 2

    # 10. 验证升级链状态
    chain2_response = client.get(
        f"/api/alert-records/{alert_id}/escalation-chain",
        headers=auth_headers
    )
    chain2_data = chain2_response.json()
    assert chain2_data["current_level"] == "L3"
    assert chain2_data["history_count"] == 2
    assert chain2_data["escalation_count"] == 2

    # 11. 确认告警
    ack_response = client.post(
        f"/api/alert-records/{alert_id}/acknowledge",
        json={"acknowledged_by": "集成测试员"},
        headers=auth_headers
    )
    assert ack_response.status_code == 200
    ack_data = ack_response.json()
    assert ack_data["status"] == "acknowledged"
    assert ack_data["acknowledged_by"] == "集成测试员"
    assert ack_data["acknowledged_at"] is not None

    # 12. 解决告警
    resolve_response = client.post(
        f"/api/alert-records/{alert_id}/resolve",
        json={"resolved_by": "集成测试员"},
        headers=auth_headers
    )
    assert resolve_response.status_code == 200
    resolve_data = resolve_response.json()
    assert resolve_data["status"] == "resolved"
    assert resolve_data["resolved_by"] == "集成测试员"
    assert resolve_data["resolved_at"] is not None

    # 13. 查询告警列表验证
    list_response = client.get(
        "/api/alert-records",
        params={"alert_id": "INTEGRATION-TEST-001"},
        headers=auth_headers
    )
    assert list_response.status_code == 200
    list_data = list_response.json()
    assert list_data["total"] == 1
    assert list_data["items"][0]["status"] == "resolved"
    assert list_data["items"][0]["current_level"] == "L3"
    assert list_data["items"][0]["escalation_count"] == 2


def test_duty_conflict_integration(client, auth_headers):
    """
    排班冲突解决集成测试:
    1. 创建第一个排班
    2. 创建第二个冲突排班 (拒绝策略)
    3. 创建第二个冲突排班 (保留新策略)
    4. 验证冲突已解决
    """

    # 1. 创建第一个排班
    duty1 = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "冲突测试员",
            "user_email": "conflict@example.com",
            "duty_type": "primary",
            "start_time": "2026-07-01T00:00:00",
            "end_time": "2026-07-10T23:59:59",
            "team": "冲突测试组"
        },
        headers=auth_headers
    ).json()

    # 2. 检查冲突
    check_response = client.get(
        "/api/duty-schedules/check-conflicts",
        params={
            "user_name": "冲突测试员",
            "start_time": "2026-07-05T00:00:00",
            "end_time": "2026-07-15T23:59:59"
        },
        headers=auth_headers
    )
    assert check_response.json()["has_conflict"] is True

    # 3. 尝试用拒绝策略创建 - 应该失败
    conflict_create = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "冲突测试员",
            "user_email": "conflict@example.com",
            "duty_type": "secondary",
            "start_time": "2026-07-05T00:00:00",
            "end_time": "2026-07-15T23:59:59",
            "team": "冲突测试组"
        },
        params={"conflict_strategy": "reject"},
        headers=auth_headers
    )
    assert conflict_create.status_code == 409

    # 4. 用保留最新策略创建 - 应该成功
    resolved_create = client.post(
        "/api/duty-schedules/create-with-resolve",
        params={"conflict_strategy": "keep_newest"},
        json={
            "user_name": "冲突测试员",
            "user_email": "conflict@example.com",
            "duty_type": "secondary",
            "start_time": "2026-07-05T00:00:00",
            "end_time": "2026-07-07T23:59:59",
            "team": "冲突测试组"
        },
        headers=auth_headers
    )
    assert resolved_create.status_code == 200
    result = resolved_create.json()
    assert result["conflict_resolution"]["can_create"] is True

    # 5. 查询列表，应该有两个排班
    list_response = client.get(
        "/api/duty-schedules",
        params={"user_name": "冲突测试员"},
        headers=auth_headers
    )
    assert list_response.json()["total"] >= 2


def test_notification_service_integration(db_session, test_alert_record, test_escalation_rule):
    """
    通知服务集成测试:
    测试直接调用通知服务发送各种类型的通知
    """
    from app.notifications import notification_service
    from app import models

    alert = db_session.query(models.AlertRecord).filter(
        models.AlertRecord.id == test_alert_record["id"]
    ).first()
    rule = db_session.query(models.EscalationRule).filter(
        models.EscalationRule.id == test_escalation_rule["id"]
    ).first()
    duty = rule.duty_schedule

    # 测试升级通知
    results = notification_service.notify_escalation(alert, rule, duty)
    assert len(results) >= 3

    channels = [r.channel for r in results]
    assert "email" in channels
    assert "slack" in channels
    assert "webhook" in channels or "sms" in channels

    # 测试告警创建通知
    created_results = notification_service.notify_alert_created(alert, rule)
    assert len(created_results) >= 2

    # 测试告警解决通知
    resolved_results = notification_service.notify_alert_resolved(alert, "测试员")
    assert len(resolved_results) >= 1
