from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models

router = APIRouter(prefix="/api/duty-schedules", tags=["值班排班"])


@router.post("", response_model=schemas.DutySchedule, summary="创建值班排班")
def create_schedule(schedule: schemas.DutyScheduleCreate, db: Session = Depends(get_db)):
    if schedule.start_time >= schedule.end_time:
        raise HTTPException(status_code=400, detail="开始时间必须早于结束时间")
    return crud.create_duty_schedule(db=db, schedule=schedule)


@router.get("", response_model=schemas.DutyScheduleListResponse, summary="查询值班排班列表")
def list_schedules(
    skip: int = Query(0, ge=0, description="偏移量"),
    limit: int = Query(100, ge=1, le=1000, description="每页数量"),
    user_name: Optional[str] = Query(None, description="值班人姓名筛选"),
    team: Optional[str] = Query(None, description="团队筛选"),
    duty_type: Optional[models.DutyType] = Query(None, description="值班类型筛选"),
    start_time: Optional[datetime] = Query(None, description="开始时间筛选"),
    end_time: Optional[datetime] = Query(None, description="结束时间筛选"),
    db: Session = Depends(get_db)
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
    db: Session = Depends(get_db)
):
    items = crud.get_current_on_duty(db, at_time=at_time, team=team)
    return {"total": len(items), "items": items}


@router.get("/{schedule_id}", response_model=schemas.DutySchedule, summary="获取值班排班详情")
def get_schedule(schedule_id: int, db: Session = Depends(get_db)):
    db_schedule = crud.get_duty_schedule(db, schedule_id=schedule_id)
    if db_schedule is None:
        raise HTTPException(status_code=404, detail="值班排班不存在")
    return db_schedule


@router.put("/{schedule_id}", response_model=schemas.DutySchedule, summary="更新值班排班")
def update_schedule(
    schedule_id: int,
    schedule: schemas.DutyScheduleUpdate,
    db: Session = Depends(get_db)
):
    db_schedule = crud.update_duty_schedule(db, schedule_id=schedule_id, schedule=schedule)
    if db_schedule is None:
        raise HTTPException(status_code=404, detail="值班排班不存在")
    return db_schedule


@router.delete("/{schedule_id}", summary="删除值班排班")
def delete_schedule(schedule_id: int, db: Session = Depends(get_db)):
    success = crud.delete_duty_schedule(db, schedule_id=schedule_id)
    if not success:
        raise HTTPException(status_code=404, detail="值班排班不存在")
    return {"message": "删除成功"}
