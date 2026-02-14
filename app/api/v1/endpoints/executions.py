"""Executions Endpoints"""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict, Any

router = APIRouter(prefix="/executions", tags=["executions"])


class ExecutionCreate(BaseModel):
    workflow_id: str
    input_data: Dict[str, Any] = {}


class ExecutionResponse(BaseModel):
    id: str
    workflow_id: str
    status: str


@router.post("/", response_model=ExecutionResponse)
async def create_execution(execution: ExecutionCreate):
    """Create a new execution."""
    return ExecutionResponse(
        id="new-id", workflow_id=execution.workflow_id, status="pending"
    )


@router.get("/", response_model=List[ExecutionResponse])
async def list_executions(workflow_id: str = None):
    """List executions."""
    return []


@router.get("/{execution_id}", response_model=ExecutionResponse)
async def get_execution(execution_id: str):
    """Get execution by ID."""
    return ExecutionResponse(id=execution_id, workflow_id="wf-1", status="completed")
