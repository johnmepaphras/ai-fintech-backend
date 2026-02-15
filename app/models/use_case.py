"""Use Case Models for Client-Specific Prompts"""

import uuid
from datetime import datetime

from sqlalchemy import Column, String, Text, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import Base


class UseCase(Base):
    """Client-specific use case with custom system prompts."""

    __tablename__ = "use_cases"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    client_id = Column(String(255), nullable=False, index=True)
    use_case_name = Column(String(255), nullable=False)
    system_prompt = Column(Text, nullable=False, default="")
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return (
            f"<UseCase(client_id={self.client_id}, use_case_name={self.use_case_name})>"
        )
