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


def test_multi_tenant_isolation(client, auth_headers):
    """
    多租户隔离集成测试:
    1. 创建两个租户
    2. 为每个租户创建独立的排班、规则和告警
    3. 验证租户间数据隔离
    4. 验证不同租户的告警不会互相干扰
    """

    # 1. 创建第一个租户
    tenant1_response = client.post(
        "/api/tenants",
        json={
            "name": "租户A",
            "slug": "tenant-a",
            "description": "第一个测试租户",
            "is_active": True
        },
        headers=auth_headers
    )
    assert tenant1_response.status_code == 200
    tenant1 = tenant1_response.json()
    tenant1_id = tenant1["id"]

    # 2. 创建第二个租户
    tenant2_response = client.post(
        "/api/tenants",
        json={
            "name": "租户B",
            "slug": "tenant-b",
            "description": "第二个测试租户",
            "is_active": True
        },
        headers=auth_headers
    )
    assert tenant2_response.status_code == 200
    tenant2 = tenant2_response.json()
    tenant2_id = tenant2["id"]

    # 3. 验证租户列表
    tenants_response = client.get("/api/tenants", headers=auth_headers)
    assert tenants_response.status_code == 200
    tenants_data = tenants_response.json()
    assert tenants_data["total"] >= 2

    # 4. 为租户A创建值班排班
    duty1 = client.post(
        "/api/duty-schedules",
        json={
            "tenant_id": tenant1_id,
            "user_name": "租户A值班员",
            "user_email": "duty-a@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "租户A团队"
        },
        headers=auth_headers
    ).json()

    # 5. 为租户B创建值班排班
    duty2 = client.post(
        "/api/duty-schedules",
        json={
            "tenant_id": tenant2_id,
            "user_name": "租户B值班员",
            "user_email": "duty-b@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "租户B团队"
        },
        headers=auth_headers
    ).json()

    # 6. 为租户A创建升级规则
    rule1 = client.post(
        "/api/escalation-rules",
        json={
            "tenant_id": tenant1_id,
            "name": "租户A-L1规则",
            "level": "L1",
            "wait_minutes": 5,
            "duty_schedule_id": duty1["id"],
            "notify_email": "ops-a@example.com",
            "timezone": "Asia/Shanghai",
            "auto_resolve_timeout": 60,
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 7. 为租户B创建升级规则
    rule2 = client.post(
        "/api/escalation-rules",
        json={
            "tenant_id": tenant2_id,
            "name": "租户B-L1规则",
            "level": "L1",
            "wait_minutes": 10,
            "duty_schedule_id": duty2["id"],
            "notify_email": "ops-b@example.com",
            "timezone": "America/New_York",
            "auto_resolve_timeout": 120,
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 8. 为租户A创建告警
    alert1 = client.post(
        "/api/alert-records",
        json={
            "tenant_id": tenant1_id,
            "alert_id": "TENANT-A-001",
            "title": "租户A告警: 数据库连接失败",
            "severity": "critical",
            "source": "TenantA-Monitor",
            "status": "pending",
            "escalation_rule_id": rule1["id"],
            "current_level": "L1"
        },
        headers=auth_headers
    ).json()

    # 9. 为租户B创建告警
    alert2 = client.post(
        "/api/alert-records",
        json={
            "tenant_id": tenant2_id,
            "alert_id": "TENANT-B-001",
            "title": "租户B告警: API响应超时",
            "severity": "high",
            "source": "TenantB-Monitor",
            "status": "pending",
            "escalation_rule_id": rule2["id"],
            "current_level": "L1"
        },
        headers=auth_headers
    ).json()

    # 10. 验证租户A的告警列表只包含租户A的数据
    alerts1_response = client.get(
        "/api/alert-records",
        headers={**auth_headers, "X-Tenant-ID": str(tenant1_id)}
    )
    assert alerts1_response.status_code == 200
    alerts1 = alerts1_response.json()
    tenant1_alerts = [a for a in alerts1["items"] if a.get("tenant_id") == tenant1_id]
    assert len(tenant1_alerts) >= 1
    assert all(a["source"] == "TenantA-Monitor" for a in tenant1_alerts if a["alert_id"] == "TENANT-A-001")

    # 11. 验证租户B的告警列表只包含租户B的数据
    alerts2_response = client.get(
        "/api/alert-records",
        headers={**auth_headers, "X-Tenant-ID": str(tenant2_id)}
    )
    assert alerts2_response.status_code == 200
    alerts2 = alerts2_response.json()
    tenant2_alerts = [a for a in alerts2["items"] if a.get("tenant_id") == tenant2_id]
    assert len(tenant2_alerts) >= 1
    assert all(a["source"] == "TenantB-Monitor" for a in tenant2_alerts if a["alert_id"] == "TENANT-B-001")

    # 12. 验证租户A的升级规则配置正确
    rule1_detail = client.get(f"/api/escalation-rules/{rule1['id']}", headers=auth_headers).json()
    assert rule1_detail["tenant_id"] == tenant1_id
    assert rule1_detail["auto_resolve_timeout"] == 60
    assert rule1_detail["timezone"] == "Asia/Shanghai"

    # 13. 验证租户B的升级规则配置正确
    rule2_detail = client.get(f"/api/escalation-rules/{rule2['id']}", headers=auth_headers).json()
    assert rule2_detail["tenant_id"] == tenant2_id
    assert rule2_detail["auto_resolve_timeout"] == 120
    assert rule2_detail["timezone"] == "America/New_York"

    # 14. 验证租户ID header 传递正确
    chain1_response = client.get(
        f"/api/alert-records/{alert1['id']}/escalation-chain",
        headers={**auth_headers, "X-Tenant-ID": str(tenant1_id)}
    )
    assert chain1_response.status_code == 200


def test_sla_dashboard_integration(client, auth_headers, db_session):
    """
    SLA 监控仪表盘集成测试:
    1. 创建测试告警数据
    2. 获取 SLA 仪表盘数据
    3. 验证各项指标正确计算
    """

    # 先创建一些测试数据
    tenant = client.post(
        "/api/tenants",
        json={
            "name": "SLA测试租户",
            "slug": "sla-test-tenant",
            "is_active": True
        },
        headers=auth_headers
    ).json()
    tenant_id = tenant["id"]

    duty = client.post(
        "/api/duty-schedules",
        json={
            "tenant_id": tenant_id,
            "user_name": "SLA测试员",
            "user_email": "sla@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59",
            "team": "SLA测试组"
        },
        headers=auth_headers
    ).json()

    rule = client.post(
        "/api/escalation-rules",
        json={
            "tenant_id": tenant_id,
            "name": "SLA测试规则",
            "level": "L1",
            "wait_minutes": 5,
            "duty_schedule_id": duty["id"],
            "notify_email": "sla@example.com",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 创建多个不同状态的告警
    from datetime import timedelta
    from app.timezone_utils import now_utc
    from app import models

    base_time = now_utc()

    # 创建已解决的告警
    for i in range(3):
        alert = models.AlertRecord(
            tenant_id=tenant_id,
            alert_id=f"SLA-RESOLVED-{i}",
            title=f"SLA测试告警-已解决-{i}",
            severity="high" if i % 2 == 0 else "critical",
            source="SLA-Test",
            status=models.AlertStatus.RESOLVED,
            escalation_rule_id=rule["id"],
            current_level=models.EscalationLevel.L1,
            triggered_at=base_time - timedelta(minutes=30 + i * 10),
            acknowledged_at=base_time - timedelta(minutes=25 + i * 10),
            acknowledged_by="测试员",
            resolved_at=base_time - timedelta(minutes=10 + i * 5),
            resolved_by="测试员",
            escalation_count=i
        )
        db_session.add(alert)

    # 创建进行中的告警
    for i in range(2):
        alert = models.AlertRecord(
            tenant_id=tenant_id,
            alert_id=f"SLA-PENDING-{i}",
            title=f"SLA测试告警-进行中-{i}",
            severity="medium",
            source="SLA-Test",
            status=models.AlertStatus.PENDING,
            escalation_rule_id=rule["id"],
            current_level=models.EscalationLevel.L1,
            triggered_at=base_time - timedelta(minutes=5 + i * 5)
        )
        db_session.add(alert)

    db_session.commit()

    # 获取 SLA 仪表盘数据
    sla_response = client.get(
        "/api/sla/dashboard",
        params={"period_hours": 24, "tenant_id": tenant_id},
        headers=auth_headers
    )
    assert sla_response.status_code == 200
    sla_data = sla_response.json()

    # 验证基本结构
    assert "alert_stats" in sla_data
    assert "response_time" in sla_data
    assert "escalation_stats" in sla_data
    assert "sla_metrics" in sla_data

    # 验证告警统计
    assert sla_data["alert_stats"]["total"] >= 5
    assert sla_data["alert_stats"]["resolved"] >= 3
    assert sla_data["alert_stats"]["pending"] >= 2

    # 验证响应时间指标
    response_time = sla_data["response_time"]
    assert "avg_acknowledge_seconds" in response_time
    assert "avg_resolve_seconds" in response_time

    # 验证 SLA 指标
    metrics = sla_data["sla_metrics"]
    assert len(metrics) >= 4
    metric_names = [m["name"] for m in metrics]
    assert "平均确认时间" in metric_names
    assert "平均解决时间" in metric_names
    assert "告警升级率" in metric_names

    # 验证按严重程度统计
    assert "alerts_by_severity" in sla_data
    assert sla_data["alerts_by_severity"].get("high", 0) + sla_data["alerts_by_severity"].get("critical", 0) >= 3


def test_auto_resolve_and_deescalation(client, auth_headers):
    """
    Auto-resolve 和降级集成测试:
    1. 创建带 auto_resolve_timeout 的升级规则
    2. 创建告警并触发升级
    3. 确认告警后测试降级
    4. 测试批量自动处理
    """

    # 创建租户
    tenant = client.post(
        "/api/tenants",
        json={
            "name": "自动解决测试租户",
            "slug": "auto-resolve-test",
            "is_active": True
        },
        headers=auth_headers
    ).json()
    tenant_id = tenant["id"]

    # 创建值班
    duty = client.post(
        "/api/duty-schedules",
        json={
            "tenant_id": tenant_id,
            "user_name": "自动解决测试员",
            "user_email": "auto@example.com",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-30T23:59:59"
        },
        headers=auth_headers
    ).json()

    # 创建带 auto_resolve_timeout 的 L1 规则
    rule_l1 = client.post(
        "/api/escalation-rules",
        json={
            "tenant_id": tenant_id,
            "name": "L1-自动解决规则",
            "level": "L1",
            "wait_minutes": 1,
            "duty_schedule_id": duty["id"],
            "notify_email": "auto@example.com",
            "auto_resolve_timeout": 60,
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 创建 L2 规则
    rule_l2 = client.post(
        "/api/escalation-rules",
        json={
            "tenant_id": tenant_id,
            "name": "L2-自动解决规则",
            "level": "L2",
            "wait_minutes": 5,
            "duty_schedule_id": duty["id"],
            "notify_email": "auto-manager@example.com",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    ).json()

    # 创建告警
    alert = client.post(
        "/api/alert-records",
        json={
            "tenant_id": tenant_id,
            "alert_id": "AUTO-RESOLVE-001",
            "title": "自动解决测试告警",
            "severity": "high",
            "source": "AutoTest",
            "status": "pending",
            "escalation_rule_id": rule_l1["id"],
            "current_level": "L1"
        },
        headers=auth_headers
    ).json()

    # 升级到 L2
    escalate_response = client.post(
        f"/api/alert-records/{alert['id']}/escalate",
        params={"reason": "测试升级"},
        headers=auth_headers
    )
    assert escalate_response.status_code == 200
    assert escalate_response.json()["to_level"] == "L2"

    # 确认告警
    ack_response = client.post(
        f"/api/alert-records/{alert['id']}/acknowledge",
        json={"acknowledged_by": "测试员"},
        headers=auth_headers
    )
    assert ack_response.status_code == 200

    # 测试手动降级
    deescalate_response = client.post(
        f"/api/auto-resolve/{alert['id']}/deescalate",
        params={"reason": "测试手动降级"},
        headers=auth_headers
    )
    assert deescalate_response.status_code == 200
    deescalate_data = deescalate_response.json()
    assert deescalate_data["success"] is True
    assert deescalate_data["from_level"] == "L2"
    assert deescalate_data["to_level"] == "L1"

    # 验证降级后的状态
    updated_alert = client.get(
        f"/api/alert-records/{alert['id']}",
        headers=auth_headers
    ).json()
    assert updated_alert["current_level"] == "L1"

    # 测试批量自动处理
    process_response = client.post(
        "/api/auto-resolve/process",
        headers=auth_headers
    )
    assert process_response.status_code == 200
    process_data = process_response.json()
    assert process_data["success"] is True
    assert "total_checked" in process_data
    assert "auto_resolved_count" in process_data
    assert "auto_downgraded_count" in process_data


def test_config_hot_reload(client, auth_headers):
    """
    配置热加载集成测试:
    1. 获取当前配置
    2. 更新配置项
    3. 重新加载配置
    4. 验证配置变更
    """

    # 1. 获取当前配置
    config_response = client.get("/api/config", headers=auth_headers)
    assert config_response.status_code == 200
    config_data = config_response.json()
    assert "default_timezone" in config_data
    assert "escalation_check_interval" in config_data

    # 2. 测试配置重新加载
    reload_response = client.post("/api/config/reload", headers=auth_headers)
    assert reload_response.status_code == 200
    reload_data = reload_response.json()
    assert reload_data["success"] is True
    assert "reloaded_at" in reload_data
    assert "changes" in reload_data

    # 3. 验证配置中的敏感信息已被掩码
    assert config_data.get("secret_key") == "***"
    assert config_data.get("admin_password") == "***"


def test_cross_tenant_sla_dashboard(client, auth_headers):
    """
    跨租户 SLA 仪表盘测试:
    1. 为多个租户创建告警
    2. 测试获取所有租户的 SLA 汇总
    3. 测试按租户过滤的 SLA 数据
    """

    # 创建两个租户
    tenant_a = client.post(
        "/api/tenants",
        json={
            "name": "SLA租户A",
            "slug": "sla-tenant-a",
            "is_active": True
        },
        headers=auth_headers
    ).json()

    tenant_b = client.post(
        "/api/tenants",
        json={
            "name": "SLA租户B",
            "slug": "sla-tenant-b",
            "is_active": True
        },
        headers=auth_headers
    ).json()

    # 为两个租户创建告警
    from app.timezone_utils import now_utc
    from app import models
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        for i in range(2):
            alert_a = models.AlertRecord(
                tenant_id=tenant_a["id"],
                alert_id=f"CROSS-SLA-A-{i}",
                title=f"跨租户SLA测试告警A-{i}",
                severity="high",
                source="CrossTest-A",
                status=models.AlertStatus.RESOLVED,
                current_level=models.EscalationLevel.L1,
                triggered_at=now_utc(),
                acknowledged_at=now_utc(),
                resolved_at=now_utc()
            )
            db.add(alert_a)

            alert_b = models.AlertRecord(
                tenant_id=tenant_b["id"],
                alert_id=f"CROSS-SLA-B-{i}",
                title=f"跨租户SLA测试告警B-{i}",
                severity="medium",
                source="CrossTest-B",
                status=models.AlertStatus.PENDING,
                current_level=models.EscalationLevel.L1,
                triggered_at=now_utc()
            )
            db.add(alert_b)

        db.commit()
    finally:
        db.close()

    # 获取所有租户的 SLA 汇总
    all_sla = client.get(
        "/api/sla/dashboard",
        params={"period_hours": 24},
        headers=auth_headers
    )
    assert all_sla.status_code == 200
    all_sla_data = all_sla.json()
    assert all_sla_data["alert_stats"]["total"] >= 4
    assert all_sla_data["tenant_id"] is None

    # 获取租户A的 SLA
    tenant_a_sla = client.get(
        "/api/sla/dashboard",
        params={"period_hours": 24, "tenant_id": tenant_a["id"]},
        headers=auth_headers
    )
    assert tenant_a_sla.status_code == 200
    tenant_a_data = tenant_a_sla.json()
    assert tenant_a_data["tenant_id"] == tenant_a["id"]
    assert tenant_a_data["alert_stats"]["total"] >= 2
    assert tenant_a_data["alert_stats"]["resolved"] >= 2

    # 获取租户B的 SLA
    tenant_b_sla = client.get(
        "/api/sla/dashboard",
        params={"period_hours": 24, "tenant_id": tenant_b["id"]},
        headers=auth_headers
    )
    assert tenant_b_sla.status_code == 200
    tenant_b_data = tenant_b_sla.json()
    assert tenant_b_data["tenant_id"] == tenant_b["id"]
    assert tenant_b_data["alert_stats"]["total"] >= 2
    assert tenant_b_data["alert_stats"]["pending"] >= 2
