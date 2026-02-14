"""Workflow-related schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from enum import Enum


class WorkflowStatus(str, Enum):
    """Workflow status enum."""

    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"
    ERROR = "error"


class WorkflowCreate(BaseModel):
    """Schema for creating a workflow."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    config: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    is_template: bool = False


class WorkflowUpdate(BaseModel):
    """Schema for updating a workflow."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    config: Optional[Dict[str, Any]] = None
    status: Optional[WorkflowStatus] = None
    tags: Optional[List[str]] = None
    is_template: Optional[bool] = None


class WorkflowResponse(BaseModel):
    """Schema for workflow responses."""

    id: str
    name: str
    description: Optional[str] = None
    config: Dict[str, Any]
    status: WorkflowStatus
    tags: List[str]
    is_template: bool
    created_by: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    last_executed_at: Optional[datetime] = None
    execution_count: int = 0
    average_execution_time_ms: Optional[float] = None

    model_config = {"from_attributes": True}


class WorkflowListResponse(BaseModel):
    """Schema for workflow list responses."""

    workflows: List[WorkflowResponse]
    total: int
    page: int
    page_size: int


class WorkflowExecutionRequest(BaseModel):
    """Schema for workflow execution requests."""

    input_data: Dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(5, ge=1, le=10)
    async_mode: bool = True


class WorkflowValidationRequest(BaseModel):
    """Schema for workflow validation requests."""

    config: Dict[str, Any]


class WorkflowValidationResponse(BaseModel):
    """Schema for workflow validation responses."""

    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
