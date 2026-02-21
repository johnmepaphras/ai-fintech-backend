
import uuid
import structlog
from fastapi import FastAPI, HTTPException, Request, status
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse, JSONResponse

from typing import Dict, Any, List, Optional, AsyncGenerator

from app.models.ia_analysis_req import AnalysisRequest
from app.services.internal_audit import EnterpriseStreamingWorkflow

logger = structlog.get_logger()

# Initialize the limiter (usually passed from your main app)
limiter = Limiter(key_func=get_remote_address)
router = APIRouter()

@router.post("/analyze")
@limiter.limit("10/minute")  # Rate limiting: 10 requests per minute per IP
async def analyze_stream(
    request: Request,
    data: AnalysisRequest  # FastAPI looks for this in the request body
):
    """
    Streaming analysis endpoint with enterprise features.
    
    Features:
    - Rate limiting (10 req/min per IP)
    - Request tracking with correlation IDs
    - Comprehensive error handling
    - Graceful degradation
    
    Query Parameters:
        query: User's analytical question (required, 5-1000 chars)
        folder: Path to data directory (default: ./data)
    
    Returns:
        Server-Sent Events stream with:
        - status: Progress updates
        - insight: Analytical insights with optional charts
        - error: Error messages with recovery suggestions
        - complete: Final summary
    
    Example:
        GET /analyze?query=Show top 10 products by revenue&folder=./data
    """
    # Access variables via the 'data' object
    query = data.query
    folder = data.folder

    # Generate correlation ID for request tracking
    correlation_id = str(uuid.uuid4())
    
    # Validate query
    if not query or len(query) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at least 5 characters long"
        )
    
    if len(query) > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at most 1000 characters long"
        )
    
    logger.info(
        "analyze_request",
        correlation_id=correlation_id,
        query=query,
        folder=folder,
        client_ip=request.client.host
    )
    
    # Create workflow
    workflow = EnterpriseStreamingWorkflow(correlation_id=correlation_id)
    
    # Return streaming response
    return StreamingResponse(
        workflow.run_stream(query, folder),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Correlation-ID": correlation_id,
            "X-Request-ID": correlation_id
        }
    )


@router.post("/analyze-batch")
@limiter.limit("5/minute")
async def analyze_batch(
    request: Request,
    analysis_requests: List[AnalysisRequest]
):
    """
    Batch analysis endpoint for multiple queries.
    
    Rate limit: 5 requests per minute per IP
    
    Body:
        List of AnalysisRequest objects
    
    Returns:
        List of stream URLs for each query
    
    Example:
        POST /analyze-batch
        [
            {"query": "Show revenue by region", "folder": "./data"},
            {"query": "Top 5 customers", "folder": "./data"}
        ]
    """
    if len(analysis_requests) > 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 10 queries per batch request"
        )
    
    correlation_id = str(uuid.uuid4())
    
    logger.info(
        "batch_request",
        correlation_id=correlation_id,
        count=len(analysis_requests),
        client_ip=request.client.host
    )
    
    stream_urls = []
    for req in analysis_requests:
        url = f"/analyze?query={req.query}&folder={req.folder}"
        stream_urls.append(url)
    
    return {
        "correlation_id": correlation_id,
        "queries": [req.query for req in analysis_requests],
        "stream_urls": stream_urls,
        "count": len(stream_urls)
    }


