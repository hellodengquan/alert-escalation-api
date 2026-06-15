from fastapi import APIRouter

from .auth import router as auth_router
from .duty_schedules import router as duty_schedules_router
from .escalation_rules import router as escalation_rules_router
from .alert_records import router as alert_records_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(duty_schedules_router)
api_router.include_router(escalation_rules_router)
api_router.include_router(alert_records_router)
