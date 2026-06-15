from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional, Dict, Any, List
from datetime import datetime
import json
import os


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "告警升级 API"
    environment: str = "development"

    database_url: str = "sqlite:///./alert_escalation.db"

    secret_key: str = "alert-escalation-secret-key-change-in-production"
    access_token_expire_minutes: int = 60 * 24
    algorithm: str = "HS256"

    admin_username: str = "admin"
    admin_password: str = "admin123"
    admin_email: str = "admin@example.com"

    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True
    smtp_from_email: str = "alerts@example.com"

    slack_webhook_url: Optional[str] = None
    slack_channel: str = "#alerts"

    pagerduty_api_key: Optional[str] = None
    pagerduty_default_email: str = "oncall@example.com"
    pagerduty_service_id: Optional[str] = None
    pagerduty_escalation_policy_id: Optional[str] = None

    webhook_signing_secret: str = "webhook-secret-key-change-in-production"

    escalation_check_interval: int = 60
    max_escalation_levels: int = 4

    notification_retry_count: int = 3
    notification_retry_delay_seconds: int = 30

    default_timezone: str = "Asia/Shanghai"

    alembic_config: str = "alembic.ini"

    config_file_path: str = "config.override.json"

    def get_config_dict(self) -> Dict[str, Any]:
        return self.model_dump()

    def reload(self) -> List[Dict[str, Any]]:
        changes = []
        if not os.path.exists(self.config_file_path):
            return changes

        try:
            with open(self.config_file_path, 'r', encoding='utf-8') as f:
                override_config = json.load(f)

            current_config = self.get_config_dict()

            for key, new_value in override_config.items():
                if hasattr(self, key) and key in current_config:
                    old_value = current_config[key]
                    if old_value != new_value:
                        setattr(self, key, new_value)
                        changes.append({
                            "key": key,
                            "old_value": old_value,
                            "new_value": new_value,
                            "changed_at": datetime.now().isoformat()
                        })
        except Exception:
            pass

        return changes

    def save_override(self, key: str, value: Any) -> bool:
        config_data = {}
        if os.path.exists(self.config_file_path):
            try:
                with open(self.config_file_path, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
            except Exception:
                config_data = {}

        config_data[key] = value

        try:
            with open(self.config_file_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False


settings = Settings()


def reload_config() -> List[Dict[str, Any]]:
    return settings.reload()


def update_config(key: str, value: Any) -> bool:
    return settings.save_override(key, value)
