from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional

from ..database import get_db
from .. import schemas, crud, models, auth

router = APIRouter(prefix="/api/tenants", tags=["租户管理"])


@router.get("", response_model=schemas.TenantListResponse, summary="获取租户列表")
def list_tenants(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    query = db.query(models.Tenant)
    if is_active is not None:
        query = query.filter(models.Tenant.is_active == is_active)

    total = query.count()
    items = query.order_by(models.Tenant.id.desc()).offset(skip).limit(limit).all()

    return {"total": total, "items": items}


@router.post("", response_model=schemas.Tenant, summary="创建租户")
def create_tenant(
    tenant: schemas.TenantCreate,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    existing = db.query(models.Tenant).filter(
        (models.Tenant.name == tenant.name) | (models.Tenant.slug == tenant.slug)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="租户名称或标识已存在")

    db_tenant = models.Tenant(
        name=tenant.name,
        slug=tenant.slug,
        description=tenant.description,
        settings=tenant.settings.model_dump_json() if tenant.settings else None,
        is_active=tenant.is_active
    )
    db.add(db_tenant)
    db.commit()
    db.refresh(db_tenant)
    return db_tenant


@router.get("/{tenant_id}", response_model=schemas.Tenant, summary="获取租户详情")
def get_tenant(
    tenant_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.viewer_required)
):
    db_tenant = db.query(models.Tenant).filter(models.Tenant.id == tenant_id).first()
    if db_tenant is None:
        raise HTTPException(status_code=404, detail="租户不存在")
    return db_tenant


@router.put("/{tenant_id}", response_model=schemas.Tenant, summary="更新租户")
def update_tenant(
    tenant_id: int,
    tenant: schemas.TenantUpdate,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    db_tenant = db.query(models.Tenant).filter(models.Tenant.id == tenant_id).first()
    if db_tenant is None:
        raise HTTPException(status_code=404, detail="租户不存在")

    if tenant.name is not None:
        db_tenant.name = tenant.name
    if tenant.slug is not None:
        existing = db.query(models.Tenant).filter(
            models.Tenant.slug == tenant.slug,
            models.Tenant.id != tenant_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="租户标识已存在")
        db_tenant.slug = tenant.slug
    if tenant.description is not None:
        db_tenant.description = tenant.description
    if tenant.settings is not None:
        db_tenant.settings = tenant.settings.model_dump_json()
    if tenant.is_active is not None:
        db_tenant.is_active = tenant.is_active

    db.commit()
    db.refresh(db_tenant)
    return db_tenant


@router.delete("/{tenant_id}", summary="删除租户")
def delete_tenant(
    tenant_id: int,
    db: Session = Depends(get_db),
    _=Depends(auth.admin_required)
):
    db_tenant = db.query(models.Tenant).filter(models.Tenant.id == tenant_id).first()
    if db_tenant is None:
        raise HTTPException(status_code=404, detail="租户不存在")

    db.delete(db_tenant)
    db.commit()
    return {"message": "租户已删除"}
