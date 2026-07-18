from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import BASE_DIR, settings


if settings.database_url.startswith("sqlite"):
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
    connect_args = {"check_same_thread": False}
else:
    connect_args = {}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _drop_legacy_float_columns()


def _drop_legacy_float_columns() -> None:
    """Remove obsolete float-switch fields from existing SQLite demo databases."""
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    if "sensor_readings" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("sensor_readings")}
    legacy_columns = [name for name in ("float_warn", "float_close") if name in columns]
    if not legacy_columns:
        return
    with engine.begin() as connection:
        for column in legacy_columns:
            connection.exec_driver_sql(f"ALTER TABLE sensor_readings DROP COLUMN {column}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
