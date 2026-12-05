import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")
_engine_kwargs = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def migrate_schema():
    """Apply small forward-only SQLite schema additions not covered by create_all."""
    if engine.dialect.name != "sqlite":
        return
    inspector=inspect(engine)
    if "meal_schedules" not in inspector.get_table_names():
        return
    columns={column["name"] for column in inspector.get_columns("meal_schedules")}
    if "meal_type_id" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE meal_schedules ADD COLUMN meal_type_id INTEGER REFERENCES meal_types(id) ON DELETE SET NULL"))
            connection.execute(text("CREATE INDEX IF NOT EXISTS ix_meal_schedules_meal_type_id ON meal_schedules (meal_type_id)"))
