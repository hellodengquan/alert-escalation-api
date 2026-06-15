import smtplib
import json
import logging
import hmac
import hashlib
import base64
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, Dict, Any, List, Callable
from datetime import datetime
import requests

from .config import settings
from . import models
from .timezone_utils import now_utc, format_datetime_tz

logger = logging.getLogger(__name__)


class NotificationResult:
    def __init__(self, success: bool, message: str = "", channel: str = "",
                 retry_count: int = 0, response_code: Optional[int] = None):
        self.success = success
        self.message = message
        self.channel = channel
        self.timestamp = now_utc()
        self.retry_count = retry_count
        self.response_code = response_code

    def dict(self):
        return {
            "success": self.success,
            "message": self.message,
            "channel": self.channel,
            "timestamp": self.timestamp.isoformat(),
            "retry_count": self.retry_count,
            "response_code": self.response_code
        }


def _with_retry(func: Callable, *args, **kwargs) -> NotificationResult:
    max_retries = settings.notification_retry_count
    retry_delay = settings.notification_retry_delay_seconds
    last_result = None

    for attempt in range(max_retries + 1):
        try:
            result = func(*args, **kwargs)
            if result.success:
                result.retry_count = attempt
                return result
            last_result = result
        except Exception as e:
            logger.warning(f"通知尝试 {attempt + 1}/{max_retries + 1} 失败: {e}")
            last_result = NotificationResult(False, f"异常: {str(e)}", kwargs.get("channel", ""), retry_count=attempt)

        if attempt < max_retries:
            time.sleep(retry_delay)

    if last_result:
        last_result.retry_count = max_retries
    return last_result or NotificationResult(False, "所有重试失败", "")


def _generate_webhook_signature(payload: Dict[str, Any], timestamp: int) -> str:
    payload_str = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    message = f"{timestamp}.{payload_str}"
    signature = hmac.new(
        settings.webhook_signing_secret.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).digest()
    return f"v1={base64.b64encode(signature).decode('utf-8')}"


def verify_webhook_signature(payload: Dict[str, Any], signature_header: str, timestamp: int) -> bool:
    try:
        expected_signature = _generate_webhook_signature(payload, timestamp)
        return hmac.compare_digest(expected_signature, signature_header)
    except Exception:
        return False


class NotificationService:
    def __init__(self):
        self.results: List[NotificationResult] = []

    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None
    ) -> NotificationResult:
        def _send():
            if not settings.smtp_host:
                logger.warning(f"SMTP 未配置，跳过邮件通知: {subject} -> {to_email}")
                return NotificationResult(False, "SMTP 未配置", "email")

            try:
                msg = MIMEMultipart("alternative")
                msg["Subject"] = subject
                msg["From"] = settings.smtp_from_email
                msg["To"] = to_email

                msg.attach(MIMEText(body, "plain", "utf-8"))
                if html_body:
                    msg.attach(MIMEText(html_body, "html", "utf-8"))

                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
                    if settings.smtp_use_tls:
                        server.starttls()
                    if settings.smtp_user and settings.smtp_password:
                        server.login(settings.smtp_user, settings.smtp_password)
                    server.sendmail(settings.smtp_from_email, [to_email], msg.as_string())

                logger.info(f"邮件通知已发送: {subject} -> {to_email}")
                return NotificationResult(True, "邮件发送成功", "email", response_code=200)
            except Exception as e:
                logger.error(f"邮件发送失败: {e}")
                return NotificationResult(False, f"邮件发送失败: {str(e)}", "email")

        return _with_retry(_send, channel="email")

    def send_slack(
        self,
        message: str,
        channel: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> NotificationResult:
        def _send():
            if not settings.slack_webhook_url:
                logger.warning(f"Slack Webhook 未配置，跳过 Slack 通知")
                return NotificationResult(False, "Slack Webhook 未配置", "slack")

            try:
                payload = {
                    "channel": channel or settings.slack_channel,
                    "text": message
                }
                if attachments:
                    payload["attachments"] = attachments

                response = requests.post(
                    settings.slack_webhook_url,
                    data=json.dumps(payload),
                    headers={"Content-Type": "application/json"},
                    timeout=10
                )

                if response.status_code == 200:
                    logger.info(f"Slack 通知已发送: {message[:50]}...")
                    return NotificationResult(True, "Slack 发送成功", "slack", response_code=response.status_code)
                else:
                    logger.error(f"Slack 发送失败: {response.status_code} {response.text}")
                    return NotificationResult(False, f"Slack 发送失败: {response.text}", "slack", response_code=response.status_code)
            except Exception as e:
                logger.error(f"Slack 发送异常: {e}")
                return NotificationResult(False, f"Slack 发送异常: {str(e)}", "slack")

        return _with_retry(_send, channel="slack")

    def send_sms(self, to_phone: str, message: str) -> NotificationResult:
        logger.info(f"SMS 通知（占位实现）: {to_phone} -> {message}")
        return NotificationResult(True, "SMS 通知占位实现", "sms")

    def send_pagerduty(
        self,
        alert: models.AlertRecord,
        duty: Optional[models.DutySchedule] = None,
        severity: str = "critical"
    ) -> NotificationResult:
        def _send():
            if not settings.pagerduty_api_key:
                logger.warning("PagerDuty API Key 未配置，跳过 PagerDuty 通知")
                return NotificationResult(False, "PagerDuty API Key 未配置", "pagerduty")

            try:
                pagerduty_severity = {
                    "critical": "critical",
                    "high": "error",
                    "medium": "warning",
                    "low": "info"
                }.get(severity, "warning")

                payload = {
                    "incident": {
                        "type": "incident",
                        "title": f"[告警升级 {alert.current_level}] {alert.title}",
                        "service": {
                            "id": settings.pagerduty_service_id or "default-service",
                            "type": "service_reference"
                        },
                        "urgency": "high" if severity in ["critical", "high"] else "low",
                        "body": {
                            "type": "incident_body",
                            "details": (
                                f"告警 ID: {alert.alert_id}\n"
                                f"严重级别: {alert.severity}\n"
                                f"当前级别: {alert.current_level}\n"
                                f"升级次数: {alert.escalation_count}\n"
                                f"触发时间: {format_datetime_tz(alert.triggered_at) if alert.triggered_at else '未知'}\n"
                                f"来源: {alert.source or '未知'}\n"
                                f"详情: {alert.details or '无'}\n"
                                f"值班人员: {duty.user_name if duty else '未分配'}\n"
                                f"联系邮箱: {duty.user_email if duty else '无'}\n"
                                f"联系电话: {duty.user_phone if duty else '无'}"
                            )
                        }
                    }
                }

                if settings.pagerduty_escalation_policy_id:
                    payload["incident"]["escalation_policy"] = {
                        "id": settings.pagerduty_escalation_policy_id,
                        "type": "escalation_policy_reference"
                    }

                headers = {
                    "Authorization": f"Token token={settings.pagerduty_api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/vnd.pagerduty+json;version=2",
                    "From": duty.user_email if duty and duty.user_email else settings.pagerduty_default_email
                }

                response = requests.post(
                    "https://api.pagerduty.com/incidents",
                    json=payload,
                    headers=headers,
                    timeout=15
                )

                if 200 <= response.status_code < 300:
                    incident_id = response.json().get("incident", {}).get("id", "unknown")
                    logger.info(f"PagerDuty 事件已创建: {incident_id}")
                    return NotificationResult(
                        True,
                        f"PagerDuty 事件创建成功: {incident_id}",
                        "pagerduty",
                        response_code=response.status_code
                    )
                else:
                    logger.error(f"PagerDuty 创建失败: {response.status_code} {response.text}")
                    return NotificationResult(
                        False,
                        f"PagerDuty 创建失败: {response.text}",
                        "pagerduty",
                        response_code=response.status_code
                    )
            except Exception as e:
                logger.error(f"PagerDuty 异常: {e}")
                return NotificationResult(False, f"PagerDuty 异常: {str(e)}", "pagerduty")

        return _with_retry(_send, channel="pagerduty")

    def send_webhook(
        self,
        webhook_url: str,
        payload: Dict[str, Any],
        sign: bool = True
    ) -> NotificationResult:
        def _send():
            if not webhook_url:
                return NotificationResult(False, "Webhook URL 为空", "webhook")

            try:
                headers = {
                    "Content-Type": "application/json",
                    "User-Agent": "Alert-Escalation-API/1.0"
                }

                if sign:
                    timestamp = int(now_utc().timestamp())
                    signature = _generate_webhook_signature(payload, timestamp)
                    headers["X-Webhook-Timestamp"] = str(timestamp)
                    headers["X-Webhook-Signature"] = signature

                response = requests.post(
                    webhook_url,
                    json=payload,
                    headers=headers,
                    timeout=15
                )

                if 200 <= response.status_code < 300:
                    logger.info(f"Webhook 通知已发送: {webhook_url}")
                    return NotificationResult(
                        True,
                        "Webhook 发送成功",
                        "webhook",
                        response_code=response.status_code
                    )
                else:
                    logger.warning(f"Webhook 返回 {response.status_code}: {webhook_url}")
                    return NotificationResult(
                        False,
                        f"Webhook 返回 {response.status_code}",
                        "webhook",
                        response_code=response.status_code
                    )
            except Exception as e:
                logger.error(f"Webhook 发送异常: {e}")
                return NotificationResult(False, f"Webhook 异常: {str(e)}", "webhook")

        return _with_retry(_send, channel="webhook")

    def notify_escalation(
        self,
        alert: models.AlertRecord,
        rule: models.EscalationRule,
        duty: Optional[models.DutySchedule] = None
    ) -> List[NotificationResult]:
        results = []

        severity_emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}
        emoji = severity_emoji.get(alert.severity, "⚠️")

        subject = f"【告警升级 {alert.current_level}】{emoji} {alert.title}"
        body = (
            f"告警 ID: {alert.alert_id}\n"
            f"标题: {alert.title}\n"
            f"严重级别: {alert.severity}\n"
            f"当前级别: {alert.current_level}\n"
            f"升级次数: {alert.escalation_count}\n"
            f"触发时间: {format_datetime_tz(alert.triggered_at) if alert.triggered_at else '未知'}\n"
            f"来源: {alert.source or '未知'}\n"
            f"详情: {alert.details or '无'}\n"
            f"\n值班人员:\n"
        )
        if duty:
            body += f"  - 姓名: {duty.user_name}\n  - 邮箱: {duty.user_email}\n  - 电话: {duty.user_phone or '无'}\n"
        else:
            body += "  - 无关联值班排班\n"

        html_body = f"""
        <h3 style="color:#dc3545;">{subject}</h3>
        <table border="1" cellpadding="8" style="border-collapse:collapse;">
            <tr><td><b>告警 ID</b></td><td>{alert.alert_id}</td></tr>
            <tr><td><b>标题</b></td><td>{alert.title}</td></tr>
            <tr><td><b>严重级别</b></td><td>{alert.severity}</td></tr>
            <tr><td><b>当前级别</b></td><td>{alert.current_level}</td></tr>
            <tr><td><b>升级次数</b></td><td>{alert.escalation_count}</td></tr>
            <tr><td><b>触发时间</b></td><td>{format_datetime_tz(alert.triggered_at) if alert.triggered_at else '未知'}</td></tr>
            <tr><td><b>来源</b></td><td>{alert.source or '未知'}</td></tr>
            <tr><td><b>详情</b></td><td>{alert.details or '无'}</td></tr>
        </table>
        <h4>值班人员</h4>
        """
        if duty:
            html_body += f"""
            <p>姓名: {duty.user_name}<br/>
            邮箱: {duty.user_email}<br/>
            电话: {duty.user_phone or '无'}</p>
            """
        else:
            html_body += "<p>无关联值班排班</p>"

        slack_attachments = [{
            "color": "danger" if alert.severity == "critical" else "warning",
            "title": subject,
            "fields": [
                {"title": "告警 ID", "value": alert.alert_id, "short": True},
                {"title": "严重级别", "value": alert.severity, "short": True},
                {"title": "当前级别", "value": alert.current_level, "short": True},
                {"title": "升级次数", "value": str(alert.escalation_count), "short": True},
                {"title": "触发时间", "value": format_datetime_tz(alert.triggered_at) if alert.triggered_at else "未知", "short": False},
                {"title": "详情", "value": alert.details or "无", "short": False}
            ]
        }]
        if duty:
            slack_attachments[0]["fields"].extend([
                {"title": "值班人员", "value": duty.user_name, "short": True},
                {"title": "联系邮箱", "value": duty.user_email, "short": True},
                {"title": "联系电话", "value": duty.user_phone or "无", "short": True}
            ])

        if rule.notify_email:
            results.append(self.send_email(rule.notify_email, subject, body, html_body))
        elif duty and duty.user_email:
            results.append(self.send_email(duty.user_email, subject, body, html_body))

        if rule.notify_webhook:
            webhook_payload = {
                "event_type": "alert_escalated",
                "alert_id": alert.alert_id,
                "title": alert.title,
                "severity": alert.severity,
                "current_level": alert.current_level,
                "escalation_count": alert.escalation_count,
                "triggered_at": alert.triggered_at.isoformat() if alert.triggered_at else None,
                "source": alert.source,
                "details": alert.details,
                "duty": {
                    "user_name": duty.user_name,
                    "user_email": duty.user_email,
                    "user_phone": duty.user_phone
                } if duty else None,
                "timestamp": now_utc().isoformat()
            }
            results.append(self.send_webhook(rule.notify_webhook, webhook_payload, sign=True))

        results.append(self.send_pagerduty(alert, duty=duty, severity=alert.severity))

        slack_message = f"{emoji} *{subject}*\n> {alert.title}\n> 严重级别: {alert.severity} | 当前级别: {alert.current_level}\n"
        if duty:
            slack_message += f"> 值班: {duty.user_name} ({duty.user_email})"
        results.append(self.send_slack(slack_message, attachments=slack_attachments))

        if rule.notify_phone:
            results.append(self.send_sms(rule.notify_phone, f"[告警升级 {alert.current_level}] {alert.title}"))
        elif duty and duty.user_phone:
            results.append(self.send_sms(duty.user_phone, f"[告警升级 {alert.current_level}] {alert.title}"))

        self.results.extend(results)
        return results

    def notify_alert_created(
        self,
        alert: models.AlertRecord,
        rule: Optional[models.EscalationRule] = None
    ) -> List[NotificationResult]:
        results = []
        subject = f"【新告警】{alert.title}"
        body = (
            f"告警 ID: {alert.alert_id}\n"
            f"标题: {alert.title}\n"
            f"严重级别: {alert.severity}\n"
            f"来源: {alert.source or '未知'}\n"
            f"触发时间: {format_datetime_tz(alert.triggered_at) if alert.triggered_at else '未知'}\n"
            f"详情: {alert.details or '无'}\n"
        )
        if rule and rule.notify_email:
            results.append(self.send_email(rule.notify_email, subject, body))

        slack_msg = f"⚠️ *新告警*: {alert.title}\n> 严重级别: {alert.severity} | 来源: {alert.source or '未知'}"
        results.append(self.send_slack(slack_msg))

        self.results.extend(results)
        return results

    def notify_alert_resolved(
        self,
        alert: models.AlertRecord,
        resolved_by: str
    ) -> List[NotificationResult]:
        results = []
        subject = f"【告警已解决】✅ {alert.title}"
        duration_str = "未知"
        if alert.resolved_at and alert.triggered_at:
            duration = alert.resolved_at - alert.triggered_at
            duration_str = str(duration)

        body = (
            f"告警 ID: {alert.alert_id}\n"
            f"标题: {alert.title}\n"
            f"严重级别: {alert.severity}\n"
            f"解决人: {resolved_by}\n"
            f"解决时间: {format_datetime_tz(alert.resolved_at) if alert.resolved_at else '未知'}\n"
            f"持续时长: {duration_str}\n"
        )

        slack_msg = f"✅ *告警已解决*: {alert.title}\n> 解决人: {resolved_by} | 严重级别: {alert.severity}"
        results.append(self.send_slack(slack_msg))

        if alert.escalation_rule and alert.escalation_rule.notify_email:
            results.append(self.send_email(alert.escalation_rule.notify_email, subject, body))

        self.results.extend(results)
        return results

    def send_test_pagerduty(self) -> NotificationResult:
        test_alert = type("TestAlert", (), {
            "alert_id": "TEST-001",
            "title": "测试 PagerDuty 集成",
            "severity": "low",
            "current_level": "L1",
            "escalation_count": 0,
            "triggered_at": now_utc(),
            "source": "test",
            "details": "这是一条测试告警，用于验证 PagerDuty 集成"
        })()
        return self.send_pagerduty(test_alert, duty=None, severity="low")

    def send_test_webhook(self, url: str) -> NotificationResult:
        test_payload = {
            "event_type": "test",
            "message": "Webhook 集成测试",
            "timestamp": now_utc().isoformat()
        }
        return self.send_webhook(url, test_payload, sign=True)


notification_service = NotificationService()

