
import uuid
import structlog
from pydantic import BaseModel, Field
from fastapi import FastAPI, HTTPException, Request, status
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse, JSONResponse
from typing import Dict, Any, List, Optional, AsyncGenerator

from app.services.retail import RetailStreamingWorkflow

logger = structlog.get_logger()

# Initialize the limiter (usually passed from your main app)
limiter = Limiter(key_func=get_remote_address)
router = APIRouter()

class RetailRequest(BaseModel):
    query: str = Field(..., min_length=5, max_length=1000)


@router.post("/analyze-retail")
@limiter.limit("10/minute")
async def analyze_stream(
    request: Request,
    data: RetailRequest
):
    """
    SQL Based analytics for retail - demo
    """
    # Phase 1
    # ========
    # Send Query + SQL schemas
    # Generate SQL
    # Validate SQL
    # Exdecute SQL
    # Send Query + SQL output to LLM for user readablae plots, tables, reports
    # retail_sql_analyzer(query=data.query)

    workflow = RetailStreamingWorkflow()

    # Phase 2 (Select the SQL query based on the user query)
    # ========
    # Obtain the query
    # Get the category for which the sql query needs to run
    # Contrsuct the SQL inputs


    # Return streaming response
    return StreamingResponse(
        workflow.run_stream(data.query),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Correlation-ID": workflow.correlation_id,
            "X-Request-ID": workflow.correlation_id
        }
    )
