"""Node-related schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from enum import Enum


class NodeType(str, Enum):
    """Node type enum."""

    LLM = "llm"
    DATA = "data"
    ANALYTICS = "analytics"
    CONDITIONAL = "conditional"
    INTEGRATION = "integration"
    START = "start"
    END = "end"


class NodeCreate(BaseModel):
    """Schema for creating a node."""

    workflow_id: str
    name: str = Field(..., min_length=1, max_length=255)
    node_type: NodeType
    config: Dict[str, Any] = Field(default_factory=dict)
    position: Dict[str, float] = Field(default_factory=lambda: {"x": 0, "y": 0})
    description: Optional[str] = Field(None, max_length=1000)


class NodeUpdate(BaseModel):
    """Schema for updating a node."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    config: Optional[Dict[str, Any]] = None
    position: Optional[Dict[str, float]] = None
    description: Optional[str] = Field(None, max_length=1000)


class NodeConnection(BaseModel):
    """Schema for node connections."""

    source_node_id: str
    target_node_id: str
    condition: Optional[str] = None
    label: Optional[str] = None


class NodeResponse(BaseModel):
    """Schema for node responses."""

    id: str
    workflow_id: str
    name: str
    node_type: NodeType
    config: Dict[str, Any]
    position: Dict[str, float]
    description: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class NodeListResponse(BaseModel):
    """Schema for node list responses."""

    nodes: List[NodeResponse]
    connections: List[NodeConnection]


class NodeTemplate(BaseModel):
    """Schema for node templates."""

    id: str
    name: str
    node_type: NodeType
    description: str
    default_config: Dict[str, Any]
    category: str
    icon: Optional[str] = None


class NodeExecutionRequest(BaseModel):
    """Schema for node execution requests."""

    input_data: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)


class NodeExecutionResponse(BaseModel):
    """Schema for node execution responses."""

    node_id: str
    success: bool
    output_data: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    duration_ms: Optional[int] = None
    logs: List[str] = Field(default_factory=list)
