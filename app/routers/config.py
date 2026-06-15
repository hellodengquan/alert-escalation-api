from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional, Dict, Any

from .. import schemas, auth
from ..config import reload_config, update_config, settings
from ..timezone_utils import now_utc

router = APIRouter(prefix="/api/config", tags=["配置管理"])


@router.get("", summary="获取当前配置")
def get_config(
    _=Depends(auth.admin_required)
):
    config_dict = settings.get_config_dict()
    sensitive_keys = ["secret_key", "smtp_password", "pagerduty_api_key", "webhook_signing_secret", "admin_password"]
    for key in sensitive_keys:
        if key in config_dict:
            config_dict[key] = "***"
    return config_dict


@router.post("/reload", response_model=schemas.ConfigReloadResponse, summary="重新加载配置")
def reload_config_endpoint(
    _=Depends(auth.admin_required)
):
    changes = reload_config()
    return {
        "success": True,
        "message": f"配置已重新加载，{len(changes)} 项变更",
        "reloaded_at": now_utc(),
        "changes": changes
    }


@router.put("/{key}", summary="更新配置项")
def update_config_endpoint(
    key: str,
    value: Any,
    _=Depends(auth.admin_required)
):
    if not hasattr(settings, key):
        raise HTTPException(status_code=404, detail=f"配置项 {key} 不存在")

    success = update_config(key, value)
    if not success:
        raise HTTPException(status_code=500, detail="配置更新失败")

    changes = reload_config()

    return {
        "success": True,
        "message": f"配置项 {key} 已更新",
        "key": key,
        "value": value,
        "changes": changes
    }
