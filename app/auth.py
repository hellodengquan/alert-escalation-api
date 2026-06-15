from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from . import models, schemas
from .models import Role


class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[Role] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    role: Role
    username: str


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8')[:72], salt)
    return hashed.decode('utf-8')


_ADMIN_USER = {
    "username": settings.admin_username,
    "email": settings.admin_email,
    "hashed_password": get_password_hash(settings.admin_password),
    "role": Role.ADMIN,
    "is_active": True
}


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.access_token_expire_minutes)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt


def authenticate_user(db: Session, username: str, password: str):
    user = db.query(models.User).filter(models.User.username == username).first()
    if user is None:
        if username == settings.admin_username and verify_password(password, _ADMIN_USER["hashed_password"]):
            return {
                "username": _ADMIN_USER["username"],
                "role": Role.ADMIN,
                "email": _ADMIN_USER["email"],
                "is_active": _ADMIN_USER["is_active"]
            }
        return None
    if not verify_password(password, user.password_hash):
        return None
    if not user.is_active:
        return None
    return {
        "username": user.username,
        "role": user.role,
        "email": user.email,
        "is_active": user.is_active
    }


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭证",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        username: str = payload.get("sub")
        role_str: str = payload.get("role")
        if username is None:
            raise credentials_exception
        token_data = TokenData(username=username, role=Role(role_str) if role_str else None)
    except JWTError:
        raise credentials_exception

    user = db.query(models.User).filter(models.User.username == token_data.username).first()
    if user is None:
        if token_data.username == _ADMIN_USER["username"]:
            return {
                "username": token_data.username,
                "role": token_data.role or Role.ADMIN,
                "email": _ADMIN_USER["email"],
                "is_active": _ADMIN_USER["is_active"]
            }
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(status_code=400, detail="用户已禁用")

    return {
        "username": user.username,
        "role": user.role,
        "email": user.email,
        "is_active": user.is_active
    }


async def get_current_active_user(current_user=Depends(get_current_user)):
    if not current_user["is_active"]:
        raise HTTPException(status_code=400, detail="用户已禁用")
    return current_user


class RoleChecker:
    def __init__(self, allowed_roles):
        self.allowed_roles = allowed_roles

    def __call__(self, current_user=Depends(get_current_active_user)):
        if current_user["role"] not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足，需要管理员角色"
            )
        return current_user


admin_required = RoleChecker([Role.ADMIN])
operator_required = RoleChecker([Role.ADMIN, Role.OPERATOR])
viewer_required = RoleChecker([Role.ADMIN, Role.OPERATOR, Role.VIEWER])
