from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from datetime import datetime
from typing import Optional, List

from . import models, schemas


def get_duty_schedule(db: Session, schedule_id: int):
    return db.query(models.DutySchedule).filter(models.DutySchedule.id == schedule_id).first()


def get_duty_schedules(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    user_name: Optional[str] = None,
    team: Optional[str] = None,
    duty_type: Optional[models.DutyType] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None
):
    query = db.query(models.DutySchedule)
    
    if user_name:
        query = query.filter(models.DutySchedule.user_name.contains(user_name))
    if team:
        query = query.filter(models.DutySchedule.team == team)
    if duty_type:
        query = query.filter(models.DutySchedule.duty_type == duty_type)
    if start_time:
        query = query.filter(models.DutySchedule.end_time >= start_time)
    if end_time:
        query = query.filter(models.DutySchedule.start_time <= end_time)
    
    total = query.count()
    items = query.order_by(models.DutySchedule.start_time.desc()).offset(skip).limit(limit).all()
    return total, items


def get_current_on_duty(db: Session, at_time: Optional[datetime] = None, team: Optional[str] = None):
    if at_time is None:
        at_time = datetime.now()
    
    query = db.query(models.DutySchedule).filter(
        and_(
            models.DutySchedule.start_time <= at_time,
            models.DutySchedule.end_time >= at_time
        )
    )
    if team:
        query = query.filter(models.DutySchedule.team == team)
    
    return query.order_by(models.DutySchedule.duty_type).all()


def create_duty_schedule(db: Session, schedule: schemas.DutyScheduleCreate):
    db_schedule = models.DutySchedule(**schedule.model_dump())
    db.add(db_schedule)
    db.commit()
    db.refresh(db_schedule)
    return db_schedule


def update_duty_schedule(db: Session, schedule_id: int, schedule: schemas.DutyScheduleUpdate):
    db_schedule = get_duty_schedule(db, schedule_id)
    if not db_schedule:
        return None
    
    update_data = schedule.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_schedule, key, value)
    
    db.commit()
    db.refresh(db_schedule)
    return db_schedule


def delete_duty_schedule(db: Session, schedule_id: int):
    db_schedule = get_duty_schedule(db, schedule_id)
    if not db_schedule:
        return None
    db.delete(db_schedule)
    db.commit()
    return True


def get_escalation_rule(db: Session, rule_id: int):
    return db.query(models.EscalationRule).filter(models.EscalationRule.id == rule_id).first()


def get_escalation_rules(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    name: Optional[str] = None,
    level: Optional[models.EscalationLevel] = None,
    is_active: Optional[int] = None
):
    query = db.query(models.EscalationRule)
    
    if name:
        query = query.filter(models.EscalationRule.name.contains(name))
    if level:
        query = query.filter(models.EscalationRule.level == level)
    if is_active is not None:
        query = query.filter(models.EscalationRule.is_active == is_active)
    
    total = query.count()
    items = query.order_by(models.EscalationRule.priority.desc(), models.EscalationRule.level).offset(skip).limit(limit).all()
    return total, items


def get_active_escalation_rules(db: Session, level: Optional[models.EscalationLevel] = None):
    query = db.query(models.EscalationRule).filter(models.EscalationRule.is_active == 1)
    if level:
        query = query.filter(models.EscalationRule.level == level)
    return query.order_by(models.EscalationRule.priority.desc(), models.EscalationRule.level).all()


def create_escalation_rule(db: Session, rule: schemas.EscalationRuleCreate):
    db_rule = models.EscalationRule(**rule.model_dump())
    db.add(db_rule)
    db.commit()
    db.refresh(db_rule)
    return db_rule


def update_escalation_rule(db: Session, rule_id: int, rule: schemas.EscalationRuleUpdate):
    db_rule = get_escalation_rule(db, rule_id)
    if not db_rule:
        return None
    
    update_data = rule.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_rule, key, value)
    
    db.commit()
    db.refresh(db_rule)
    return db_rule


def delete_escalation_rule(db: Session, rule_id: int):
    db_rule = get_escalation_rule(db, rule_id)
    if not db_rule:
        return None
    db.delete(db_rule)
    db.commit()
    return True


def get_alert_record(db: Session, record_id: int):
    return db.query(models.AlertRecord).filter(models.AlertRecord.id == record_id).first()


def get_alert_record_by_alert_id(db: Session, alert_id: str):
    return db.query(models.AlertRecord).filter(models.AlertRecord.alert_id == alert_id).first()


def get_alert_records(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    alert_id: Optional[str] = None,
    status: Optional[models.AlertStatus] = None,
    severity: Optional[str] = None,
    current_level: Optional[models.EscalationLevel] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None
):
    query = db.query(models.AlertRecord)
    
    if alert_id:
        query = query.filter(models.AlertRecord.alert_id.contains(alert_id))
    if status:
        query = query.filter(models.AlertRecord.status == status)
    if severity:
        query = query.filter(models.AlertRecord.severity == severity)
    if current_level:
        query = query.filter(models.AlertRecord.current_level == current_level)
    if start_time:
        query = query.filter(models.AlertRecord.triggered_at >= start_time)
    if end_time:
        query = query.filter(models.AlertRecord.triggered_at <= end_time)
    
    total = query.count()
    items = query.order_by(models.AlertRecord.triggered_at.desc()).offset(skip).limit(limit).all()
    return total, items


def get_pending_alerts_needing_escalation(db: Session, now: Optional[datetime] = None):
    if now is None:
        now = datetime.now()
    
    return db.query(models.AlertRecord).filter(
        and_(
            models.AlertRecord.status == models.AlertStatus.PENDING,
            models.AlertRecord.escalation_rule_id.isnot(None)
        )
    ).all()


def create_alert_record(db: Session, record: schemas.AlertRecordCreate):
    data = record.model_dump()
    if data.get("triggered_at") is None:
        data["triggered_at"] = datetime.now()
    db_record = models.AlertRecord(**data)
    db.add(db_record)
    db.commit()
    db.refresh(db_record)
    return db_record


def update_alert_record(db: Session, record_id: int, record: schemas.AlertRecordUpdate):
    db_record = get_alert_record(db, record_id)
    if not db_record:
        return None
    
    update_data = record.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_record, key, value)
    
    db.commit()
    db.refresh(db_record)
    return db_record


def acknowledge_alert(db: Session, record_id: int, ack_data: schemas.AlertRecordAck):
    db_record = get_alert_record(db, record_id)
    if not db_record:
        return None
    
    db_record.status = models.AlertStatus.ACKNOWLEDGED
    db_record.acknowledged_at = datetime.now()
    db_record.acknowledged_by = ack_data.acknowledged_by
    
    db.commit()
    db.refresh(db_record)
    return db_record


def resolve_alert(db: Session, record_id: int, resolve_data: schemas.AlertRecordResolve):
    db_record = get_alert_record(db, record_id)
    if not db_record:
        return None
    
    db_record.status = models.AlertStatus.RESOLVED
    db_record.resolved_at = datetime.now()
    db_record.resolved_by = resolve_data.resolved_by
    
    db.commit()
    db.refresh(db_record)
    return db_record


def escalate_alert(db: Session, record_id: int):
    db_record = get_alert_record(db, record_id)
    if not db_record:
        return None
    
    level_order = [models.EscalationLevel.L1, models.EscalationLevel.L2, models.EscalationLevel.L3, models.EscalationLevel.MANAGER]
    
    if db_record.current_level:
        current_idx = level_order.index(db_record.current_level) if db_record.current_level in level_order else -1
    else:
        current_idx = -1
    
    if current_idx < len(level_order) - 1:
        next_level = level_order[current_idx + 1]
    else:
        next_level = level_order[-1]
    
    db_record.current_level = next_level
    db_record.status = models.AlertStatus.ESCALATED
    db_record.escalation_count = (db_record.escalation_count or 0) + 1
    db_record.last_escalated_at = datetime.now()
    
    next_rules = db.query(models.EscalationRule).filter(
        and_(
            models.EscalationRule.level == next_level,
            models.EscalationRule.is_active == 1
        )
    ).order_by(models.EscalationRule.priority.desc()).first()
    
    if next_rules:
        db_record.escalation_rule_id = next_rules.id
    
    db.commit()
    db.refresh(db_record)
    return db_record


def delete_alert_record(db: Session, record_id: int):
    db_record = get_alert_record(db, record_id)
    if not db_record:
        return None
    db.delete(db_record)
    db.commit()
    return True


def get_escalation_history(
    db: Session,
    alert_record_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100
):
    query = db.query(models.EscalationHistory)
    if alert_record_id:
        query = query.filter(models.EscalationHistory.alert_record_id == alert_record_id)
    total = query.count()
    items = query.order_by(models.EscalationHistory.triggered_at.desc()).offset(skip).limit(limit).all()
    return total, items


def get_escalation_history_by_id(db: Session, history_id: int):
    return db.query(models.EscalationHistory).filter(models.EscalationHistory.id == history_id).first()


def get_notification_logs(
    db: Session,
    alert_record_id: Optional[int] = None,
    channel: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100
):
    query = db.query(models.NotificationLog)
    if alert_record_id:
        query = query.filter(models.NotificationLog.alert_record_id == alert_record_id)
    if channel:
        query = query.filter(models.NotificationLog.channel == channel)
    if status:
        query = query.filter(models.NotificationLog.status == status)
    total = query.count()
    items = query.order_by(models.NotificationLog.sent_at.desc()).offset(skip).limit(limit).all()
    return total, items


def get_notification_log_by_id(db: Session, log_id: int):
    return db.query(models.NotificationLog).filter(models.NotificationLog.id == log_id).first()


def check_duty_conflicts(
    db: Session,
    user_name: str,
    start_time: datetime,
    end_time: datetime,
    exclude_schedule_id: Optional[int] = None
):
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


def create_duty_schedule_with_conflict_check(
    db: Session,
    schedule: schemas.DutyScheduleCreate,
    conflict_strategy: str = "reject"
):
    from .escalation_engine import resolve_duty_conflicts

    if conflict_strategy != "skip":
        resolve_result = resolve_duty_conflicts(db, schedule, strategy=conflict_strategy)
        if not resolve_result["can_create"]:
            return None, resolve_result
    else:
        resolve_result = {"conflicts": [], "resolved": [], "strategy": "skip", "can_create": True}

    db_schedule = models.DutySchedule(**schedule.model_dump())
    db.add(db_schedule)
    db.commit()
    db.refresh(db_schedule)
    return db_schedule, resolve_result


def update_duty_schedule_with_conflict_check(
    db: Session,
    schedule_id: int,
    schedule: schemas.DutyScheduleUpdate,
    conflict_strategy: str = "reject"
):
    from .escalation_engine import resolve_duty_conflicts, check_duty_conflicts

    db_schedule = get_duty_schedule(db, schedule_id)
    if not db_schedule:
        return None, None

    update_data = schedule.model_dump(exclude_unset=True)

    check_user = update_data.get("user_name", db_schedule.user_name)
    check_start = update_data.get("start_time", db_schedule.start_time)
    check_end = update_data.get("end_time", db_schedule.end_time)

    if conflict_strategy != "skip" and ("user_name" in update_data or "start_time" in update_data or "end_time" in update_data):
        conflicts = check_duty_conflicts(
            db, check_user, check_start, check_end, exclude_schedule_id=schedule_id
        )
        if conflicts:
            temp_create = schemas.DutyScheduleCreate(
                user_name=check_user,
                user_email=update_data.get("user_email", db_schedule.user_email),
                user_phone=update_data.get("user_phone", db_schedule.user_phone),
                duty_type=update_data.get("duty_type", db_schedule.duty_type),
                start_time=check_start,
                end_time=check_end,
                team=update_data.get("team", db_schedule.team),
                description=update_data.get("description", db_schedule.description)
            )
            resolve_result = resolve_duty_conflicts(db, temp_create, strategy=conflict_strategy)
            if not resolve_result["can_create"]:
                return None, resolve_result

    for key, value in update_data.items():
        setattr(db_schedule, key, value)

    db.commit()
    db.refresh(db_schedule)
    return db_schedule, {"conflicts": [], "resolved": [], "strategy": conflict_strategy, "can_create": True}

