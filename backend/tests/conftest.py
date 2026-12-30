import os
import tempfile

# 必须在导入应用模块之前设置测试环境：
# - APP_ENV=test 是 DEV_MODE 固定验证码生效的前提（生产拦截的二次校验）
# - DATABASE_URL/JWT_SECRET 不再有代码内默认值，测试显式提供
os.environ.setdefault("APP_ENV", "test")
os.environ["DEV_MODE"] = "true"
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-not-for-production-0123456789")
os.environ.setdefault("INTERNAL_API_TOKEN", "test-internal-token-0123456789")
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="click-test-uploads-"))

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database
import services.sms as sms_service
import utils.rate_limit as rate_limit_module
from database import Base, get_db, get_redis
from main import app

# 内存 SQLite + fakeredis：干净环境可直接跑，不依赖本机 MySQL/Redis，
# 也不会 flushdb 误清真实 Redis。
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

fake_redis = fakeredis.FakeRedis(decode_responses=True)
database.redis_client = fake_redis
sms_service.redis_client = fake_redis
rate_limit_module.redis_client = fake_redis


@pytest.fixture(scope="function")
def db():
    fake_redis.flushall()
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client):
    response = client.post("/api/auth/send-code", json={"phone": "13800138000"})
    assert response.status_code == 200
    response = client.post("/api/auth/login", json={"phone": "13800138000", "code": "123456"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
