"""Nodes Endpoints"""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import List

router = APIRouter(prefix="/nodes", tags=["nodes"])


class NodeResponse(BaseModel):
    id: str
    name: str
    type: str


@router.get("/", response_model=List[NodeResponse])
async def list_nodes():
    """List available node types."""
    return [
        NodeResponse(id="llm", name="LLM Node", type="llm"),
        NodeResponse(id="data", name="Data Node", type="data"),
        NodeResponse(id="analytics", name="Analytics Node", type="analytics"),
        NodeResponse(id="conditional", name="Conditional Node", type="conditional"),
        NodeResponse(id="integration", name="Integration Node", type="integration"),
    ]
