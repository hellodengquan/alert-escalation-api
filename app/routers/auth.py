from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from datetime import timedelta
from sqlalchemy.orm import Session

from ..database import get_db
from ..config import settings
from .. import schemas, auth

router = APIRouter(prefix="/api/auth", tags=["鉴权"])


@router.post("/login", response_model=schemas.TokenResponse, summary="登录获取访问令牌")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    user = auth.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = auth.create_access_token(
        data={"sub": user["username"], "role": user["role"]},
        expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
        "role": user["role"],
        "username": user["username"]
    }


@router.post("/login-json", response_model=schemas.TokenResponse, summary="JSON格式登录")
def login_json(
    request: schemas.LoginRequest,
    db: Session = Depends(get_db)
):
    user = auth.authenticate_user(db, request.username, request.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = auth.create_access_token(
        data={"sub": user["username"], "role": user["role"]},
        expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
        "role": user["role"],
        "username": user["username"]
    }


@router.get("/me", response_model=schemas.CurrentUserResponse, summary="获取当前用户信息")
def get_current_user_info(
    current_user=Depends(auth.get_current_active_user)
):
    return {
        "username": current_user["username"],
        "role": current_user["role"],
        "email": current_user["email"]
    }


@router.post("/refresh", response_model=schemas.TokenResponse, summary="刷新访问令牌")
def refresh_token(
    current_user=Depends(auth.get_current_active_user),
    db: Session = Depends(get_db)
):
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = auth.create_access_token(
        data={"sub": current_user["username"], "role": current_user["role"]},
        expires_delta=access_token_expires
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
        "role": current_user["role"],
        "username": current_user["username"]
    }
