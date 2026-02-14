"""Session Service"""

import uuid
from typing import List, Optional, Dict, Any

from sqlalchemy.orm import Session as SQLAlchemySession

from app.db.repositories.session_repository import (
    SessionRepository,
    SessionFileRepository,
    AnalyticsRunRepository,
)
from app.models.session import Session, SessionFile, AnalyticsRun
from app.core.logging import get_logger

logger = get_logger(__name__)


class SessionService:
    """Business logic for session management."""

    def __init__(self, db: SQLAlchemySession):
        self.db = db
        self.session_repo = SessionRepository(db)
        self.file_repo = SessionFileRepository(db)
        self.run_repo = AnalyticsRunRepository(db)

    def create_session(
        self,
        user_id: str,
        room_id: Optional[str] = None,
        thread_id: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Session:
        """Create a new session."""
        session_id = str(uuid.uuid4())
        session = Session(
            id=session_id,
            user_id=user_id,
            room_id=room_id,
            thread_id=thread_id,
            status="active",
            extra_metadata=extra_metadata or {},
        )
        return self.session_repo.create(session)

    def get_session(self, session_id: str) -> Optional[Session]:
        """Get session by ID."""
        return self.session_repo.get(session_id)

    def get_user_sessions(
        self, user_id: str, skip: int = 0, limit: int = 100
    ) -> List[Session]:
        """Get all sessions for a user."""
        return self.session_repo.get_by_user_id(user_id, skip, limit)

    def update_session(
        self, session_id: str, updates: Dict[str, Any]
    ) -> Optional[Session]:
        """Update session."""
        return self.session_repo.update(session_id, updates)

    def delete_session(self, session_id: str) -> bool:
        """Delete session and all associated files/runs."""
        return self.session_repo.delete(session_id)

    def add_file_to_session(
        self,
        session_id: str,
        blob_uri: str,
        file_name: str,
        file_type: str,
        file_size: Optional[int] = None,
        description: Optional[str] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> SessionFile:
        """Add a file to a session."""
        file_id = str(uuid.uuid4())
        session_file = SessionFile(
            id=file_id,
            session_id=session_id,
            blob_uri=blob_uri,
            file_name=file_name,
            file_type=file_type,
            file_size=file_size,
            status="uploaded",
            description=description,
            extra_metadata=extra_metadata or {},
        )
        return self.file_repo.create(session_file)

    def get_session_files(self, session_id: str) -> List[SessionFile]:
        """Get all files for a session."""
        return self.file_repo.get_by_session_id(session_id)

    def get_ready_files(self, session_id: str) -> List[SessionFile]:
        """Get files ready for analysis."""
        return self.file_repo.get_ready_files(session_id)

    def update_file_status(
        self,
        file_id: str,
        status: str,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[SessionFile]:
        """Update file status."""
        return self.file_repo.update_status(file_id, status, extra_metadata)

    def remove_file_from_session(self, file_id: str) -> bool:
        """Remove a file from a session."""
        return self.file_repo.delete(file_id)

    def create_analytics_run(self, session_id: str, query: str) -> AnalyticsRun:
        """Create a new analytics run for a session."""
        run_id = str(uuid.uuid4())
        run = AnalyticsRun(
            id=run_id,
            session_id=session_id,
            query=query,
            status="pending",
            steps=[],
        )
        return self.run_repo.create(run)

    def get_analytics_run(self, run_id: str) -> Optional[AnalyticsRun]:
        """Get analytics run by ID."""
        return self.run_repo.get(run_id)

    def get_session_runs(
        self, session_id: str, skip: int = 0, limit: int = 100
    ) -> List[AnalyticsRun]:
        """Get all analytics runs for a session."""
        return self.run_repo.get_by_session_id(session_id, skip, limit)

    def update_run_status(
        self,
        run_id: str,
        status: str,
        result: Optional[Dict[str, Any]] = None,
        steps: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[AnalyticsRun]:
        """Update analytics run status."""
        return self.run_repo.update_status(run_id, status, result, steps)

    def add_run_step(self, run_id: str, step: Dict[str, Any]) -> Optional[AnalyticsRun]:
        """Add a step to an analytics run."""
        return self.run_repo.add_step(run_id, step)

    def get_session_with_files(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get session with all files."""
        session = self.get_session(session_id)
        if not session:
            return None

        files = self.get_session_files(session_id)
        return {
            "session": session,
            "files": files,
        }

    def prepare_files_for_analysis(self, session_id: str) -> List[Dict[str, Any]]:
        """Prepare file information for the analytics workflow."""
        files = self.get_ready_files(session_id)
        prepared_files = []

        for file in files:
            prepared_files.append(
                {
                    "id": file.id,
                    "blob_uri": file.blob_uri,
                    "file_name": file.file_name,
                    "file_type": file.file_type,
                    "extra_metadata": file.extra_metadata or {},
                }
            )

        return prepared_files
