from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .database import engine, Base, SessionLocal
from . import models
from . import auth
from .routers import api_router
from .routers import tenants, sla, auto_resolve, config as config_router
from .config import settings
from .migrations import check_migration_status, init_database_with_migrations
from .notifications import notification_service, verify_webhook_signature
from . import schemas
from .tenant import get_or_create_default_tenant

init_database_with_migrations()


def init_default_tenant():
    db = SessionLocal()
    try:
        get_or_create_default_tenant(db)
    finally:
        db.close()


init_default_tenant()

app = FastAPI(
    title="告警升级 API",
    description="超时告警无人响应时的升级通知系统 - 值班排班管理、升级规则配置、告警触发记录、多租户隔离、SLA监控",
    version="1.2.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(tenants.router)
app.include_router(sla.router)
app.include_router(auto_resolve.router)
app.include_router(config_router.router)


@app.get("/health", tags=["系统"])
def health_check():
    return {"status": "healthy", "message": "告警升级 API 服务运行正常"}


@app.get("/api/system/info", response_model=schemas.SystemInfoResponse, tags=["系统"])
def get_system_info(_=Depends(auth.admin_required)):
    migration_status = check_migration_status()

    channels = [
        {
            "channel": "email",
            "configured": settings.smtp_host is not None,
            "enabled": True
        },
        {
            "channel": "slack",
            "configured": settings.slack_webhook_url is not None,
            "enabled": True
        },
        {
            "channel": "sms",
            "configured": False,
            "enabled": True
        },
        {
            "channel": "webhook",
            "configured": True,
            "enabled": True
        },
        {
            "channel": "pagerduty",
            "configured": settings.pagerduty_api_key is not None,
            "enabled": True
        }
    ]

    return {
        "version": app.version,
        "default_timezone": settings.default_timezone,
        "notification_channels": channels,
        "database_migration_head": migration_status["head_revision"]
    }


@app.post("/api/system/migrate", tags=["系统"])
def run_database_migration(_=Depends(auth.admin_required)):
    from .migrations import run_migrations, check_migration_status
    success = run_migrations(upgrade_to_head=True)
    status = check_migration_status()
    return {
        "success": success,
        "current_revision": status["current_revision"],
        "head_revision": status["head_revision"],
        "is_up_to_date": status["is_up_to_date"]
    }


@app.get("/api/system/migration-status", tags=["系统"])
def get_migration_status(_=Depends(auth.admin_required)):
    from .migrations import check_migration_status
    return check_migration_status()


@app.post("/api/notifications/test/pagerduty", tags=["通知测试"])
def test_pagerduty_notification(_=Depends(auth.admin_required)):
    result = notification_service.send_test_pagerduty()
    return {
        "success": result.success,
        "message": result.message,
        "channel": result.channel,
        "response_code": result.response_code,
        "retry_count": result.retry_count
    }


@app.post("/api/notifications/test/webhook", tags=["通知测试"])
def test_webhook_notification(
    request: schemas.WebhookTestRequest,
    _=Depends(auth.admin_required)
):
    result = notification_service.send_test_webhook(request.url)
    return {
        "success": result.success,
        "message": result.message,
        "channel": result.channel,
        "url": request.url,
        "response_code": result.response_code,
        "retry_count": result.retry_count
    }


@app.post("/api/notifications/verify-webhook-signature", tags=["通知工具"])
def verify_webhook(
    payload: dict,
    signature: str,
    timestamp: int,
    _=Depends(auth.admin_required)
):
    valid = verify_webhook_signature(payload, signature, timestamp)
    return {
        "valid": valid,
        "timestamp": timestamp,
        "signature_provided": signature
    }

