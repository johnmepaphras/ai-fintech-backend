"""API Dependencies"""

from typing import Generator
from sqlalchemy.orm import Session as DBSession
from app.db.session import SessionLocal


def get_db() -> Generator[DBSession, None, None]:
    """Database session dependency."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
