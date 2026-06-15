from typing import Optional
from fastapi import Depends, HTTPException, status, Header
from sqlalchemy.orm import Session

from .database import get_db
from . import models, auth
from .config import settings


DEFAULT_TENANT_SLUG = "default"


def get_or_create_default_tenant(db: Session) -> models.Tenant:
    tenant = db.query(models.Tenant).filter(
        models.Tenant.slug == DEFAULT_TENANT_SLUG
    ).first()
    if tenant is None:
        tenant = models.Tenant(
            name="Default Tenant",
            slug=DEFAULT_TENANT_SLUG,
            description="默认租户",
            is_active=True
        )
        db.add(tenant)
        db.commit()
        db.refresh(tenant)
    return tenant


async def get_current_tenant_id(
    x_tenant_id: Optional[int] = Header(None, description="租户ID"),
    current_user=Depends(auth.get_current_active_user),
    db: Session = Depends(get_db)
) -> int:
    if x_tenant_id is not None:
        tenant = db.query(models.Tenant).filter(
            models.Tenant.id == x_tenant_id,
            models.Tenant.is_active == True
        ).first()
        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="租户不存在或已禁用"
            )
        return tenant.id

    default_tenant = get_or_create_default_tenant(db)
    return default_tenant.id


class TenantFilter:
    def __init__(self, tenant_id: int):
        self.tenant_id = tenant_id

    def apply(self, query):
        if hasattr(query.column_descriptions[0]['entity'], 'tenant_id'):
            return query.filter(
                query.column_descriptions[0]['entity'].tenant_id == self.tenant_id
            )
        return query
