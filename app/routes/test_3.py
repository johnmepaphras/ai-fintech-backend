import asyncio
import json
from pprint import pprint

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.test_3 import create_graph  # Importing the graph from your test_3.py

app_graph = create_graph()

router = APIRouter()

class QueryRequest(BaseModel):
    query: str
    thread_id: str

@router.post("/chat3")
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

@router.get("/stream3/{thread_id}")
async def stream_results(thread_id: str):
    """
    Resumes execution after user confirmation and streams progress.
    """
    async def event_generator():
        config = {"configurable": {"thread_id": thread_id}}
        
        # Resume execution from the checkpoint by passing None as input
        async for event in app_graph.astream(None, config, stream_mode="values"):
            payload = {}
            
            # Check for specific state updates to notify the user
            if event.get("error"):
                payload = {"status": "retrying", "error": event["error"]}
            elif event.get("interpretation"):
                payload = {"status": "complete", "recommendation": event["interpretation"]}
            elif event.get("sql_query"):
                payload = {"status": "executing", "step": "Running SQL Analysis"}
            
            if payload:
                yield f"data: {json.dumps(payload)}\n\n"
            
            # Small delay for visual pacing in the UI
            await asyncio.sleep(0.2)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
