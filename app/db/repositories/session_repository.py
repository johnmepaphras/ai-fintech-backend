"""Session Repository"""

from typing import List, Optional
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import desc

from app.db.repositories.base import BaseRepository
from app.models.session import Session, SessionFile, AnalyticsRun


class SessionRepository(BaseRepository[Session]):
    """Repository for Session operations."""

    def __init__(self, db: DBSession):
        super().__init__(Session, db)

    def get_by_user_id(
        self, user_id: str, skip: int = 0, limit: int = 100
    ) -> List[Session]:
        """Get sessions by user ID."""
        return (
            self.db.query(Session)
            .filter(Session.user_id == user_id)
            .order_by(desc(Session.created_at))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_active_sessions(self, user_id: str) -> List[Session]:
        """Get active sessions for a user."""
        return (
            self.db.query(Session)
            .filter(Session.user_id == user_id, Session.status == "active")
            .order_by(desc(Session.updated_at))
            .all()
        )


class SessionFileRepository(BaseRepository[SessionFile]):
    """Repository for SessionFile operations."""

    def __init__(self, db: DBSession):
        super().__init__(SessionFile, db)

    def get_by_session_id(self, session_id: str) -> List[SessionFile]:
        """Get all files for a session."""
        return (
            self.db.query(SessionFile)
            .filter(SessionFile.session_id == session_id)
            .order_by(desc(SessionFile.uploaded_at))
            .all()
        )

    def get_ready_files(self, session_id: str) -> List[SessionFile]:
        """Get files that are ready for analysis."""
        return (
            self.db.query(SessionFile)
            .filter(SessionFile.session_id == session_id, SessionFile.status == "ready")
            .all()
        )

    def update_status(
        self, file_id: str, status: str, extra_metadata: dict = None
    ) -> Optional[SessionFile]:
        """Update file status."""
        from datetime import datetime

        updates = {"status": status}
        if extra_metadata:
            updates["extra_metadata"] = extra_metadata
        if status == "ready":
            updates["processed_at"] = datetime.utcnow()
        return self.update(file_id, updates)


class AnalyticsRunRepository(BaseRepository[AnalyticsRun]):
    """Repository for AnalyticsRun operations."""

    def __init__(self, db: DBSession):
        super().__init__(AnalyticsRun, db)

    def get_by_session_id(
        self, session_id: str, skip: int = 0, limit: int = 100
    ) -> List[AnalyticsRun]:
        """Get analytics runs for a session."""
        return (
            self.db.query(AnalyticsRun)
            .filter(AnalyticsRun.session_id == session_id)
            .order_by(desc(AnalyticsRun.created_at))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_pending_runs(self) -> List[AnalyticsRun]:
        """Get all pending analytics runs for background processing."""
        return (
            self.db.query(AnalyticsRun)
            .filter(AnalyticsRun.status.in_(["pending", "running"]))
            .order_by(AnalyticsRun.created_at)
            .all()
        )

    def update_status(
        self, run_id: str, status: str, result: dict = None, steps: list = None
    ) -> Optional[AnalyticsRun]:
        """Update run status."""
        from datetime import datetime

        updates = {"status": status}
        if result:
            updates["result"] = result
        if steps:
            updates["steps"] = steps
        if status == "running":
            updates["started_at"] = datetime.utcnow()
        if status in ["completed", "error"]:
            updates["completed_at"] = datetime.utcnow()
        return self.update(run_id, updates)

    def add_step(self, run_id: str, step: dict) -> Optional[AnalyticsRun]:
        """Add a step to the analytics run."""
        run = self.get(run_id)
        if run:
            if run.steps is None:
                run.steps = []
            run.steps.append(step)
            self.db.commit()
            self.db.refresh(run)
        return run
