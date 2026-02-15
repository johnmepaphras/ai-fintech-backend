from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from app.models import UserRole, AuditStatus, MessageRole


# Auth Schemas
class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    user_id: Optional[int] = None


class UserLogin(BaseModel):
    username: str
    password: str


class UserCreate(BaseModel):
    email: EmailStr
    username: str
    password: str
    full_name: str
    role: UserRole = UserRole.AUDITOR


class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# Client Schemas
class ClientCreate(BaseModel):
    name: str
    industry: Optional[str] = None
    description: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None


class ClientUpdate(BaseModel):
    name: Optional[str] = None
    industry: Optional[str] = None
    description: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None
    is_active: Optional[bool] = None


class ClientResponse(BaseModel):
    id: int
    name: str
    industry: Optional[str]
    description: Optional[str]
    contact_email: Optional[str]
    contact_phone: Optional[str]
    address: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Audit Schemas
class AuditCreate(BaseModel):
    title: str
    description: Optional[str] = None
    client_id: int
    risk_level: Optional[str] = None


class AuditUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[AuditStatus] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    risk_level: Optional[str] = None
    findings: Optional[Dict[str, Any]] = None
    recommendations: Optional[Dict[str, Any]] = None


class AuditResponse(BaseModel):
    id: int
    title: str
    description: Optional[str]
    client_id: int
    auditor_id: int
    status: AuditStatus
    start_date: Optional[datetime]
    end_date: Optional[datetime]
    risk_level: Optional[str]
    findings: Dict[str, Any]
    recommendations: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Chat Schemas
class ChatSessionCreate(BaseModel):
    audit_id: Optional[int] = None
    title: str = "New Audit Session"


class ChatSessionResponse(BaseModel):
    id: int
    user_id: int
    audit_id: Optional[int]
    title: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ChatMessageCreate(BaseModel):
    content: str
    metadata: Optional[Dict[str, Any]] = None


class ChatMessageResponse(BaseModel):
    id: int
    session_id: int
    role: MessageRole
    content: str
    metadata: Dict[str, Any]
    tokens_used: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


# Document Schemas
class DocumentUpload(BaseModel):
    audit_id: Optional[int] = None
    category: Optional[str] = None


class DocumentResponse(BaseModel):
    id: int
    audit_id: Optional[int]
    filename: str
    file_type: str
    file_size: int
    uploaded_by: int
    category: Optional[str]
    is_processed: bool
    processing_status: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# Audit Workflow Schemas
class AuditStepUpdate(BaseModel):
    step_name: str
    step_order: int
    status: str
    progress_percentage: int
    agent_name: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


class AuditStepResponse(BaseModel):
    id: int
    session_id: int
    step_name: str
    step_order: int
    status: str
    progress_percentage: int
    agent_name: Optional[str]
    result: Dict[str, Any]
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


# WebSocket Message Schemas
class WSMessage(BaseModel):
    type: str  # "progress", "message", "error", "complete"
    data: Dict[str, Any]


class ProgressUpdate(BaseModel):
    step_name: str
    step_order: int
    status: str
    progress_percentage: int
    message: str
    agent_name: Optional[str] = None


class AuditRequest(BaseModel):
    query: str
    session_id: Optional[int] = None
    audit_id: Optional[int] = None
    context: Optional[Dict[str, Any]] = None
