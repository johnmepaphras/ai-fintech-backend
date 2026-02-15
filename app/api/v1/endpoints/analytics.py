"""Analytics Endpoints - Dynamic Workflow API"""

from typing import Dict, Any, Optional, List

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.graphs import build_simple_analytics_graph
from app.workflows.nodes.load_blob_files import list_session_files
from app.services.use_case_service import get_use_case_service
from app.services.pandas_cache_service import get_pandas_cache_service
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/analytics", tags=["analytics"])


class AnalyticsRequest(BaseModel):
    """Request model for analytics queries."""

    query: str
    client_id: str
    session_id: Optional[str] = None
    use_case_name: str = "general"
    file_ids: Optional[List[str]] = None  # Specific files to analyze
    file_patterns: Optional[List[str]] = None  # File patterns to match


class UseCaseCreateRequest(BaseModel):
    """Request model for creating a use case."""

    client_id: str
    use_case_name: str
    system_prompt: str
    description: Optional[str] = None


class CacheStatsRequest(BaseModel):
    """Request model for cache statistics."""

    client_id: str


@router.post("/query")
async def run_analytics_query(request: AnalyticsRequest):
    """
    Run an analytics query with dynamic workflow.

    - Fetches client-specific system prompt from use_cases table
    - Loads files from Azure Blob Storage (or uses provided file_ids)
    - Uses pandas code caching for improved performance
    """
    try:
        logger.info(f"Processing analytics query for client: {request.client_id}")

        # Build the dynamic graph
        graph = build_simple_analytics_graph(
            client_id=request.client_id,
            session_id=request.session_id,
            use_case_name=request.use_case_name,
            file_ids=request.file_ids,
        )

        # Create initial state
        initial_state = {
            "user_id": request.client_id,
            "client_id": request.client_id,
            "message_id": "",
            "room_id": "",
            "thread_id": "",
            "persona": "analytics",
            "messages": [],
            "filtered_messages": [],
            "user_query": request.query,
            "session_id": request.session_id,
            "file_ids": request.file_ids,
            "file_patterns": request.file_patterns,
            "use_case_name": request.use_case_name,
        }

        # Run the graph
        result = await graph.ainvoke(initial_state)

        return {
            "status": "success",
            "result": result.get("final_output", ""),
            "generated_code": result.get("generated_code", ""),
            "cached": result.get("cached_code", False),
        }

    except Exception as e:
        logger.error(f"Error running analytics query: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/files/{session_id}")
async def get_session_files(session_id: str):
    """
    List all available files for a session.

    Use this to let users select which files to analyze.
    """
    try:
        files = list_session_files(session_id)
        return {
            "session_id": session_id,
            "files": files,
            "count": len(files),
        }
    except Exception as e:
        logger.error(f"Error listing files: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/use-cases/{client_id}")
async def list_use_cases(client_id: str):
    """
    List all available use cases for a client.
    """
    try:
        use_case_service = get_use_case_service()
        use_cases = use_case_service.list_client_use_cases(client_id)

        return {
            "client_id": client_id,
            "use_cases": [
                {
                    "id": str(uc.id),
                    "name": uc.use_case_name,
                    "description": uc.description,
                    "is_active": uc.is_active,
                }
                for uc in use_cases
            ],
        }
    except Exception as e:
        logger.error(f"Error listing use cases: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/use-cases")
async def create_use_case(request: UseCaseCreateRequest, db: Session = Depends(get_db)):
    """
    Create a new client-specific use case with custom system prompt.
    """
    try:
        use_case_service = get_use_case_service()
        use_case = use_case_service.create_use_case(
            client_id=request.client_id,
            use_case_name=request.use_case_name,
            system_prompt=request.system_prompt,
            description=request.description,
        )

        if not use_case:
            raise HTTPException(status_code=400, detail="Failed to create use case")

        return {
            "status": "success",
            "use_case": {
                "id": str(use_case.id),
                "client_id": use_case.client_id,
                "name": use_case.use_case_name,
                "description": use_case.description,
            },
        }
    except Exception as e:
        logger.error(f"Error creating use case: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/cache/stats/{client_id}")
async def get_cache_stats(client_id: str):
    """
    Get cache statistics for a client.
    """
    try:
        cache_service = get_pandas_cache_service()
        stats = cache_service.get_cache_stats(client_id)

        return {
            "client_id": client_id,
            "stats": stats,
        }
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/cache/{client_id}")
async def clear_cache(client_id: str):
    """
    Clear all cached pandas code for a client.
    """
    try:
        cache_service = get_pandas_cache_service()
        deleted = cache_service.clear_client_cache(client_id)

        return {
            "status": "success",
            "deleted_count": deleted,
        }
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/query/stream")
async def stream_analytics_query(request: AnalyticsRequest):
    """
    Run an analytics query with streaming response.
    """
    try:
        logger.info(
            f"Processing streaming analytics query for client: {request.client_id}"
        )

        # Note: Streaming is not yet fully implemented
        # The implementation would use graph.astream() instead of graph.ainvoke()
        # For now, return a placeholder response
        return {
            "status": "streaming_not_implemented",
            "message": "Use the /query endpoint for now",
        }

    except Exception as e:
        logger.error(f"Error in streaming query: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Legacy endpoints for backward compatibility
@router.post("/legacy/query")
async def run_query_legacy(request: Dict[str, Any]):
    """Legacy query endpoint."""
    return {"result": "query result", "data": []}


@router.get("/metrics/{metric_type}")
async def get_metrics(metric_type: str):
    """Get metrics."""
    return {"metric_type": metric_type, "value": 0}


@router.post("/insights")
async def generate_insights(data: Dict[str, Any]):
    """Generate insights from data."""
    return {"insights": []}
