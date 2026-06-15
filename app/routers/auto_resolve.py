from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models, auth
from ..escalation_engine import AutoResolveEngine
from ..timezone_utils import now_utc

router = APIRouter(prefix="/api/auto-resolve", tags=["自动解决与降级"])


@router.post("/process", response_model=schemas.AutoResolveResponse, summary="执行自动解决与降级检查")
def process_auto_resolve(
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    engine = AutoResolveEngine(db)
    result = engine.check_and_process_all()
    return result


@router.post("/{alert_id}/deescalate", response_model=schemas.EscalationProcessResponse, summary="手动降级")
def manual_deescalate(
    alert_id: int,
    reason: Optional[str] = Query(None, description="降级原因"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    db_alert = crud.get_alert_record(db, record_id=alert_id)
    if db_alert is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")

    engine = AutoResolveEngine(db)
    result = engine.deescalate(db_alert, "manual", reason)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result


@router.post("/{alert_id}/auto-resolve", response_model=schemas.EscalationProcessResponse, summary="手动触发自动解决")
def manual_auto_resolve(
    alert_id: int,
    reason: Optional[str] = Query(None, description="解决原因"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    db_alert = crud.get_alert_record(db, record_id=alert_id)
    if db_alert is None:
        raise HTTPException(status_code=404, detail="告警记录不存在")

    engine = AutoResolveEngine(db)
    result = engine.auto_resolve(db_alert, "manual", reason)

    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["message"])

    return result
