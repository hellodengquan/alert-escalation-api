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

    # 2. 创建升级规则 L1 (带 PagerDuty 和时区)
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
            "notify_pagerduty": True,
            "timezone": "Asia/Shanghai",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    )
    assert rule_l1_response.status_code == 200
    rule_l1_id = rule_l1_response.json()["id"]
    assert rule_l1_response.json()["notify_pagerduty"] is True
    assert rule_l1_response.json()["timezone"] == "Asia/Shanghai"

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
            "notify_pagerduty": True,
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

    # 5. 检查升级链状态 (带跨时区显示)
    chain_response = client.get(
        f"/api/alert-records/{alert_id}/escalation-chain",
        params={"display_timezone": "America/New_York"},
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
    # 验证时区信息
    assert chain_data["timezone"] is not None
    assert "deadline_local" in chain_data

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

    # 8. 检查通知日志 (包含 PagerDuty 和重试信息)
    logs_response = client.get(
        f"/api/alert-records/{alert_id}/notification-logs",
        headers=auth_headers
    )
    assert logs_response.status_code == 200
    logs_data = logs_response.json()
    assert logs_data["total"] >= 3
    channels = set(log["channel"] for log in logs_data["items"])
    assert "email" in channels or "webhook" in channels or "slack" in channels
    # 检查是否有 retry_count 字段
    for log in logs_data["items"]:
        assert "retry_count" in log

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

    # 验证通知结果包含重试信息
    for result in results:
        assert hasattr(result, 'retry_count')
        assert hasattr(result, 'response_code')

    # 测试告警创建通知
    created_results = notification_service.notify_alert_created(alert, rule)
    assert len(created_results) >= 2

    # 测试告警解决通知
    resolved_results = notification_service.notify_alert_resolved(alert, "测试员")
    assert len(resolved_results) >= 1


def test_pagerduty_and_webhook_integration(client, auth_headers, db_session):
    """
    PagerDuty 和 Webhook 集成测试:
    1. 测试 PagerDuty 测试通知接口
    2. 测试 Webhook 测试通知接口
    3. 测试 Webhook 签名验证
    4. 测试系统信息接口显示通知 channel 状态
    """
    from app.notifications import notification_service, _generate_webhook_signature, verify_webhook_signature

    # 1. 测试系统信息接口
    system_response = client.get("/api/system/info", headers=auth_headers)
    assert system_response.status_code == 200
    system_data = system_response.json()
    assert "notification_channels" in system_data
    assert "database_migration_head" in system_data

    # 2. 测试 PagerDuty 配置状态
    channels = {c["channel"]: c for c in system_data["notification_channels"]}
    assert "pagerduty" in channels
    assert "webhook" in channels

    # 3. 测试 Webhook 签名生成和验证
    import time
    webhook_payload = {"event": "test", "alert_id": "TEST-001"}
    timestamp = int(time.time())
    signature = _generate_webhook_signature(webhook_payload, timestamp)
    assert signature is not None
    assert signature.startswith("v1=")

    # 4. 测试 Webhook 签名验证
    is_valid = verify_webhook_signature(webhook_payload, signature, timestamp)
    assert is_valid is True

    # 5. 测试无效签名
    is_invalid = verify_webhook_signature(webhook_payload, "invalid-signature", timestamp)
    assert is_invalid is False

    # 6. 测试 Webhook 签名验证接口
    verify_response = client.post(
        "/api/notifications/verify-webhook-signature",
        params={
            "signature": signature,
            "timestamp": timestamp
        },
        json=webhook_payload,
        headers=auth_headers
    )
    assert verify_response.status_code == 200
    verify_data = verify_response.json()
    assert verify_data["valid"] is True

    # 7. 测试无效签名接口
    invalid_verify_response = client.post(
        "/api/notifications/verify-webhook-signature",
        params={
            "signature": "invalid-signature",
            "timestamp": timestamp
        },
        json=webhook_payload,
        headers=auth_headers
    )
    assert invalid_verify_response.status_code == 200
    assert invalid_verify_response.json()["valid"] is False


def test_cross_timezone_escalation(client, auth_headers):
    """
    跨时区升级计算集成测试:
    1. 创建带不同时区的升级规则
    2. 验证升级链状态显示正确的时区信息
    3. 测试带 display_timezone 参数的查询
    """
    # 1. 创建值班排班
    duty_response = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "时区测试员",
            "user_email": "tz@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "时区测试组"
        },
        headers=auth_headers
    )
    assert duty_response.status_code == 200
    duty_id = duty_response.json()["id"]

    # 2. 创建带时区和营业时间的升级规则
    rule_response = client.post(
        "/api/escalation-rules",
        json={
            "name": "跨时区测试规则",
            "level": "L1",
            "wait_minutes": 5,
            "duty_schedule_id": duty_id,
            "notify_email": "tz@example.com",
            "timezone": "America/New_York",
            "respect_business_hours": True,
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    )
    assert rule_response.status_code == 200
    rule_id = rule_response.json()["id"]
    assert rule_response.json()["timezone"] == "America/New_York"
    assert rule_response.json()["respect_business_hours"] is True

    # 3. 创建告警
    alert_response = client.post(
        "/api/alert-records",
        json={
            "alert_id": "TZ-TEST-001",
            "title": "跨时区测试告警",
            "severity": "high",
            "source": "Test",
            "status": "pending",
            "escalation_rule_id": rule_id,
            "current_level": "L1"
        },
        headers=auth_headers
    )
    assert alert_response.status_code == 200
    alert_id = alert_response.json()["id"]

    # 4. 查询升级链状态 - 默认时区
    chain_default = client.get(
        f"/api/alert-records/{alert_id}/escalation-chain",
        headers=auth_headers
    )
    assert chain_default.status_code == 200
    chain_default_data = chain_default.json()
    assert chain_default_data["timezone"] == "America/New_York"
    assert "deadline_local" in chain_default_data

    # 5. 查询升级链状态 - 显示为上海时区
    chain_shanghai = client.get(
        f"/api/alert-records/{alert_id}/escalation-chain",
        params={"display_timezone": "Asia/Shanghai"},
        headers=auth_headers
    )
    assert chain_shanghai.status_code == 200
    chain_shanghai_data = chain_shanghai.json()
    assert chain_shanghai_data["timezone"] == "Asia/Shanghai"

    # 6. 验证不同时区的截止时间不同
    assert chain_default_data["deadline_local"] != chain_shanghai_data["deadline_local"]


def test_database_migration_integration(client, auth_headers):
    """
    数据库迁移集成测试:
    1. 测试系统信息接口显示迁移状态
    2. 测试迁移状态接口
    """
    # 1. 测试系统信息接口
    system_response = client.get("/api/system/info", headers=auth_headers)
    assert system_response.status_code == 200
    system_data = system_response.json()

    # 验证迁移信息存在
    assert "database_migration_head" in system_data
    assert system_data["database_migration_head"] is not None

    # 2. 测试迁移状态接口
    migration_response = client.get("/api/system/migration-status", headers=auth_headers)
    assert migration_response.status_code == 200
    migration_data = migration_response.json()
    assert "current_revision" in migration_data
    assert "head_revision" in migration_data
    assert "is_up_to_date" in migration_data

    # 3. 测试数据库已应用新字段 (notify_pagerduty, timezone 等)
    rule_response = client.get("/api/escalation-rules", headers=auth_headers)
    assert rule_response.status_code == 200
    rules_data = rule_response.json()
    # 如果有规则，验证新字段存在
    if rules_data["total"] > 0:
        rule = rules_data["items"][0]
        assert "notify_pagerduty" in rule
        assert "timezone" in rule
        assert "respect_business_hours" in rule


def test_admin_auth_guard_integration(client, auth_headers, viewer_auth_headers, operator_auth_headers):
    """
    Admin Auth Guard 集成测试:
    1. 测试 viewer 不能访问需要 operator 权限的接口
    2. 测试 operator 不能访问需要 admin 权限的接口
    3. 测试 admin 可以访问所有接口
    """
    # 先创建一些测试数据
    duty = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "权限测试员",
            "user_email": "auth@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "权限测试组"
        },
        headers=auth_headers
    ).json()

    rule = client.post(
        "/api/escalation-rules",
        json={
            "name": "权限测试规则",
            "level": "L1",
            "wait_minutes": 1,
            "duty_schedule_id": duty["id"],
            "notify_email": "auth@example.com",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    alert = client.post(
        "/api/alert-records",
        json={
            "alert_id": "AUTH-TEST-001",
            "title": "权限测试告警",
            "severity": "high",
            "source": "Test",
            "status": "pending",
            "escalation_rule_id": rule["id"],
            "current_level": "L1"
        },
        headers=auth_headers
    ).json()

    # 测试 1: viewer 不能删除 (需要 admin)
    delete_response_viewer = client.delete(
        f"/api/alert-records/{alert['id']}",
        headers=viewer_auth_headers
    )
    assert delete_response_viewer.status_code == 403

    # 测试 2: operator 不能删除 (需要 admin)
    delete_response_operator = client.delete(
        f"/api/alert-records/{alert['id']}",
        headers=operator_auth_headers
    )
    assert delete_response_operator.status_code == 403

    # 测试 3: admin 可以删除
    delete_response_admin = client.delete(
        f"/api/alert-records/{alert['id']}",
        headers=auth_headers
    )
    assert delete_response_admin.status_code == 200

    # 测试 4: viewer 不能创建 (需要 operator)
    create_response_viewer = client.post(
        "/api/alert-records",
        json={
            "alert_id": "AUTH-TEST-002",
            "title": "权限测试告警2",
            "severity": "high",
            "source": "Test",
            "status": "pending",
            "escalation_rule_id": rule["id"],
            "current_level": "L1"
        },
        headers=viewer_auth_headers
    )
    assert create_response_viewer.status_code == 403

    # 测试 5: operator 可以创建
    create_response_operator = client.post(
        "/api/alert-records",
        json={
            "alert_id": "AUTH-TEST-003",
            "title": "权限测试告警3",
            "severity": "high",
            "source": "Test",
            "status": "pending",
            "escalation_rule_id": rule["id"],
            "current_level": "L1"
        },
        headers=operator_auth_headers
    )
    assert create_response_operator.status_code == 200

    # 测试 6: viewer 可以查询 (只读)
    list_response_viewer = client.get(
        "/api/alert-records",
        headers=viewer_auth_headers
    )
    assert list_response_viewer.status_code == 200

    # 测试 7: 未授权访问被拒绝
    list_response_unauth = client.get("/api/alert-records")
    assert list_response_unauth.status_code in [401, 403]


def test_simulate_timeout_with_timezone(client, auth_headers):
    """
    模拟超时升级集成测试:
    1. 创建告警
    2. 模拟超时
    3. 验证升级成功
    """
    # 创建值班排班
    duty = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "模拟测试员",
            "user_email": "sim@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "模拟测试组"
        },
        headers=auth_headers
    ).json()

    # 创建升级规则
    rule = client.post(
        "/api/escalation-rules",
        json={
            "name": "L1模拟规则",
            "level": "L1",
            "wait_minutes": 30,
            "duty_schedule_id": duty["id"],
            "notify_email": "sim@example.com",
            "timezone": "Asia/Tokyo",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 创建 L2 规则
    rule_l2 = client.post(
        "/api/escalation-rules",
        json={
            "name": "L2模拟规则",
            "level": "L2",
            "wait_minutes": 60,
            "duty_schedule_id": duty["id"],
            "notify_email": "sim2@example.com",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 创建告警
    alert = client.post(
        "/api/alert-records",
        json={
            "alert_id": "SIM-TEST-001",
            "title": "模拟超时测试告警",
            "severity": "critical",
            "source": "Test",
            "status": "pending",
            "escalation_rule_id": rule["id"],
            "current_level": "L1"
        },
        headers=auth_headers
    ).json()

    # 模拟超时 45 分钟
    simulate_response = client.post(
        f"/api/alert-records/{alert['id']}/simulate-timeout",
        params={"simulate_minutes": 45},
        headers=auth_headers
    )
    assert simulate_response.status_code == 200
    sim_data = simulate_response.json()
    assert sim_data["success"] is True
    assert sim_data["from_level"] == "L1"
    assert sim_data["to_level"] == "L2"
    assert sim_data["trigger_type"] == "simulated"

    # 验证告警状态已更新
    updated_alert = client.get(
        f"/api/alert-records/{alert['id']}",
        headers=auth_headers
    ).json()
    assert updated_alert["current_level"] == "L2"
    assert updated_alert["escalation_count"] == 1
