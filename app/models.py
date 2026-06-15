from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Enum, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum as PyEnum

from .database import Base


class DutyType(str, PyEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"
    ON_CALL = "on_call"


class EscalationLevel(str, PyEnum):
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    MANAGER = "MANAGER"


class AlertStatus(str, PyEnum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class Role(str, PyEnum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    slug = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text)
    settings = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    duty_schedules = relationship("DutySchedule", back_populates="tenant")
    escalation_rules = relationship("EscalationRule", back_populates="tenant")
    alert_records = relationship("AlertRecord", back_populates="tenant")
    users = relationship("User", back_populates="tenant")


class DutySchedule(Base):
    __tablename__ = "duty_schedules"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    user_name = Column(String(100), nullable=False, index=True)
    user_email = Column(String(200), nullable=False)
    user_phone = Column(String(50))
    duty_type = Column(Enum(DutyType), nullable=False, default=DutyType.PRIMARY)
    start_time = Column(DateTime, nullable=False, index=True)
    end_time = Column(DateTime, nullable=False, index=True)
    team = Column(String(100), index=True)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tenant = relationship("Tenant", back_populates="duty_schedules")
    escalation_rules = relationship("EscalationRule", back_populates="duty_schedule")


class EscalationRule(Base):
    __tablename__ = "escalation_rules"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False, index=True)
    description = Column(Text)
    level = Column(Enum(EscalationLevel), nullable=False, default=EscalationLevel.L1)
    wait_minutes = Column(Integer, nullable=False, default=15)
    duty_schedule_id = Column(Integer, ForeignKey("duty_schedules.id"))
    notify_email = Column(String(200))
    notify_phone = Column(String(50))
    notify_webhook = Column(String(500))
    notify_pagerduty = Column(Boolean, default=False)
    respect_business_hours = Column(Boolean, default=False)
    timezone = Column(String(50))
    is_active = Column(Integer, default=1)
    priority = Column(Integer, default=0)
    auto_resolve_timeout = Column(Integer)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tenant = relationship("Tenant", back_populates="escalation_rules")
    duty_schedule = relationship("DutySchedule", back_populates="escalation_rules")
    alert_records = relationship("AlertRecord", back_populates="escalation_rule")


class AlertRecord(Base):
    __tablename__ = "alert_records"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    alert_id = Column(String(100), unique=True, nullable=False, index=True)
    title = Column(String(500), nullable=False)
    severity = Column(String(50), nullable=False, index=True)
    source = Column(String(100))
    status = Column(Enum(AlertStatus), nullable=False, default=AlertStatus.PENDING, index=True)
    triggered_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    acknowledged_at = Column(DateTime(timezone=True))
    acknowledged_by = Column(String(100))
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(String(100))
    escalation_rule_id = Column(Integer, ForeignKey("escalation_rules.id"))
    current_level = Column(Enum(EscalationLevel), default=EscalationLevel.L1)
    escalation_count = Column(Integer, default=0)
    last_escalated_at = Column(DateTime(timezone=True))
    auto_resolve_at = Column(DateTime(timezone=True))
    auto_resolved = Column(Boolean, default=False)
    details = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tenant = relationship("Tenant", back_populates="alert_records")
    escalation_rule = relationship("EscalationRule", back_populates="alert_records")
    escalation_histories = relationship("EscalationHistory", back_populates="alert_record")
    notification_logs = relationship("NotificationLog", back_populates="alert_record")


class EscalationHistory(Base):
    __tablename__ = "escalation_histories"

    id = Column(Integer, primary_key=True, index=True)
    alert_record_id = Column(Integer, ForeignKey("alert_records.id"), nullable=False, index=True)
    from_level = Column(Enum(EscalationLevel), nullable=False)
    to_level = Column(Enum(EscalationLevel), nullable=False)
    triggered_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    trigger_type = Column(String(50), nullable=False)
    reason = Column(Text)
    wait_minutes = Column(Integer)
    actual_wait_seconds = Column(Integer)
    notified_duty_schedule_id = Column(Integer, ForeignKey("duty_schedules.id"))
    notified_user_name = Column(String(100))
    notified_user_email = Column(String(200))
    notified_user_phone = Column(String(50))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    alert_record = relationship("AlertRecord", back_populates="escalation_histories")


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    alert_record_id = Column(Integer, ForeignKey("alert_records.id"), nullable=False, index=True)
    channel = Column(String(50), nullable=False, index=True)
    target = Column(String(500), nullable=False)
    subject = Column(String(500))
    content = Column(Text)
    status = Column(String(50), nullable=False)
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    sent_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    alert_record = relationship("AlertRecord", back_populates="notification_logs")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(Role), nullable=False, default=Role.VIEWER)
    email = Column(String(200))
    full_name = Column(String(100))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tenant = relationship("Tenant", back_populates="users")
