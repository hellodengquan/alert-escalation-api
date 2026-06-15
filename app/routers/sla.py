from fastapi import APIRouter, Depends, Query
from typing import Optional

from ..database import get_db
from .. import schemas, auth
from ..sla_monitor import SLAMonitor, get_sla_monitor

router = APIRouter(prefix="/api/sla", tags=["SLA 监控"])


@router.get("/dashboard", response_model=schemas.SLADashboardResponse, summary="SLA 仪表盘")
def get_sla_dashboard(
    period_hours: int = Query(24, ge=1, le=720, description="统计周期(小时)"),
    tenant_id: Optional[int] = Query(None, description="租户ID，不指定则返回所有租户"),
    sla_monitor=Depends(get_sla_monitor),
    _=Depends(auth.viewer_required)
):
    metrics = sla_monitor.calculate_sla_metrics(
        tenant_id=tenant_id,
        period_hours=period_hours
    )
    return metrics
