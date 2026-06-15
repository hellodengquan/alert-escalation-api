import smtplib
import json
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, Dict, Any, List
from datetime import datetime
import requests

from .config import settings
from . import models

logger = logging.getLogger(__name__)


class NotificationResult:
    def __init__(self, success: bool, message: str = "", channel: str = ""):
        self.success = success
        self.message = message
        self.channel = channel
        self.timestamp = datetime.now()

    def dict(self):
        return {
            "success": self.success,
            "message": self.message,
            "channel": self.channel,
            "timestamp": self.timestamp.isoformat()
        }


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

            with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                if settings.smtp_user and settings.smtp_password:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.sendmail(settings.smtp_from_email, [to_email], msg.as_string())

            logger.info(f"邮件通知已发送: {subject} -> {to_email}")
            return NotificationResult(True, "邮件发送成功", "email")
        except Exception as e:
            logger.error(f"邮件发送失败: {e}")
            return NotificationResult(False, f"邮件发送失败: {str(e)}", "email")

    def send_slack(
        self,
        message: str,
        channel: Optional[str] = None,
        attachments: Optional[List[Dict[str, Any]]] = None
    ) -> NotificationResult:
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
                return NotificationResult(True, "Slack 发送成功", "slack")
            else:
                logger.error(f"Slack 发送失败: {response.status_code} {response.text}")
                return NotificationResult(False, f"Slack 发送失败: {response.text}", "slack")
        except Exception as e:
            logger.error(f"Slack 发送异常: {e}")
            return NotificationResult(False, f"Slack 发送异常: {str(e)}", "slack")

    def send_sms(self, to_phone: str, message: str) -> NotificationResult:
        logger.info(f"SMS 通知（占位实现）: {to_phone} -> {message}")
        return NotificationResult(True, "SMS 通知占位实现", "sms")

    def send_webhook(self, webhook_url: str, payload: Dict[str, Any]) -> NotificationResult:
        if not webhook_url:
            return NotificationResult(False, "Webhook URL 为空", "webhook")
        try:
            response = requests.post(
                webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10
            )
            if 200 <= response.status_code < 300:
                logger.info(f"Webhook 通知已发送: {webhook_url}")
                return NotificationResult(True, "Webhook 发送成功", "webhook")
            else:
                return NotificationResult(False, f"Webhook 返回 {response.status_code}", "webhook")
        except Exception as e:
            logger.error(f"Webhook 发送异常: {e}")
            return NotificationResult(False, f"Webhook 异常: {str(e)}", "webhook")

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
            f"触发时间: {alert.triggered_at}\n"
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
            <tr><td><b>触发时间</b></td><td>{alert.triggered_at}</td></tr>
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
                {"title": "触发时间", "value": str(alert.triggered_at), "short": False},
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
                } if duty else None
            }
            results.append(self.send_webhook(rule.notify_webhook, webhook_payload))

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
            f"触发时间: {alert.triggered_at}\n"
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
        body = (
            f"告警 ID: {alert.alert_id}\n"
            f"标题: {alert.title}\n"
            f"严重级别: {alert.severity}\n"
            f"解决人: {resolved_by}\n"
            f"解决时间: {alert.resolved_at}\n"
            f"持续时长: {alert.resolved_at - alert.triggered_at if (alert.resolved_at and alert.triggered_at) else '未知'}\n"
        )

        slack_msg = f"✅ *告警已解决*: {alert.title}\n> 解决人: {resolved_by} | 严重级别: {alert.severity}"
        results.append(self.send_slack(slack_msg))

        if alert.escalation_rule and alert.escalation_rule.notify_email:
            results.append(self.send_email(alert.escalation_rule.notify_email, subject, body))

        self.results.extend(results)
        return results


notification_service = NotificationService()
