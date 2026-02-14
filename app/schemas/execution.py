"""Execution-related schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from enum import Enum


class ExecutionStatus(str, Enum):
    """Execution status enum."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class ExecutionCreate(BaseModel):
    """Schema for creating an execution."""

    workflow_id: str
    input_data: Dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(5, ge=1, le=10)
    triggered_by: Optional[str] = None
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class ExecutionUpdate(BaseModel):
    """Schema for updating an execution."""

    status: Optional[ExecutionStatus] = None
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    progress: Optional[int] = Field(None, ge=0, le=100)
    current_node_id: Optional[str] = None


class ExecutionStep(BaseModel):
    """Schema for execution step."""

    node_id: str
    node_type: str
    status: ExecutionStatus
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None


class ExecutionResponse(BaseModel):
    """Schema for execution responses."""

    id: str
    workflow_id: str
    workflow_name: Optional[str] = None
    status: ExecutionStatus
    input_data: Dict[str, Any]
    output_data: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    progress: int = 0
    current_node_id: Optional[str] = None
    steps: List[ExecutionStep] = Field(default_factory=list)
    triggered_by: Optional[str] = None
    priority: int = 5
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ExecutionListResponse(BaseModel):
    """Schema for execution list responses."""

    executions: List[ExecutionResponse]
    total: int
    page: int
    page_size: int


class ExecutionFilterRequest(BaseModel):
    """Schema for execution filter requests."""

    workflow_id: Optional[str] = None
    status: Optional[List[ExecutionStatus]] = None
    triggered_by: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class ExecutionCancelRequest(BaseModel):
    """Schema for execution cancellation requests."""

    reason: Optional[str] = None
