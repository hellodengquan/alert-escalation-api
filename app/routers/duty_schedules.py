from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models, auth

router = APIRouter(prefix="/api/duty-schedules", tags=["值班排班"])


@router.post("", response_model=schemas.DutySchedule, summary="创建值班排班")
def create_schedule(
    schedule: schemas.DutyScheduleCreate,
    conflict_strategy: str = Query("reject", description="冲突解决策略: reject/keep_newest/keep_existing/skip"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    if schedule.start_time >= schedule.end_time:
        raise HTTPException(status_code=400, detail="开始时间必须早于结束时间")

    db_schedule, resolve_result = crud.create_duty_schedule_with_conflict_check(
        db=db, schedule=schedule, conflict_strategy=conflict_strategy
    )
    if db_schedule is None:
        conflicts_data = []
        for c in resolve_result.get("conflicts", []):
            if hasattr(c, "id"):
                conflicts_data.append({
                    "id": c.id,
                    "start_time": c.start_time.isoformat() if c.start_time else None,
                    "end_time": c.end_time.isoformat() if c.end_time else None,
                    "duty_type": c.duty_type.value if hasattr(c.duty_type, "value") else str(c.duty_type)
                })
            else:
                conflicts_data.append(c)
        raise HTTPException(
            status_code=409,
            detail={
                "message": resolve_result.get("message", "存在排班冲突"),
                "conflicts": conflicts_data,
                "strategy": conflict_strategy
            }
        )
    return db_schedule


@router.post("/create-with-resolve", summary="创建排班并返回冲突解决详情")
def create_schedule_with_resolve(
    schedule: schemas.DutyScheduleCreate,
    conflict_strategy: str = Query("keep_newest", description="冲突解决策略: reject/keep_newest/keep_existing/skip"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    if schedule.start_time >= schedule.end_time:
        raise HTTPException(status_code=400, detail="开始时间必须早于结束时间")

    db_schedule, resolve_result = crud.create_duty_schedule_with_conflict_check(
        db=db, schedule=schedule, conflict_strategy=conflict_strategy
    )
    if db_schedule is None:
        return resolve_result
    return {
        "schedule": db_schedule,
        "conflict_resolution": resolve_result
    }


@router.get("/check-conflicts", response_model=schemas.DutyConflictCheckResponse, summary="检查排班冲突")
def check_conflicts(
    user_name: str = Query(..., description="值班人员姓名"),
    start_time: datetime = Query(..., description="排班开始时间"),
    end_time: datetime = Query(..., description="排班结束时间"),
    exclude_schedule_id: Optional[int] = Query(None, description="排除的排班ID"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    if start_time >= end_time:
        raise HTTPException(status_code=400, detail="开始时间必须早于结束时间")

    conflicts = crud.check_duty_conflicts(
        db, user_name=user_name, start_time=start_time,
        end_time=end_time, exclude_schedule_id=exclude_schedule_id
    )
    return {
        "conflicts": conflicts,
        "has_conflict": len(conflicts) > 0
    }


@router.post("/resolve-conflicts", response_model=schemas.DutyConflictResolveResponse, summary="预演冲突解决")
def resolve_conflicts(
    schedule: schemas.DutyScheduleCreate,
    strategy: str = Query("reject", description="冲突解决策略: reject/keep_newest/keep_existing"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    from ..escalation_engine import resolve_duty_conflicts
    return resolve_duty_conflicts(db, schedule, strategy=strategy)


@router.get("", response_model=schemas.DutyScheduleListResponse, summary="查询值班排班列表")
def list_schedules(
    skip: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(100, ge=1, le=1000, description="每页数量"),
    user_name: Optional[str] = Query(None, description="值班人姓名筛选"),
    team: Optional[str] = Query(None, description="团队筛选"),
    duty_type: Optional[models.DutyType] = Query(None, description="值班类型筛选"),
    start_time: Optional[datetime] = Query(None, description="开始时间筛选"),
    end_time: Optional[datetime] = Query(None, description="结束时间筛选"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    total, items = crud.get_duty_schedules(
        db, skip=skip, limit=limit, user_name=user_name, team=team,
        duty_type=duty_type, start_time=start_time, end_time=end_time
    )
    return {"total": total, "items": items}


@router.get("/current", summary="查询当前值班人员")
def get_current_duty(
    at_time: Optional[datetime] = Query(None, description="查询指定时间的值班人员，默认为当前时间"),
    team: Optional[str] = Query(None, description="团队筛选"),
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    items = crud.get_current_on_duty(db, at_time=at_time, team=team)
    return {"total": len(items), "items": items}


@router.get("/{schedule_id}", response_model=schemas.DutySchedule, summary="获取值班排班详情")
def get_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_schedule = crud.get_duty_schedule(db, schedule_id=schedule_id)
    if db_schedule is None:
        raise HTTPException(status_code=404, detail="值班排班不存在")
    return db_schedule


@router.put("/{schedule_id}", response_model=schemas.DutySchedule, summary="更新值班排班")
def update_schedule(
    schedule_id: int,
    schedule: schemas.DutyScheduleUpdate,
    conflict_strategy: str = Query("reject", description="冲突解决策略: reject/keep_newest/keep_existing/skip"),
    db: Session = Depends(get_db),
    _=Depends(auth.operator_required)
):
    db_schedule, resolve_result = crud.update_duty_schedule_with_conflict_check(
        db, schedule_id=schedule_id, schedule=schedule, conflict_strategy=conflict_strategy
    )
    if db_schedule is None and resolve_result is None:
        raise HTTPException(status_code=404, detail="值班排班不存在")
    if db_schedule is None:
        conflicts_data = []
        for c in resolve_result.get("conflicts", []):
            if hasattr(c, "id"):
                conflicts_data.append({
                    "id": c.id,
                    "start_time": c.start_time.isoformat() if c.start_time else None,
                    "end_time": c.end_time.isoformat() if c.end_time else None,
                    "duty_type": c.duty_type.value if hasattr(c.duty_type, "value") else str(c.duty_type)
                })
            else:
                conflicts_data.append(c)
        raise HTTPException(
            status_code=409,
            detail={
                "message": resolve_result.get("message", "存在排班冲突"),
                "conflicts": conflicts_data,
                "strategy": conflict_strategy
            }
        )
    return db_schedule


@router.delete("/{schedule_id}", summary="删除值班排班")
def delete_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    success = crud.delete_duty_schedule(db, schedule_id=schedule_id)
    if not success:
        raise HTTPException(status_code=404, detail="值班排班不存在")
    return {"message": "删除成功"}
