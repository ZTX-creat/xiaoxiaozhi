"""数据库连接与会话管理。"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

settings = get_settings()
_url = settings.resolved_database_url
_connect_args = {"check_same_thread": False} if _url.startswith("sqlite") else {}

engine = create_engine(_url, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """建表（幂等），并给老库补新增列。"""
    from sqlalchemy import inspect, text

    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    if "activities" in inspector.get_table_names():
        columns = {item["name"] for item in inspector.get_columns("activities")}
        migrations = {
            "source_type": "VARCHAR(16) DEFAULT 'manual'",
            "enroll_enabled": "BOOLEAN DEFAULT 0",
            "capacity": "INTEGER",
            "enroll_deadline": "DATETIME",
            "extra_sources": "JSON",
        }
        with engine.begin() as conn:
            for column, ddl in migrations.items():
                if column not in columns:
                    conn.execute(text(f"ALTER TABLE activities ADD COLUMN {column} {ddl}"))

    if "users" in inspector.get_table_names():
        user_columns = {item["name"] for item in inspector.get_columns("users")}
        if "disabled" not in user_columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN disabled BOOLEAN DEFAULT 0"))

    if "crawl_sources" in inspector.get_table_names():
        source_columns = {item["name"] for item in inspector.get_columns("crawl_sources")}
        if "keywords" not in source_columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE crawl_sources ADD COLUMN keywords VARCHAR(300) DEFAULT ''"))

    # 地点拆分后的历史数据迁移：A5 归到图书馆，A4 暂按 A3 处理
    with engine.begin() as conn:
        conn.execute(text("UPDATE activity_intents SET origin_place_id='a3' WHERE origin_place_id='a35'"))
        conn.execute(text("UPDATE activities SET location_id='a3' WHERE location_id='a35'"))
        conn.execute(text("UPDATE activity_intents SET origin_place_id='library' WHERE origin_place_id='a5'"))
        conn.execute(text("UPDATE activities SET location_id='library' WHERE location_id='a5'"))
        conn.execute(text("UPDATE activity_intents SET origin_place_id='a3' WHERE origin_place_id='a4'"))
        conn.execute(text("UPDATE activities SET location_id='a3' WHERE location_id='a4'"))
        # 体育馆在 A15，和操场分开
        conn.execute(
            text(
                "UPDATE activities SET location_id='gym' "
                "WHERE location_id='sports' AND location_name LIKE '%体育馆%'"
            )
        )
        # 上次异常退出留下的"运行中"记录，标成失败
        conn.execute(text("UPDATE crawl_runs SET status='error' WHERE status='running'"))
