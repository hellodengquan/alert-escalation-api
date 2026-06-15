from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models, auth
from ..escalation_engine import EscalationEngine
from ..notifications import notification_service
from ..timezone_utils import now_utc

router = APIRouter(prefix="/api/alert-records", tags=["告警触发记录"])


@router.post("", response_model=schemas.AlertRecord, summary="创建告警记录")
def create_record(
    record: schemas.AlertRecordCreate,
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    existing = crud.get_alert_record_by_alert_id(db, alert_id=record.alert_id)
    if existing:
        raise HTTPException(status_code=400, detail="告警ID已存在")
    if record.escalation_rule_id is not None:
        rule = crud.get_escalation_rule(db, rule_id=record.escalation_rule_id)
        if rule is None:
            raise HTTPException(status_code=400, detail="关联的升级规则不存在")
    db_record = crud.create_alert_record(db=db, record=record)
    rule = crud.get_escalation_rule(db, db_record.escalation_rule_id) if db_record.escalation_rule_id else None
    notification_service.notify_alert_created(db_record, rule)
    return db_record


@router.get("", response_model=schemas.AlertRecordListResponse, summary="查询告警记录列表")
def list_records(
    skip: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(100, ge=1, le=1000, description="每页数量"),
    alert_id: Optional[str] = Query(None, description="告警ID筛选"),
    status: Optional[models.AlertStatus] = Query(None, description="状态筛选"),
    severity: Optional[str] = Query(None, description="严重级别筛选"),
    current_level: Optional[models.EscalationLevel] = Query(None, description="当前升级级别筛选"),
    start_time: Optional[datetime] = Query(None, description="触发开始时间筛选"),
    end_time: Optional[datetime] = Query(None, description="触发结束时间筛选"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    total, items = crud.get_alert_records(
        db, skip=skip, limit=limit, alert_id=alert_id, status=status,
        severity=severity, current_level=current_level,
        start_time=start_time, end_time=end_time
    )
    return {"total": total, "items": items}


@router.get("/{record_id}", response_model=schemas.AlertRecord, summary="获取告警记录详情")
def get_record(
    record_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return db_record


@router.get("/by-alert-id/{alert_id}", response_model=schemas.AlertRecord, summary="按告警ID获取记录")
def get_record_by_alert_id(
    alert_id: str,
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_record = crud.get_alert_record_by_alert_id(db, alert_id=alert_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return db_record


@router.get("/{record_id}/escalation-chain", response_model=schemas.EscalationChainStatus, summary="获取升级链状态")
def get_escalation_chain_status(
    record_id: int,
    display_timezone: Optional[str] = Query(None, description="显示时区，如 America/New_York，默认使用规则时区或系统默认时区"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    engine = EscalationEngine(db)
    return engine.get_escalation_chain_status(db_record, display_timezone=display_timezone)


@router.get("/{record_id}/histories", summary="获取告警升级历史")
def get_alert_histories(
    record_id: int,
    skip: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(50, ge=1, le=500, description="每页数量"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    total, items = crud.get_escalation_history(db, alert_record_id=record_id, skip=skip, limit=limit)
    return {"total": total, "items": items}


@router.get("/{record_id}/notification-logs", summary="获取告警通知日志")
def get_alert_notification_logs(
    record_id: int,
    channel: Optional[str] = Query(None, description="通知渠道筛选: email/slack/sms/webhook"),
    status: Optional[str] = Query(None, description="状态筛选: success/failed"),
    skip: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(50, ge=1, le=500, description="每页数量"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    total, items = crud.get_notification_logs(
        db, alert_record_id=record_id, channel=channel, status=status, skip=skip, limit=limit
    )
    return {"total": total, "items": items}


@router.put("/{record_id}", response_model=schemas.AlertRecord, summary="更新告警记录")
def update_record(
    record_id: int,
    record: schemas.AlertRecordUpdate,
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    if record.escalation_rule_id is not None:
        rule = crud.get_escalation_rule(db, rule_id=record.escalation_rule_id)
        if rule is None:
            raise HTTPException(status_code=400, detail="关联的升级规则不存在")
    db_record = crud.update_alert_record(db, record_id=record_id, record=record)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return db_record


@router.post("/{record_id}/acknowledge", response_model=schemas.AlertRecord, summary="确认告警")
def acknowledge(
    record_id: int,
    ack_data: schemas.AlertRecordAck,
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    if db_record.status not in [models.AlertStatus.PENDING, models.AlertStatus.ESCALATED]:
        raise HTTPException(status_code=400, detail=f"当前状态 {db_record.status} 无法确认")
    return crud.acknowledge_alert(db, record_id=record_id, ack_data=ack_data)


@router.post("/{record_id}/resolve", response_model=schemas.AlertRecord, summary="解决告警")
def resolve(
    record_id: int,
    resolve_data: schemas.AlertRecordResolve,
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    if db_record.status == models.AlertStatus.RESOLVED:
        raise HTTPException(status_code=400, detail="告警已解决")
    result = crud.resolve_alert(db, record_id=record_id, resolve_data=resolve_data)
    notification_service.notify_alert_resolved(db_record, resolve_data.resolved_by)
    return result


@router.post("/{record_id}/escalate", response_model=schemas.EscalationProcessResponse, summary="手动升级告警")
def escalate(
    record_id: int,
    reason: Optional[str] = Query(None, description="升级原因"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")

    engine = EscalationEngine(db)
    result = engine.process_escalation_chain(
        alert=db_record,
        trigger_type="manual",
        reason=reason or "手动触发升级"
    )
    return result


@router.post("/check-escalation", response_model=schemas.BatchEscalationResponse, summary="批量检查并触发待升级的告警")
def check_and_escalate(
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    engine = EscalationEngine(db)
    return engine.check_and_escalate_all()


@router.post("/{record_id}/simulate-timeout", response_model=schemas.EscalationProcessResponse, summary="模拟超时（测试用）")
def simulate_timeout(
    record_id: int,
    simulate_minutes: int = Query(30, ge=1, description="模拟等待分钟数"),
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")

    simulated_now = now_utc() + timedelta(minutes=simulate_minutes)
    engine = EscalationEngine(db)
    result = engine.process_escalation_chain(
        alert=db_record,
        trigger_type="simulated",
        reason=f"模拟超时 {simulate_minutes} 分钟",
        now=simulated_now
    )
    return result


@router.delete("/{record_id}", summary="删除告警记录")
def delete_record(
    record_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    success = crud.delete_alert_record(db, record_id=record_id)
    if not success:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return {"message": "删除成功"}
