from pydantic import BaseModel, Field
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from .models import DutyType, EscalationLevel, AlertStatus, Role


class TenantBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="租户名称")
    slug: str = Field(..., min_length=1, max_length=50, description="租户标识(URL安全)")
    description: Optional[str] = Field(None, description="描述")
    settings: Optional[Dict[str, Any]] = Field(None, description="租户配置")
    is_active: bool = Field(True, description="是否启用")


class TenantCreate(TenantBase):
    pass


class TenantUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    slug: Optional[str] = Field(None, min_length=1, max_length=50)
    description: Optional[str] = None
    settings: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class Tenant(TenantBase):
    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class TenantListResponse(BaseModel):
    total: int
    items: List[Tenant]


class DutyScheduleBase(BaseModel):
    tenant_id: int = Field(..., description="租户ID")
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
    tenant_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DutyScheduleListResponse(BaseModel):
    total: int
    items: List[DutySchedule]


class EscalationRuleBase(BaseModel):
    tenant_id: int = Field(..., description="租户ID")
    name: str = Field(..., min_length=1, max_length=200, description="规则名称")
    description: Optional[str] = Field(None, description="规则描述")
    level: EscalationLevel = Field(EscalationLevel.L1, description="升级级别")
    wait_minutes: int = Field(15, ge=1, description="等待升级时间(分钟)")
    duty_schedule_id: Optional[int] = Field(None, description="关联值班排班ID")
    notify_email: Optional[str] = Field(None, max_length=200, description="通知邮箱")
    notify_phone: Optional[str] = Field(None, max_length=50, description="通知电话")
    notify_webhook: Optional[str] = Field(None, max_length=500, description="通知Webhook地址")
    notify_pagerduty: bool = Field(False, description="是否启用PagerDuty通知")
    respect_business_hours: bool = Field(False, description="是否仅工作时间计时")
    timezone: Optional[str] = Field(None, max_length=50, description="时区，如 Asia/Shanghai")
    is_active: int = Field(1, description="是否启用 1-启用 0-禁用")
    priority: int = Field(0, description="优先级")
    auto_resolve_timeout: Optional[int] = Field(None, description="自动解决超时时间(分钟)")


class EscalationRuleCreate(EscalationRuleBase):
    pass


class EscalationRuleUpdate(BaseModel):
    tenant_id: Optional[int] = None
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    level: Optional[EscalationLevel] = None
    wait_minutes: Optional[int] = Field(None, ge=1)
    duty_schedule_id: Optional[int] = None
    notify_email: Optional[str] = Field(None, max_length=200)
    notify_phone: Optional[str] = Field(None, max_length=50)
    notify_webhook: Optional[str] = Field(None, max_length=500)
    notify_pagerduty: Optional[bool] = None
    respect_business_hours: Optional[bool] = None
    timezone: Optional[str] = Field(None, max_length=50)
    is_active: Optional[int] = None
    priority: Optional[int] = None
    auto_resolve_timeout: Optional[int] = None


class EscalationRule(EscalationRuleBase):
    id: int
    tenant_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    duty_schedule: Optional[DutySchedule] = None

    class Config:
        from_attributes = True


class EscalationRuleListResponse(BaseModel):
    total: int
    items: List[EscalationRule]


class AlertRecordBase(BaseModel):
    tenant_id: int = Field(..., description="租户ID")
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
    tenant_id: Optional[int] = None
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
    auto_resolve_at: Optional[datetime] = None
    auto_resolved: Optional[bool] = None
    details: Optional[str] = None


class AlertRecordAck(BaseModel):
    acknowledged_by: str = Field(..., max_length=100, description="确认人")


class AlertRecordResolve(BaseModel):
    resolved_by: str = Field(..., max_length=100, description="解决人")


class AlertRecord(AlertRecordBase):
    id: int
    tenant_id: int
    triggered_at: datetime
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = None
    escalation_count: int = 0
    last_escalated_at: Optional[datetime] = None
    auto_resolve_at: Optional[datetime] = None
    auto_resolved: bool = False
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


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100, description="用户名")
    password: str = Field(..., min_length=1, max_length=100, description="密码")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    role: Role
    username: str


class CurrentUserResponse(BaseModel):
    username: str
    role: Role
    email: str


class DutyConflictItem(BaseModel):
    id: int
    start_time: datetime
    end_time: datetime
    duty_type: DutyType


class DutyConflictResolveRequest(BaseModel):
    strategy: str = Field("keep_newest", description="冲突解决策略: keep_newest/reject/keep_existing")


class DutyConflictCheckResponse(BaseModel):
    conflicts: List[DutyConflictItem]
    has_conflict: bool


class DutyConflictResolveResponse(BaseModel):
    conflicts: List[DutyConflictItem]
    resolved: List[Dict[str, Any]]
    strategy: str
    can_create: bool
    message: Optional[str] = None


class EscalationHistoryBase(BaseModel):
    alert_record_id: int
    from_level: EscalationLevel
    to_level: EscalationLevel
    trigger_type: str
    reason: Optional[str] = None
    wait_minutes: Optional[int] = None
    actual_wait_seconds: Optional[int] = None
    notified_user_name: Optional[str] = None
    notified_user_email: Optional[str] = None
    notified_user_phone: Optional[str] = None


class EscalationHistory(EscalationHistoryBase):
    id: int
    triggered_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


class NotificationLogBase(BaseModel):
    alert_record_id: int
    channel: str
    target: str
    subject: Optional[str] = None
    content: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    retry_count: int = 0


class NotificationLog(NotificationLogBase):
    id: int
    sent_at: datetime

    class Config:
        from_attributes = True


class NotificationResult(BaseModel):
    success: bool
    message: str
    channel: str
    timestamp: datetime


class EscalationChainStatus(BaseModel):
    alert_id: str
    current_level: Optional[EscalationLevel]
    next_level: Any
    status: AlertStatus
    escalation_count: int
    actual_wait_seconds: int
    wait_threshold_seconds: int
    remaining_seconds: int
    will_escalate_at: Optional[datetime] = None
    will_escalate_at_local: Optional[str] = None
    display_timezone: Optional[str] = None
    respect_business_hours: Optional[bool] = None
    current_rule: Optional[Dict[str, Any]] = None
    next_rule: Optional[Dict[str, Any]] = None
    history_count: int
    histories: List[Dict[str, Any]]


class EscalationProcessResponse(BaseModel):
    success: bool
    message: str
    alert_id: str
    from_level: Optional[EscalationLevel] = None
    to_level: Optional[EscalationLevel] = None
    escalation_count: Optional[int] = None
    trigger_type: Optional[str] = None
    notifications: Optional[List[NotificationResult]] = None


class BatchEscalationResponse(BaseModel):
    total_checked: int
    total_escalated: int
    escalations: List[EscalationProcessResponse]
    checked_at: datetime


class WebhookTestRequest(BaseModel):
    url: str = Field(..., description="Webhook 测试地址")


class NotificationChannelStatus(BaseModel):
    channel: str
    configured: bool
    enabled: bool


class SystemInfoResponse(BaseModel):
    version: str
    default_timezone: str
    notification_channels: List[NotificationChannelStatus]
    database_migration_head: Optional[str] = None


class SLAMetric(BaseModel):
    name: str
    value: float
    unit: str
    target: Optional[float] = None
    achieved: Optional[bool] = None


class SLAAlertStats(BaseModel):
    total: int
    pending: int
    acknowledged: int
    escalated: int
    resolved: int
    closed: int
    auto_resolved: int


class SLAResponseTime(BaseModel):
    avg_acknowledge_seconds: Optional[float] = None
    avg_resolve_seconds: Optional[float] = None
    median_acknowledge_seconds: Optional[float] = None
    median_resolve_seconds: Optional[float] = None
    p95_acknowledge_seconds: Optional[float] = None
    p95_resolve_seconds: Optional[float] = None


class SLAEscalationStats(BaseModel):
    total_escalated: int
    escalation_rate: float
    avg_escalation_count: float
    max_escalation_count: int


class SLADashboardResponse(BaseModel):
    period_start: datetime
    period_end: datetime
    tenant_id: Optional[int] = None
    alert_stats: SLAAlertStats
    response_time: SLAResponseTime
    escalation_stats: SLAEscalationStats
    sla_metrics: List[SLAMetric]
    alerts_by_severity: Dict[str, int]
    alerts_by_source: Dict[str, int]
    top_escalated_rules: List[Dict[str, Any]]


class ConfigReloadResponse(BaseModel):
    success: bool
    message: str
    reloaded_at: datetime
    changes: List[Dict[str, Any]]


class AutoResolveResponse(BaseModel):
    success: bool
    message: str
    total_checked: int
    auto_resolved_count: int
    auto_downgraded_count: int
    resolved_alerts: List[Dict[str, Any]]
    downgraded_alerts: List[Dict[str, Any]]


class DeEscalationHistory(BaseModel):
    id: int
    alert_record_id: int
    from_level: EscalationLevel
    to_level: EscalationLevel
    triggered_at: datetime
    trigger_type: str
    reason: Optional[str] = None
    created_at: datetime
