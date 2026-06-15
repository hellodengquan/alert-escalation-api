from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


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

    escalation_check_interval: int = 60
    max_escalation_levels: int = 4

    notification_retry_count: int = 3
    notification_retry_delay_seconds: int = 30


settings = Settings()
