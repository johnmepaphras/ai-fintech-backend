"""
FastAPI Streaming Server for the Retail Monitoring LangGraph
=============================================================
Single endpoint:  POST /run

  - No thread_id  → starts a new run
  - With thread_id + user_reply → resumes a paused run

Response: Server-Sent Events (SSE) stream of JSON payloads.

Event types:
  {"type": "started",   "thread_id": "..."}  ← New run created (first event on start)
  {"type": "token",     "content": "..."}    ← LLM token streaming (mid-node)
  {"type": "interrupt", "message": "..."}    ← Graph paused, waiting for user reply
  {"type": "done",      "report":  "..."}    ← Run complete, full report attached
  {"type": "error",     "detail":  "..."}    ← Something went wrong

Run with:
  uvicorn server:app --reload
"""

import json
import uuid
from typing import AsyncIterator, Optional

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel

from app.services.test_2 import build_graph, initial_state_factory

app   = FastAPI(title="Retail Monitor API")
graph = build_graph()


# ─────────────────────────────────────────────
# Request schema
# ─────────────────────────────────────────────
class RunRequest(BaseModel):
    # store_code: str           = "STORE25"
    thread_id:  Optional[str] = None   # Absent on first call; required for resume
    user_reply: Optional[str] = None   # The user's answer to the last interrupt


# ─────────────────────────────────────────────
# SSE helpers
# ─────────────────────────────────────────────
def _sse(payload: dict) -> str:
    """Format a dict as a single SSE data line."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

def _token(text: str)    -> str: return _sse({"type": "token",     "content": text})
def _interrupt(msg: str) -> str: return _sse({"type": "interrupt", "message": msg})
def _done(report: str)   -> str: return _sse({"type": "done",      "report":  report})
def _error(detail: str)  -> str: return _sse({"type": "error",     "detail":  detail})


# ─────────────────────────────────────────────
# Core streaming generator
# ─────────────────────────────────────────────
async def _stream_run(thread_id: str, invocation) -> AsyncIterator[str]:
    """
    Runs the graph via astream_events and yields SSE strings.

    `invocation` is either:
      - an initial State dict  (first call)
      - a Command(resume=...)  (subsequent calls)
    """
    config = {"configurable": {"thread_id": thread_id}}

    try:
        async for event in graph.astream_events(invocation, config, version="v2"):
            kind = event["event"]
            name = event.get("name", "")

            # ── Stream LLM tokens from any chat model call ──────────────
            if kind == "on_chat_model_stream":
                chunk = event["data"].get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    yield _token(chunk.content)

            # ── Node finished — check for interrupt or completion ────────
            elif kind == "on_chain_end" and name == "LangGraph":
                output = event["data"].get("output", {})

                # Graph hit an interrupt() — pause and ask the client
                interrupts = output.get("__interrupt__", [])
                if interrupts:
                    yield _interrupt(interrupts[0].value)
                    return   # Stop streaming; client must POST /run again with user_reply

                # Graph ran to END — emit the final report
                report = output.get("final_report", "")
                yield _done(report)
                return

    except Exception as e:
        yield _error(str(e))


# ─────────────────────────────────────────────
# POST /run  — single endpoint for start + resume
# ─────────────────────────────────────────────
@app.post("/run")
async def run(req: RunRequest):
    """
    Start or resume a monitoring run, streaming SSE events back to the client.

    First call:   POST /run  {"store_code": "STORE25"}
    Resume calls: POST /run  {"thread_id": "<id>", "user_reply": "<answer>"}
    """
    # ── Resume ──────────────────────────────────────────────────────────
    if req.thread_id:
        if not req.user_reply:
            async def _bad():
                yield _error("user_reply is required when resuming with a thread_id.")
            return StreamingResponse(_bad(), media_type="text/event-stream")

        invocation = Command(resume=req.user_reply)
        thread_id  = req.thread_id

        return StreamingResponse(
            _stream_run(thread_id, invocation),
            media_type="text/event-stream",
        )

    # ── Start ────────────────────────────────────────────────────────────
    thread_id  = '6' #str(uuid.uuid4())
    invocation = initial_state_factory()

    async def _start_stream():
        # Emit thread_id first so the client can save it before any other events arrive
        yield _sse({"type": "started", "thread_id": thread_id})
        async for chunk in _stream_run(thread_id, invocation):
            yield chunk

    return StreamingResponse(_start_stream(), media_type="text/event-stream")
