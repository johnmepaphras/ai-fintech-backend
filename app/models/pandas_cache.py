"""Pandas Code Cache Models"""

import uuid
import hashlib
from datetime import datetime

from sqlalchemy import Column, String, Text, DateTime, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.base import Base


class PandasCache(Base):
    """Cached pandas code for client-specific use cases."""

    __tablename__ = "pandas_code_cache"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    client_id = Column(String(255), nullable=False, index=True)
    use_case_id = Column(
        UUID(as_uuid=True),
        ForeignKey("use_cases.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    query_hash = Column(
        String(64), nullable=False, unique=True, index=True
    )  # SHA256 hash
    pandas_code = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    usage_count = Column(Integer, default=0)

    # Relationship to UseCase
    use_case = relationship("UseCase", backref="cached_queries")

    def __repr__(self):
        return f"<PandasCache(client_id={self.client_id}, query_hash={self.query_hash[:8]}...)>"

    @staticmethod
    def generate_query_hash(query: str, client_id: str, use_case_id: str = None) -> str:
        """Generate SHA256 hash for a query."""
        hash_input = f"{client_id}:{use_case_id or 'general'}:{query}"
        return hashlib.sha256(hash_input.encode()).hexdigest()
