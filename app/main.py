from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import engine, Base
from . import models
from .routers import api_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="告警升级 API",
    description="超时告警无人响应时的升级通知系统 - 值班排班管理、升级规则配置、告警触发记录",
    version="1.0.0",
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


@app.get("/health", tags=["系统"])
def health_check():
    return {"status": "healthy", "message": "告警升级 API 服务运行正常"}
