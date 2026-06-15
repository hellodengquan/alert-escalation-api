from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_
import logging

from . import models, schemas, crud
from .notifications import notification_service
from .config import settings
from .timezone_utils import (
    now_utc, to_utc, to_tz, get_default_tz,
    calculate_wait_seconds_with_tz, get_escalation_deadline,
    format_datetime_tz
)

logger = logging.getLogger(__name__)


class EscalationEngine:
    def __init__(self, db: Session):
        self.db = db
        self.level_order = [
            models.EscalationLevel.L1,
            models.EscalationLevel.L2,
            models.EscalationLevel.L3,
            models.EscalationLevel.MANAGER
        ]

    def _get_next_level(self, current_level: models.EscalationLevel) -> models.EscalationLevel:
        try:
            current_idx = self.level_order.index(current_level)
            if current_idx < len(self.level_order) - 1:
                return self.level_order[current_idx + 1]
            return self.level_order[-1]
        except ValueError:
            return self.level_order[0]

    def _get_rule_for_level(self, level: models.EscalationLevel) -> Optional[models.EscalationRule]:
        return self.db.query(models.EscalationRule).filter(
            and_(
                models.EscalationRule.level == level,
                models.EscalationRule.is_active == 1
            )
        ).order_by(models.EscalationRule.priority.desc()).first()

    def _calculate_actual_wait_seconds(
        self,
        alert: models.AlertRecord,
        now: datetime,
        respect_business_hours: bool = False,
        timezone: Optional[str] = None
    ) -> int:
        base_time = alert.last_escalated_at or alert.triggered_at
        if base_time is None:
            return 0

        effective_tz = timezone or settings.default_timezone

        if respect_business_hours:
            return calculate_wait_seconds_with_tz(
                base_time, now,
                respect_business_hours=True,
                tz=effective_tz
            )
        else:
            base_utc = to_utc(base_time)
            now_utc_time = to_utc(now)
            return int((now_utc_time - base_utc).total_seconds())

    def _get_effective_deadline(
        self,
        alert: models.AlertRecord,
        wait_minutes: int,
        respect_business_hours: bool = False,
        timezone: Optional[str] = None
    ) -> datetime:
        base_time = alert.last_escalated_at or alert.triggered_at
        if base_time is None:
            return now_utc() + timedelta(minutes=wait_minutes)

        effective_tz = timezone or settings.default_timezone

        if respect_business_hours:
            return get_escalation_deadline(
                base_time, wait_minutes,
                respect_business_hours=True,
                tz=effective_tz
            )
        else:
            return to_utc(base_time) + timedelta(minutes=wait_minutes)

    def _should_escalate(
        self,
        alert: models.AlertRecord,
        rule: Optional[models.EscalationRule],
        now: Optional[datetime] = None
    ) -> Tuple[bool, int, Optional[int]]:
        if now is None:
            now = now_utc()

        if alert.status not in [models.AlertStatus.PENDING, models.AlertStatus.ESCALATED]:
            return False, 0, None

        if alert.escalation_rule_id is None and rule is None:
            return False, 0, None

        actual_rule = rule or crud.get_escalation_rule(self.db, alert.escalation_rule_id)
        if actual_rule is None:
            return False, 0, None

        respect_business = getattr(actual_rule, "respect_business_hours", False)
        timezone = getattr(actual_rule, "timezone", None)

        actual_wait_seconds = self._calculate_actual_wait_seconds(
            alert, now,
            respect_business_hours=respect_business,
            timezone=timezone
        )
        wait_seconds = actual_rule.wait_minutes * 60

        return actual_wait_seconds >= wait_seconds, actual_wait_seconds, actual_rule.wait_minutes

    def _create_escalation_history(
        self,
        alert: models.AlertRecord,
        from_level: models.EscalationLevel,
        to_level: models.EscalationLevel,
        trigger_type: str,
        actual_wait_seconds: int,
        wait_minutes: Optional[int],
        reason: str,
        duty: Optional[models.DutySchedule] = None
    ) -> models.EscalationHistory:
        history = models.EscalationHistory(
            alert_record_id=alert.id,
            from_level=from_level,
            to_level=to_level,
            trigger_type=trigger_type,
            reason=reason,
            wait_minutes=wait_minutes,
            actual_wait_seconds=actual_wait_seconds,
            notified_duty_schedule_id=duty.id if duty else None,
            notified_user_name=duty.user_name if duty else None,
            notified_user_email=duty.user_email if duty else None,
            notified_user_phone=duty.user_phone if duty else None
        )
        self.db.add(history)
        return history

    def _log_notification(
        self,
        alert: models.AlertRecord,
        channel: str,
        target: str,
        subject: str,
        content: str,
        status: str,
        error_message: Optional[str] = None,
        retry_count: int = 0
    ) -> models.NotificationLog:
        log = models.NotificationLog(
            alert_record_id=alert.id,
            channel=channel,
            target=target,
            subject=subject,
            content=content[:2000] if content else "",
            status=status,
            error_message=error_message,
            retry_count=retry_count
        )
        self.db.add(log)
        return log

    def process_escalation_chain(
        self,
        alert: models.AlertRecord,
        trigger_type: str = "auto",
        reason: Optional[str] = None,
        now: Optional[datetime] = None
    ) -> Dict[str, Any]:
        if now is None:
            now = now_utc()

        current_level = alert.current_level or models.EscalationLevel.L1
        from_level = current_level
        next_level = self._get_next_level(current_level)

        if current_level == next_level and current_level == models.EscalationLevel.MANAGER:
            return {
                "success": False,
                "message": "已达最高升级级别",
                "alert_id": alert.alert_id,
                "current_level": current_level
            }

        rule = self._get_rule_for_level(next_level)

        respect_business = getattr(rule, "respect_business_hours", False) if rule else False
        timezone = getattr(rule, "timezone", None) if rule else None
        actual_wait_seconds = self._calculate_actual_wait_seconds(
            alert, now,
            respect_business_hours=respect_business,
            timezone=timezone
        )

        current_rule = crud.get_escalation_rule(self.db, alert.escalation_rule_id) if alert.escalation_rule_id else None
        wait_minutes = current_rule.wait_minutes if current_rule else None

        duty = None
        if rule and rule.duty_schedule_id:
            duty = crud.get_duty_schedule(self.db, rule.duty_schedule_id)
        if not duty and current_rule and current_rule.duty_schedule_id:
            duty = crud.get_duty_schedule(self.db, current_rule.duty_schedule_id)

        alert.current_level = next_level
        alert.status = models.AlertStatus.ESCALATED
        alert.escalation_count = (alert.escalation_count or 0) + 1
        alert.last_escalated_at = now
        if rule:
            alert.escalation_rule_id = rule.id

        self._create_escalation_history(
            alert=alert,
            from_level=from_level,
            to_level=next_level,
            trigger_type=trigger_type,
            actual_wait_seconds=actual_wait_seconds,
            wait_minutes=wait_minutes,
            reason=reason or f"自动升级: 等待 {wait_minutes} 分钟未响应",
            duty=duty
        )

        notify_results = []
        if rule or duty:
            active_rule = rule or current_rule
            notify_results = notification_service.notify_escalation(alert, active_rule, duty)

        for result in notify_results:
            if result.channel == "email":
                target = active_rule.notify_email if active_rule else None
            elif result.channel == "webhook":
                target = active_rule.notify_webhook if active_rule else None
            elif result.channel == "sms":
                target = active_rule.notify_phone if active_rule else None
            elif result.channel == "pagerduty":
                target = settings.pagerduty_service_id or "default"
            else:
                target = settings.slack_channel

            if not target:
                target = "not_configured"

            self._log_notification(
                alert=alert,
                channel=result.channel,
                target=target,
                subject=f"告警升级 {next_level}: {alert.title}",
                content=f"从 {from_level} 升级到 {next_level}",
                status="success" if result.success else "failed",
                error_message=None if result.success else result.message,
                retry_count=result.retry_count
            )

        self.db.commit()
        self.db.refresh(alert)

        return {
            "success": True,
            "message": f"告警已从 {from_level} 升级到 {next_level}",
            "alert_id": alert.alert_id,
            "from_level": from_level,
            "to_level": next_level,
            "escalation_count": alert.escalation_count,
            "trigger_type": trigger_type,
            "notifications": [r.dict() for r in notify_results]
        }

    def check_and_escalate_single(
        self,
        alert: models.AlertRecord,
        now: Optional[datetime] = None
    ) -> Optional[Dict[str, Any]]:
        if now is None:
            now = now_utc()

        if alert.status in [models.AlertStatus.ACKNOWLEDGED, models.AlertStatus.RESOLVED, models.AlertStatus.CLOSED]:
            return None

        rule = crud.get_escalation_rule(self.db, alert.escalation_rule_id) if alert.escalation_rule_id else None
        should_escalate, actual_wait_seconds, wait_minutes = self._should_escalate(alert, rule, now)

        if should_escalate:
            return self.process_escalation_chain(
                alert=alert,
                trigger_type="auto",
                reason=f"超时未响应: 等待 {actual_wait_seconds} 秒，阈值 {wait_minutes * 60 if wait_minutes else '未知'} 秒",
                now=now
            )
        return None

    def check_and_escalate_all(
        self,
        now: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        if now is None:
            now = now_utc()

        pending_alerts = self.db.query(models.AlertRecord).filter(
            and_(
                models.AlertRecord.status.in_([models.AlertStatus.PENDING, models.AlertStatus.ESCALATED]),
                models.AlertRecord.escalation_rule_id.isnot(None)
            )
        ).all()

        results = []
        for alert in pending_alerts:
            result = self.check_and_escalate_single(alert, now)
            if result:
                results.append(result)

        return {
            "total_checked": len(pending_alerts),
            "total_escalated": len(results),
            "escalations": results,
            "checked_at": now
        }

    def get_escalation_chain_status(
        self,
        alert: models.AlertRecord,
        display_timezone: Optional[str] = None
    ) -> Dict[str, Any]:
        histories = self.db.query(models.EscalationHistory).filter(
            models.EscalationHistory.alert_record_id == alert.id
        ).order_by(models.EscalationHistory.triggered_at.desc()).all()

        current_rule = crud.get_escalation_rule(self.db, alert.escalation_rule_id) if alert.escalation_rule_id else None

        respect_business = getattr(current_rule, "respect_business_hours", False) if current_rule else False
        rule_timezone = getattr(current_rule, "timezone", None) if current_rule else None
        display_tz = display_timezone or rule_timezone or settings.default_timezone

        now = now_utc()
        actual_wait_seconds = self._calculate_actual_wait_seconds(
            alert, now,
            respect_business_hours=respect_business,
            timezone=rule_timezone
        )
        wait_seconds = current_rule.wait_minutes * 60 if current_rule else 0
        remaining_seconds = max(0, wait_seconds - actual_wait_seconds)

        if remaining_seconds > 0 and current_rule:
            will_escalate_at = self._get_effective_deadline(
                alert, current_rule.wait_minutes,
                respect_business_hours=respect_business,
                timezone=rule_timezone
            )
        else:
            will_escalate_at = None

        next_level = self._get_next_level(alert.current_level or models.EscalationLevel.L1)
        next_rule = self._get_rule_for_level(next_level)

        return {
            "alert_id": alert.alert_id,
            "current_level": alert.current_level,
            "next_level": next_level if alert.current_level != next_level else "已达最高级",
            "status": alert.status,
            "escalation_count": alert.escalation_count,
            "actual_wait_seconds": actual_wait_seconds,
            "wait_threshold_seconds": wait_seconds,
            "remaining_seconds": remaining_seconds,
            "will_escalate_at": will_escalate_at,
            "will_escalate_at_local": format_datetime_tz(will_escalate_at, display_tz) if will_escalate_at else None,
            "display_timezone": display_tz,
            "respect_business_hours": respect_business,
            "current_rule": {
                "id": current_rule.id,
                "name": current_rule.name,
                "wait_minutes": current_rule.wait_minutes,
                "timezone": rule_timezone,
                "respect_business_hours": respect_business
            } if current_rule else None,
            "next_rule": {
                "id": next_rule.id,
                "name": next_rule.name,
                "wait_minutes": next_rule.wait_minutes,
                "notify_email": next_rule.notify_email
            } if next_rule else None,
            "history_count": len(histories),
            "histories": [
                {
                    "id": h.id,
                    "from_level": h.from_level,
                    "to_level": h.to_level,
                    "trigger_type": h.trigger_type,
                    "triggered_at": h.triggered_at,
                    "triggered_at_local": format_datetime_tz(h.triggered_at, display_tz) if h.triggered_at else None,
                    "reason": h.reason,
                    "notified_user": h.notified_user_name
                }
                for h in histories[:10]
            ]
        }


def check_duty_conflicts(
    db: Session,
    user_name: str,
    start_time: datetime,
    end_time: datetime,
    exclude_schedule_id: Optional[int] = None
) -> List[models.DutySchedule]:
    query = db.query(models.DutySchedule).filter(
        and_(
            models.DutySchedule.user_name == user_name,
            models.DutySchedule.start_time < end_time,
            models.DutySchedule.end_time > start_time
        )
    )
    if exclude_schedule_id:
        query = query.filter(models.DutySchedule.id != exclude_schedule_id)

    return query.all()


def resolve_duty_conflicts(
    db: Session,
    new_schedule: schemas.DutyScheduleCreate,
    strategy: str = "keep_newest"
) -> Dict[str, Any]:
    conflicts = check_duty_conflicts(
        db,
        user_name=new_schedule.user_name,
        start_time=new_schedule.start_time,
        end_time=new_schedule.end_time
    )

    if not conflicts:
        return {
            "conflicts": [],
            "resolved": [],
            "strategy": strategy,
            "can_create": True
        }

    resolved = []
    for conflict in conflicts:
        if strategy == "keep_newest":
            if conflict.start_time >= new_schedule.start_time and conflict.end_time <= new_schedule.end_time:
                db.delete(conflict)
                resolved.append({
                    "id": conflict.id,
                    "action": "deleted",
                    "reason": "新排班完全覆盖旧排班"
                })
            else:
                overlap_start = max(conflict.start_time, new_schedule.start_time)
                overlap_end = min(conflict.end_time, new_schedule.end_time)
                if overlap_start == conflict.start_time:
                    conflict.start_time = overlap_end
                elif overlap_end == conflict.end_time:
                    conflict.end_time = overlap_start
                else:
                    new_end = overlap_start
                    split_schedule = models.DutySchedule(
                        user_name=conflict.user_name,
                        user_email=conflict.user_email,
                        user_phone=conflict.user_phone,
                        duty_type=conflict.duty_type,
                        start_time=overlap_end,
                        end_time=conflict.end_time,
                        team=conflict.team,
                        description=(conflict.description or "") + " (自动拆分)"
                    )
                    conflict.end_time = new_end
                    db.add(split_schedule)
                    resolved.append({
                        "id": conflict.id,
                        "action": "split",
                        "new_schedule_id": split_schedule.id,
                        "reason": "新排班与旧排班部分重叠，已自动拆分"
                    })
        elif strategy == "reject":
            return {
                "conflicts": [
                    {"id": c.id, "start_time": c.start_time.isoformat(), "end_time": c.end_time.isoformat(), "duty_type": c.duty_type.value if hasattr(c.duty_type, "value") else str(c.duty_type)}
                    for c in conflicts
                ],
                "resolved": [],
                "strategy": strategy,
                "can_create": False,
                "message": "存在排班冲突，请调整时间或使用其他策略"
            }
        elif strategy == "keep_existing":
            return {
                "conflicts": [
                    {"id": c.id, "start_time": c.start_time.isoformat(), "end_time": c.end_time.isoformat(), "duty_type": c.duty_type.value if hasattr(c.duty_type, "value") else str(c.duty_type)}
                    for c in conflicts
                ],
                "resolved": [],
                "strategy": strategy,
                "can_create": False,
                "message": "已选择保留现有排班，新排班被拒绝"
            }

    db.commit()
    return {
        "conflicts": [
            {"id": c.id, "start_time": c.start_time.isoformat(), "end_time": c.end_time.isoformat(), "duty_type": c.duty_type.value if hasattr(c.duty_type, "value") else str(c.duty_type)}
            for c in conflicts
        ],
        "resolved": resolved,
        "strategy": strategy,
        "can_create": True
    }
