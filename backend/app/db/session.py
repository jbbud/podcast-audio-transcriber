from collections.abc import Generator

from sqlalchemy import inspect, text
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.db.models import Base

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_runtime_schema()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_runtime_schema() -> None:
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    statements: list[str] = []

    if "episodes" in existing_tables:
        episode_columns = {
            column["name"] for column in inspector.get_columns("episodes")
        }
        if "speaker_label_map" not in episode_columns:
            statements.append("ALTER TABLE episodes ADD COLUMN speaker_label_map JSON")

    if "chunk_turns" not in existing_tables:
        if statements:
            _run_schema_statements(statements)
        return

    columns = {column["name"] for column in inspector.get_columns("chunk_turns")}
    if "manual_split" not in columns:
        statements.append(
            "ALTER TABLE chunk_turns ADD COLUMN manual_split BOOLEAN NOT NULL DEFAULT FALSE"
        )
    if "split_source_turn_id" not in columns:
        statements.append("ALTER TABLE chunk_turns ADD COLUMN split_source_turn_id INTEGER")
    if "split_source_text" not in columns:
        statements.append("ALTER TABLE chunk_turns ADD COLUMN split_source_text TEXT")

    if not statements:
        return

    _run_schema_statements(statements)


def _run_schema_statements(statements: list[str]) -> None:
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))
