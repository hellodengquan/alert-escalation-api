import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, get_db
from app.main import app
from app.config import settings
from app import auth

settings.environment = "testing"


@pytest.fixture(scope="function")
def db_session():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_db_path = tmp.name

    engine = create_engine(
        f"sqlite:///{tmp_db_path}",
        connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        try:
            if os.path.exists(tmp_db_path):
                os.remove(tmp_db_path)
        except:
            pass


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def auth_headers(client):
    response = client.post(
        "/api/auth/login",
        data={"username": settings.admin_username, "password": settings.admin_password}
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="function")
def viewer_auth_headers(client, db_session):
    from app import models, auth
    viewer_user = models.User(
        username="test_viewer",
        password_hash=auth.get_password_hash("viewer123"),
        role="viewer",
        email="viewer@test.com",
        full_name="测试查看员"
    )
    db_session.add(viewer_user)
    db_session.commit()
    db_session.refresh(viewer_user)

    response = client.post(
        "/api/auth/login",
        data={"username": "test_viewer", "password": "viewer123"}
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="function")
def operator_auth_headers(client, db_session):
    from app import models, auth
    operator_user = models.User(
        username="test_operator",
        password_hash=auth.get_password_hash("operator123"),
        role="operator",
        email="operator@test.com",
        full_name="测试操作员"
    )
    db_session.add(operator_user)
    db_session.commit()
    db_session.refresh(operator_user)

    response = client.post(
        "/api/auth/login",
        data={"username": "test_operator", "password": "operator123"}
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="function")
def test_duty_schedule(client, auth_headers):
    response = client.post(
        "/api/duty-schedules",
        json={
            "user_name": "测试员",
            "user_email": "test@example.com",
            "user_phone": "13800138000",
            "duty_type": "primary",
            "start_time": "2026-06-15T00:00:00",
            "end_time": "2026-06-20T23:59:59",
            "team": "测试组",
            "description": "测试值班"
        },
        headers=auth_headers
    )
    return response.json()


@pytest.fixture(scope="function")
def test_escalation_rule(client, auth_headers, test_duty_schedule):
    response = client.post(
        "/api/escalation-rules",
        json={
            "name": "测试L1规则",
            "description": "测试用规则",
            "level": "L1",
            "wait_minutes": 1,
            "duty_schedule_id": test_duty_schedule["id"],
            "notify_email": "test@example.com",
            "is_active": 1,
            "priority": 10
        },
        headers=auth_headers
    )
    return response.json()


@pytest.fixture(scope="function")
def test_alert_record(client, auth_headers, test_escalation_rule):
    response = client.post(
        "/api/alert-records",
        json={
            "alert_id": "TEST-ALERT-001",
            "title": "测试告警",
            "severity": "high",
            "source": "test",
            "status": "pending",
            "escalation_rule_id": test_escalation_rule["id"],
            "current_level": "L1",
            "details": "这是一条测试告警"
        },
        headers=auth_headers
    )
    return response.json()
