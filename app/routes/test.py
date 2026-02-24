import uuid
from typing import Any, AsyncGenerator, Dict, List, Optional

import structlog
from fastapi import APIRouter, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse, StreamingResponse
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.services.retail_v1 import RetailStreamingWorkflow
from app.services.test import build_graph

# from app.services.test_2 import build_graph_complete_analysis

logger = structlog.get_logger()

# Initialize the limiter (usually passed from your main app)
limiter = Limiter(key_func=get_remote_address)
router = APIRouter()

class RetailRequest(BaseModel):
    query: str = Field(..., min_length=5, max_length=1000)




# @router.post("/analyze-test")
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

    # workflow = RetailStreamingWorkflow()

    

    # Phase 2 (Select the SQL query based on the user query)
    # ========
    # Obtain the query
    # Get the category for which the sql query needs to run
    # Contrsuct the SQL inputs

    graph = build_graph()
    # graph = build_graph_complete_analysis()
    config: RunnableConfig = {"configurable": {"thread_id": "4"}}

    from app.routes.test_2 import initial_state

    initial_state['messages'] = data.query
    state = graph.invoke(initial_state, config)
    print(state)

    return #{ 'analysis_desc': state['analysis_desc'] }

    # Return streaming response
    # return StreamingResponse(
    #     workflow.run_stream(data.query),
    #     media_type="text/event-stream",
    #     headers={
    #         "Cache-Control": "no-cache",
    #         "Connection": "keep-alive",
    #         "X-Accel-Buffering": "no",
    #         "X-Correlation-ID": workflow.correlation_id,
    #         "X-Request-ID": workflow.correlation_id
    #     }
    # )
