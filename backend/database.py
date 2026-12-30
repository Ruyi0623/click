import os

import redis
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL 未配置：请通过环境变量或 backend/.env 提供数据库连接串，"
        "代码中不再内置默认连接串。"
    )
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL, pool_pre_ping=True, connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=10)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

redis_client = redis.from_url(REDIS_URL, decode_responses=True)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_redis():
    return redis_client
