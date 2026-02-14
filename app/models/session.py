"""Session Models for File Mapping"""

from datetime import datetime

from sqlalchemy import Column, String, DateTime, Text, Integer, ForeignKey, JSON
from sqlalchemy.orm import relationship

from app.db.base import Base


class Session(Base):
    """User session for live analysis."""

    __tablename__ = "sessions"

    id = Column(String(255), primary_key=True, index=True)
    user_id = Column(String(255), nullable=False, index=True)
    room_id = Column(String(255), nullable=True)
    thread_id = Column(String(255), nullable=True)
    status = Column(String(50), default="active")  # active, paused, completed
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    extra_metadata = Column(JSON, nullable=True)

    # Relationships
    files = relationship(
        "SessionFile", back_populates="session", cascade="all, delete-orphan"
    )
    analytics_runs = relationship(
        "AnalyticsRun", back_populates="session", cascade="all, delete-orphan"
    )


class SessionFile(Base):
    """File associated with a session."""

    __tablename__ = "session_files"

    id = Column(String(255), primary_key=True, index=True)
    session_id = Column(
        String(255),
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    blob_uri = Column(String(500), nullable=False)  # Azure Blob Storage URI
    file_name = Column(String(255), nullable=False)
    file_type = Column(String(100), nullable=False)  # xlsx, csv, pdf, etc.
    file_size = Column(Integer, nullable=True)
    status = Column(
        String(50), default="uploaded"
    )  # uploaded, processing, ready, error
    description = Column(Text, nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)
    extra_metadata = Column(JSON, nullable=True)  # Store sheet names, columns, etc.

    # Relationships
    session = relationship("Session", back_populates="files")


class AnalyticsRun(Base):
    """Analytics execution run for a session."""

    __tablename__ = "analytics_runs"

    id = Column(String(255), primary_key=True, index=True)
    session_id = Column(
        String(255),
        ForeignKey("sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    query = Column(Text, nullable=False)
    status = Column(String(50), default="pending")  # pending, running, completed, error
    result = Column(JSON, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    steps = Column(JSON, nullable=True)  # Store step-by-step progress

    # Relationships
    session = relationship("Session", back_populates="analytics_runs")
