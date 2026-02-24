import asyncio
import json
import uuid
from pprint import pprint

import structlog
from fastapi import APIRouter, FastAPI, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address

from app.services.retail_v2 import (
    create_graph,
)

logger = structlog.get_logger()

app_graph = create_graph()

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)

class QueryRequest(BaseModel):
    query: str
    thread_id: str

@router.post("/analyze-retail")
@limiter.limit("10/minute")  # Rate limiting: 10 requests per minute per IP
async def analyze_stream(
    request: Request,
    data: QueryRequest  # FastAPI looks for this in the request body
):
    # Validate query
    if not data.query or len(data.query) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at least 5 characters long"
        )
    
    if len(data.query) > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at most 1000 characters long"
        )
    
    config = {"configurable": {"thread_id": data.thread_id}}
    input_state = {
        "user_query": data.query, 
        "thread_id": data.thread_id,
        "iterations": 0
    }

    # 1. Define an internal generator function
    async def event_streamer():
        try:
            # Use .astream for async compatibility with FastAPI
            async for chunk in app_graph.astream(
                input_state, 
                config, 
                stream_mode="updates"
            ):
                # LangGraph 'updates' mode returns a dict: {node_name: {state_updates}}
                # We stringify it for the SSE format
                pprint('chunk= ', chunk)
                data = json.dumps(chunk)
                yield f"data: {data}\n\n"
                
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"    
    
    # 2. Return the generator wrapped in StreamingResponse
    return StreamingResponse(
        event_streamer(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no", # Critical for Nginx/Proxies
        }
    )    
 

#  Use only for local testing
# @router.post("/chat3")
async def chat_endpoint(request: QueryRequest):
    """
    Initial entry point. Analyzes query and provides a plan.
    Stops at the interrupt defined in test_3.py.
    """
    config = {"configurable": {"thread_id": request.thread_id}}
    input_state = {
        "user_query": request.query, 
        "thread_id": request.thread_id,
        "iterations": 0
    }
    
    try:
        # Run until the interrupt_before=["generate_sql"]
        await app_graph.ainvoke(input_state, config)
        
        # Retrieve the state to show the user the identified scenario and plan
        current_state = await app_graph.aget_state(config)

        print('FINAL STATE')
        print(30*'##')
        pprint(current_state)

        return {
            "status": "waiting_for_confirmation",
            "scenario": current_state.values.get("scenario"),
            "plan": current_state.values.get("plan"),
            "summary": current_state.values.get("summary"),
            "actions": current_state.values.get("actions"),
            "thread_id": request.thread_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
