import logging
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from typing import Optional

from .config import settings
from .database import engine, Base

logger = logging.getLogger(__name__)


def get_alembic_config() -> Config:
    config = Config(settings.alembic_config)
    config.set_main_option("sqlalchemy.url", settings.database_url)
    return config


def get_current_revision() -> Optional[str]:
    try:
        with engine.connect() as conn:
            inspector = inspect(conn)
            if "alembic_version" in inspector.get_table_names():
                result = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))
                row = result.fetchone()
                return row[0] if row else None
    except Exception as e:
        logger.warning(f"无法获取当前迁移版本: {e}")
    return None


def get_head_revision() -> Optional[str]:
    try:
        config = get_alembic_config()
        from alembic.script import ScriptDirectory
        script = ScriptDirectory.from_config(config)
        head = script.get_current_head()
        return head
    except Exception as e:
        logger.warning(f"无法获取最新迁移版本: {e}")
    return None


def check_migration_status() -> dict:
    current = get_current_revision()
    head = get_head_revision()
    return {
        "current_revision": current,
        "head_revision": head,
        "is_up_to_date": current == head and current is not None,
        "needs_migration": current != head or current is None
    }


def run_migrations(upgrade_to_head: bool = True) -> bool:
    try:
        config = get_alembic_config()

        if upgrade_to_head:
            command.upgrade(config, "head")
            logger.info("数据库迁移已完成，已升级到最新版本")
        return True
    except Exception as e:
        logger.error(f"数据库迁移失败: {e}")
        return False


def init_database_with_migrations() -> None:
    status = check_migration_status()

    if status["needs_migration"]:
        logger.info(
            f"检测到数据库需要迁移: 当前版本={status['current_revision']}, "
            f"最新版本={status['head_revision']}"
        )
        success = run_migrations(upgrade_to_head=True)
        if not success:
            logger.warning("自动迁移失败，尝试创建表结构...")
            Base.metadata.create_all(bind=engine)
    else:
        logger.info("数据库已为最新版本，无需迁移")
        Base.metadata.create_all(bind=engine)
