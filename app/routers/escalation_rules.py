from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models, auth

router = APIRouter(prefix="/api/escalation-rules", tags=["升级规则"])


@router.post("", response_model=schemas.EscalationRule, summary="创建升级规则")
def create_rule(
    rule: schemas.EscalationRuleCreate,
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    if rule.duty_schedule_id is not None:
        schedule = crud.get_duty_schedule(db, schedule_id=rule.duty_schedule_id)
        if schedule is None:
            raise HTTPException(status_code=400, detail="关联的值班排班不存在")
    return crud.create_escalation_rule(db=db, rule=rule)


@router.get("", response_model=schemas.EscalationRuleListResponse, summary="查询升级规则列表")
def list_rules(
    skip: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(100, ge=1, le=1000, description="每页数量"),
    name: Optional[str] = Query(None, description="规则名称筛选"),
    level: Optional[models.EscalationLevel] = Query(None, description="升级级别筛选"),
    is_active: Optional[int] = Query(None, description="是否启用筛选 1-启用 0-禁用"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    total, items = crud.get_escalation_rules(
        db, skip=skip, limit=limit, name=name, level=level, is_active=is_active
    )
    return {"total": total, "items": items}


@router.get("/active", summary="获取所有启用的升级规则")
def list_active_rules(
    level: Optional[models.EscalationLevel] = Query(None, description="升级级别筛选"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    items = crud.get_active_escalation_rules(db, level=level)
    return {"total": len(items), "items": items}


@router.get("/{rule_id}", response_model=schemas.EscalationRule, summary="获取升级规则详情")
def get_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_rule = crud.get_escalation_rule(db, rule_id=rule_id)
    if db_rule is None:
        raise HTTPException(status_code=404, detail="升级规则不存在")
    return db_rule


@router.put("/{rule_id}", response_model=schemas.EscalationRule, summary="更新升级规则")
def update_rule(
    rule_id: int,
    rule: schemas.EscalationRuleUpdate,
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    if rule.duty_schedule_id is not None:
        schedule = crud.get_duty_schedule(db, schedule_id=rule.duty_schedule_id)
        if schedule is None:
            raise HTTPException(status_code=400, detail="关联的值班排班不存在")
    db_rule = crud.update_escalation_rule(db, rule_id=rule_id, rule=rule)
    if db_rule is None:
        raise HTTPException(status_code=404, detail="升级规则不存在")
    return db_rule


@router.delete("/{rule_id}", summary="删除升级规则")
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    success = crud.delete_escalation_rule(db, rule_id=rule_id)
    if not success:
        raise HTTPException(status_code=404, detail="升级规则不存在")
    return {"message": "删除成功"}
