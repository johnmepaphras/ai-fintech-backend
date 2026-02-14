"""Session Schemas"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class SessionBase(BaseModel):
    """Base session schema."""

    user_id: str
    room_id: Optional[str] = None
    thread_id: Optional[str] = None
    status: str = "active"
    extra_metadata: Optional[Dict[str, Any]] = None


class SessionCreate(SessionBase):
    """Schema for creating a session."""

    pass


class SessionUpdate(BaseModel):
    """Schema for updating a session."""

    status: Optional[str] = None
    extra_metadata: Optional[Dict[str, Any]] = None


class SessionResponse(SessionBase):
    """Schema for session response."""

    id: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SessionFileBase(BaseModel):
    """Base session file schema."""

    session_id: str
    blob_uri: str
    file_name: str
    file_type: str
    file_size: Optional[int] = None
    description: Optional[str] = None
    extra_metadata: Optional[Dict[str, Any]] = None


class SessionFileCreate(SessionFileBase):
    """Schema for creating a session file."""

    pass


class SessionFileUpdate(BaseModel):
    """Schema for updating a session file."""

    status: Optional[str] = None
    extra_metadata: Optional[Dict[str, Any]] = None
    description: Optional[str] = None


class SessionFileResponse(SessionFileBase):
    """Schema for session file response."""

    id: str
    status: str
    uploaded_at: datetime
    processed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AnalyticsStep(BaseModel):
    """Schema for analytics step."""

    step_number: int
    name: str
    status: str = Field(..., description="pending, running, completed, error")
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Optional[Dict[str, Any]] = None


class AnalyticsRunBase(BaseModel):
    """Base analytics run schema."""

    session_id: str
    query: str


class AnalyticsRunCreate(AnalyticsRunBase):
    """Schema for creating an analytics run."""

    pass


class AnalyticsRunResponse(AnalyticsRunBase):
    """Schema for analytics run response."""

    id: str
    status: str
    result: Optional[Dict[str, Any]] = None
    steps: Optional[List[AnalyticsStep]] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SessionWithFiles(SessionResponse):
    """Schema for session with files."""

    files: List[SessionFileResponse] = []


class FileUploadRequest(BaseModel):
    """Schema for file upload request."""

    file_name: str
    file_type: str
    description: Optional[str] = None
    extra_metadata: Optional[Dict[str, Any]] = None


class FileUploadResponse(BaseModel):
    """Schema for file upload response."""

    upload_url: str
    session_file_id: str
    blob_path: str


class SessionFilesList(BaseModel):
    """Schema for listing session files."""

    session_id: str
    files: List[SessionFileResponse]
    total_count: int


class AnalyticsStreamEvent(BaseModel):
    """Schema for analytics streaming event."""

    event_type: str = Field(..., description="step, progress, result, error, complete")
    run_id: str
    step: Optional[AnalyticsStep] = None
    data: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
