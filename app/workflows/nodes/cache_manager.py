"""Cache Manager Node - Handle pandas code caching"""

from typing import Optional

from app.services.pandas_cache_service import get_pandas_cache_service
from app.core.logging import get_logger

logger = get_logger(__name__)


def get_cached_pandas_code(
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
    cache_service = get_pandas_cache_service()
    return cache_service.get_cached_code(query, client_id, use_case_id)


def cache_pandas_code(
    query: str,
    client_id: str,
    pandas_code: str,
    use_case_id: Optional[str] = None,
    description: Optional[str] = None,
) -> bool:
    """
    Cache pandas code for future use.

    Args:
        query: The user's analytical query
        client_id: Client identifier
        pandas_code: The generated pandas code to cache
        use_case_id: Optional use case identifier
        description: Optional description of the code

    Returns:
        True if cached successfully, False otherwise
    """
    cache_service = get_pandas_cache_service()
    result = cache_service.cache_code(
        query, client_id, pandas_code, use_case_id, description
    )
    return result is not None


def create_cache_node(state: dict) -> dict:
    """
    LangGraph node to check and manage pandas code cache.

    Args:
        state: Graph state containing query, client_id, use_case_id, generated_code

    Returns:
        Updated state with cached_code flag
    """
    query = state.get("user_query", "")
    client_id = state.get("client_id")
    use_case_id = state.get("use_case_id")
    generated_code = state.get("generated_code", "")

    if not client_id:
        logger.warning("No client_id provided to cache_node")
        state["cached_code"] = False
        return state

    if not query:
        logger.warning("No query provided to cache_node")
        state["cached_code"] = False
        return state

    # Check for cached code first
    cached_code = get_cached_pandas_code(query, client_id, use_case_id)

    if cached_code:
        state["cached_code"] = True
        state["generated_code"] = cached_code
        logger.info(f"Using cached code for query: {query[:50]}...")
    else:
        state["cached_code"] = False

        # If we have newly generated code, cache it
        if generated_code:
            success = cache_pandas_code(
                query=query,
                client_id=client_id,
                pandas_code=generated_code,
                use_case_id=use_case_id,
                description=f"Generated for query: {query[:100]}...",
            )
            if success:
                logger.info(f"Cached new code for query: {query[:50]}...")

    return state
