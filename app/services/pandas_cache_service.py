"""Pandas Code Caching Service"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.pandas_cache import PandasCache
from app.db.base import SessionLocal
from app.core.logging import get_logger

logger = get_logger(__name__)


class PandasCacheService:
    """Service for managing pandas code cache in PostgreSQL."""

    def __init__(self, db: Session = None):
        self.db = db

    def _get_db(self) -> Session:
        """Get database session."""
        if self.db is None:
            self.db = SessionLocal()
        return self.db

    def get_cached_code(
        self,
        query: str,
        client_id: str,
        use_case_id: Optional[str] = None,
    ) -> Optional[str]:
        """
        Get cached pandas code for a query.

        Args:
            query: The user's analytical query
            client_id: Client identifier
            use_case_id: Optional use case identifier

        Returns:
            Cached pandas code if found, None otherwise
        """
        try:
            db = self._get_db()
            query_hash = PandasCache.generate_query_hash(query, client_id, use_case_id)

            cached = (
                db.query(PandasCache)
                .filter(PandasCache.query_hash == query_hash)
                .first()
            )

            if cached:
                # Increment usage count and update last_used_at
                cached.usage_count += 1
                cached.last_used_at = datetime.utcnow()
                db.commit()
                logger.info(f"Cache hit for query hash: {query_hash[:8]}...")
                return cached.pandas_code

            logger.info(f"Cache miss for query hash: {query_hash[:8]}...")
            return None

        except Exception as e:
            logger.error(f"Error getting cached code: {e}")
            if self.db is None and db:
                db.rollback()
            return None

    def cache_code(
        self,
        query: str,
        client_id: str,
        pandas_code: str,
        use_case_id: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Optional[PandasCache]:
        """
        Cache pandas code for a query.

        Args:
            query: The user's analytical query
            client_id: Client identifier
            pandas_code: The generated pandas code to cache
            use_case_id: Optional use case identifier
            description: Optional description of the code

        Returns:
            The created cache entry or None on error
        """
        try:
            db = self._get_db()
            query_hash = PandasCache.generate_query_hash(query, client_id, use_case_id)

            # Check if already exists
            existing = (
                db.query(PandasCache)
                .filter(PandasCache.query_hash == query_hash)
                .first()
            )

            if existing:
                # Update existing entry
                existing.pandas_code = pandas_code
                existing.description = description
                existing.last_used_at = datetime.utcnow()
                db.commit()
                logger.info(f"Updated existing cache for hash: {query_hash[:8]}...")
                return existing

            # Create new cache entry
            cache_entry = PandasCache(
                client_id=client_id,
                use_case_id=UUID(use_case_id) if use_case_id else None,
                query_hash=query_hash,
                pandas_code=pandas_code,
                description=description,
            )
            db.add(cache_entry)
            db.commit()
            logger.info(f"Created new cache entry for hash: {query_hash[:8]}...")
            return cache_entry

        except Exception as e:
            logger.error(f"Error caching code: {e}")
            if self.db is None and db:
                db.rollback()
            return None

    def get_cache_stats(self, client_id: str) -> dict:
        """
        Get cache statistics for a client.

        Args:
            client_id: Client identifier

        Returns:
            Dictionary with cache statistics
        """
        try:
            db = self._get_db()
            total_entries = (
                db.query(PandasCache).filter(PandasCache.client_id == client_id).count()
            )
            total_usage = (
                db.query(PandasCache)
                .filter(PandasCache.client_id == client_id)
                .with_entities(func.sum(PandasCache.usage_count))
                .scalar()
            ) or 0

            return {
                "total_entries": total_entries,
                "total_usage": total_usage,
            }

        except Exception as e:
            logger.error(f"Error getting cache stats: {e}")
            return {"total_entries": 0, "total_usage": 0}

    def clear_client_cache(self, client_id: str) -> int:
        """
        Clear all cache entries for a client.

        Args:
            client_id: Client identifier

        Returns:
            Number of entries deleted
        """
        try:
            db = self._get_db()
            deleted = (
                db.query(PandasCache)
                .filter(PandasCache.client_id == client_id)
                .delete()
            )
            db.commit()
            logger.info(f"Cleared {deleted} cache entries for client: {client_id}")
            return deleted

        except Exception as e:
            logger.error(f"Error clearing cache: {e}")
            if self.db is None and db:
                db.rollback()
            return 0


# Singleton instance
_pandas_cache_service: Optional[PandasCacheService] = None


def get_pandas_cache_service() -> PandasCacheService:
    """Get singleton PandasCacheService instance."""
    global _pandas_cache_service
    if _pandas_cache_service is None:
        _pandas_cache_service = PandasCacheService()
    return _pandas_cache_service
