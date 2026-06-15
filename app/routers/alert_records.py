from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models

router = APIRouter(prefix="/api/alert-records", tags=["告警触发记录"])


@router.post("", response_model=schemas.AlertRecord, summary="创建告警记录")
def create_record(record: schemas.AlertRecordCreate, db: Session = Depends(get_db)):
    existing = crud.get_alert_record_by_alert_id(db, alert_id=record.alert_id)
    if existing:
        raise HTTPException(status_code=400, detail="告警ID已存在")
    if record.escalation_rule_id is not None:
        rule = crud.get_escalation_rule(db, rule_id=record.escalation_rule_id)
        if rule is None:
            raise HTTPException(status_code=400, detail="关联的升级规则不存在")
    return crud.create_alert_record(db=db, record=record)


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
    db: Session = Depends(get_db)
):
    total, items = crud.get_alert_records(
        db, skip=skip, limit=limit, alert_id=alert_id, status=status,
        severity=severity, current_level=current_level,
        start_time=start_time, end_time=end_time
    )
    return {"total": total, "items": items}


@router.get("/{record_id}", response_model=schemas.AlertRecord, summary="获取告警记录详情")
def get_record(record_id: int, db: Session = Depends(get_db)):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return db_record


@router.get("/by-alert-id/{alert_id}", response_model=schemas.AlertRecord, summary="按告警ID获取记录")
def get_record_by_alert_id(alert_id: str, db: Session = Depends(get_db)):
    db_record = crud.get_alert_record_by_alert_id(db, alert_id=alert_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return db_record


@router.put("/{record_id}", response_model=schemas.AlertRecord, summary="更新告警记录")
def update_record(
    record_id: int,
    record: schemas.AlertRecordUpdate,
    db: Session = Depends(get_db)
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
    db: Session = Depends(get_db)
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
    db: Session = Depends(get_db)
):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    if db_record.status == models.AlertStatus.RESOLVED:
        raise HTTPException(status_code=400, detail="告警已解决")
    return crud.resolve_alert(db, record_id=record_id, resolve_data=resolve_data)


@router.post("/{record_id}/escalate", response_model=schemas.AlertRecord, summary="手动升级告警")
def escalate(record_id: int, db: Session = Depends(get_db)):
    db_record = crud.get_alert_record(db, record_id=record_id)
    if db_record is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return crud.escalate_alert(db, record_id=record_id)


@router.post("/check-escalation", summary="批量检查并触发待升级的告警")
def check_and_escalate(db: Session = Depends(get_db)):
    now = datetime.now()
    pending_alerts = crud.get_pending_alerts_needing_escalation(db, now=now)
    
    escalated = []
    for alert in pending_alerts:
        rule = crud.get_escalation_rule(db, rule_id=alert.escalation_rule_id)
        if not rule:
            continue
        
        wait_seconds = rule.wait_minutes * 60
        trigger_time = alert.last_escalated_at or alert.triggered_at
        should_escalate = (now - trigger_time).total_seconds() >= wait_seconds
        
        if should_escalate and alert.status in [models.AlertStatus.PENDING, models.AlertStatus.ESCALATED]:
            escalated_alert = crud.escalate_alert(db, record_id=alert.id)
            escalated.append(escalated_alert.id)
    
    return {
        "message": f"检查完成，共升级 {len(escalated)} 条告警",
        "escalated_ids": escalated
    }


@router.delete("/{record_id}", summary="删除告警记录")
def delete_record(record_id: int, db: Session = Depends(get_db)):
    success = crud.delete_alert_record(db, record_id=record_id)
    if not success:
        raise HTTPException(status_code=404, detail="告警记录不存在")
    return {"message": "删除成功"}
