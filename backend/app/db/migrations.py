"""Idempotent database schema initialization and reference catalogue seeding."""

from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base

# Import models so SQLAlchemy registers every table on Base.metadata before create_all.
from app.db import models as _models  # noqa: F401

_initialized_engines: set[str] = set()


def init_db(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Create tables if missing and seed reference catalogue data idempotently."""
    Base.metadata.create_all(bind=engine)
    from app.db.models import User
    from app.db.seed import seed_reference_catalogue

    try:
        with session_factory() as db:
            seed_reference_catalogue(db)
            db.commit()
    except IntegrityError:
        with session_factory() as db:
            if db.get(User, "usr_demo_001") is None:
                raise


def ensure_initialized(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Ensure tables and curated catalogue are seeded once per engine URL."""
    key = str(engine.url)
    if key in _initialized_engines:
        return
    init_db(engine, session_factory)
    _initialized_engines.add(key)


def reset_initialization_cache() -> None:
    _initialized_engines.clear()
