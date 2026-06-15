from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List

from .models import DutyType, EscalationLevel, AlertStatus


class DutyScheduleBase(BaseModel):
    user_name: str = Field(..., min_length=1, max_length=100, description="值班人员姓名")
    user_email: str = Field(..., max_length=200, description="值班人员邮箱")
    user_phone: Optional[str] = Field(None, max_length=50, description="值班人员电话")
    duty_type: DutyType = Field(DutyType.PRIMARY, description="值班类型")
    start_time: datetime = Field(..., description="值班开始时间")
    end_time: datetime = Field(..., description="值班结束时间")
    team: Optional[str] = Field(None, max_length=100, description="所属团队")
    description: Optional[str] = Field(None, description="备注说明")


class DutyScheduleCreate(DutyScheduleBase):
    pass


class DutyScheduleUpdate(BaseModel):
    user_name: Optional[str] = Field(None, min_length=1, max_length=100)
    user_email: Optional[str] = Field(None, max_length=200)
    user_phone: Optional[str] = Field(None, max_length=50)
    duty_type: Optional[DutyType] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    team: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None


class DutySchedule(DutyScheduleBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DutyScheduleListResponse(BaseModel):
    total: int
    items: List[DutySchedule]


class EscalationRuleBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, description="规则名称")
    description: Optional[str] = Field(None, description="规则描述")
    level: EscalationLevel = Field(EscalationLevel.L1, description="升级级别")
    wait_minutes: int = Field(15, ge=1, description="等待升级时间(分钟)")
    duty_schedule_id: Optional[int] = Field(None, description="关联值班排班ID")
    notify_email: Optional[str] = Field(None, max_length=200, description="通知邮箱")
    notify_phone: Optional[str] = Field(None, max_length=50, description="通知电话")
    notify_webhook: Optional[str] = Field(None, max_length=500, description="通知Webhook地址")
    is_active: int = Field(1, description="是否启用 1-启用 0-禁用")
    priority: int = Field(0, description="优先级")


class EscalationRuleCreate(EscalationRuleBase):
    pass


class EscalationRuleUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    level: Optional[EscalationLevel] = None
    wait_minutes: Optional[int] = Field(None, ge=1)
    duty_schedule_id: Optional[int] = None
    notify_email: Optional[str] = Field(None, max_length=200)
    notify_phone: Optional[str] = Field(None, max_length=50)
    notify_webhook: Optional[str] = Field(None, max_length=500)
    is_active: Optional[int] = None
    priority: Optional[int] = None


class EscalationRule(EscalationRuleBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    duty_schedule: Optional[DutySchedule] = None

    class Config:
        from_attributes = True


class EscalationRuleListResponse(BaseModel):
    total: int
    items: List[EscalationRule]


class AlertRecordBase(BaseModel):
    alert_id: str = Field(..., min_length=1, max_length=100, description="告警唯一标识")
    title: str = Field(..., min_length=1, max_length=500, description="告警标题")
    severity: str = Field(..., max_length=50, description="告警严重级别")
    source: Optional[str] = Field(None, max_length=100, description="告警来源")
    status: AlertStatus = Field(AlertStatus.PENDING, description="告警状态")
    escalation_rule_id: Optional[int] = Field(None, description="关联升级规则ID")
    current_level: Optional[EscalationLevel] = Field(EscalationLevel.L1, description="当前升级级别")
    details: Optional[str] = Field(None, description="告警详情")


class AlertRecordCreate(AlertRecordBase):
    triggered_at: Optional[datetime] = Field(None, description="触发时间")


class AlertRecordUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    severity: Optional[str] = Field(None, max_length=50)
    source: Optional[str] = Field(None, max_length=100)
    status: Optional[AlertStatus] = None
    escalation_rule_id: Optional[int] = None
    current_level: Optional[EscalationLevel] = None
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = Field(None, max_length=100)
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = Field(None, max_length=100)
    escalation_count: Optional[int] = None
    last_escalated_at: Optional[datetime] = None
    details: Optional[str] = None


class AlertRecordAck(BaseModel):
    acknowledged_by: str = Field(..., max_length=100, description="确认人")


class AlertRecordResolve(BaseModel):
    resolved_by: str = Field(..., max_length=100, description="解决人")


class AlertRecord(AlertRecordBase):
    id: int
    triggered_at: datetime
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = None
    escalation_count: int = 0
    last_escalated_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    escalation_rule: Optional[EscalationRule] = None

    class Config:
        from_attributes = True


class AlertRecordListResponse(BaseModel):
    total: int
    items: List[AlertRecord]


class EscalationTriggerRequest(BaseModel):
    alert_id: str = Field(..., description="告警ID")
