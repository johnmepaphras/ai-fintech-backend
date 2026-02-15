from typing import Optional, List
from datetime import datetime
from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from enum import Enum


class UserRole(str, Enum):
    ADMIN = "admin"
    AUDITOR = "auditor"
    VIEWER = "viewer"


class AuditStatus(str, Enum):
    PLANNING = "planning"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


# User Model
class User(SQLModel, table=True):
    __tablename__ = "users"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    username: str = Field(unique=True, index=True)
    hashed_password: str
    full_name: str
    role: UserRole = Field(default=UserRole.AUDITOR)
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    chat_sessions: List["ChatSession"] = Relationship(back_populates="user")
    audits: List["Audit"] = Relationship(back_populates="auditor")


# Client Model
class Client(SQLModel, table=True):
    __tablename__ = "clients"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    industry: Optional[str] = None
    description: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    audits: List["Audit"] = Relationship(back_populates="client")


# Audit Model
class Audit(SQLModel, table=True):
    __tablename__ = "audits"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    description: Optional[str] = None
    client_id: int = Field(foreign_key="clients.id")
    auditor_id: int = Field(foreign_key="users.id")
    status: AuditStatus = Field(default=AuditStatus.PLANNING)
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    risk_level: Optional[str] = None
    findings: dict = Field(default_factory=dict, sa_column=Column(JSON))
    recommendations: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    client: Client = Relationship(back_populates="audits")
    auditor: User = Relationship(back_populates="audits")
    chat_sessions: List["ChatSession"] = Relationship(back_populates="audit")
    documents: List["Document"] = Relationship(back_populates="audit")


# Chat Session Model
class ChatSession(SQLModel, table=True):
    __tablename__ = "chat_sessions"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id")
    audit_id: Optional[int] = Field(default=None, foreign_key="audits.id")
    title: str = Field(default="New Audit Session")
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    user: User = Relationship(back_populates="chat_sessions")
    audit: Optional[Audit] = Relationship(back_populates="chat_sessions")
    messages: List["ChatMessage"] = Relationship(back_populates="session")


# Chat Message Model
class ChatMessage(SQLModel, table=True):
    __tablename__ = "chat_messages"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="chat_sessions.id")
    role: MessageRole
    content: str
    metadata: dict = Field(default_factory=dict, sa_column=Column(JSON))
    tokens_used: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    session: ChatSession = Relationship(back_populates="messages")


# Document Model for Knowledge Base
class Document(SQLModel, table=True):
    __tablename__ = "documents"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: Optional[int] = Field(default=None, foreign_key="audits.id")
    filename: str
    file_path: str
    file_type: str
    file_size: int
    uploaded_by: int = Field(foreign_key="users.id")
    category: Optional[str] = None
    is_processed: bool = Field(default=False)
    processing_status: Optional[str] = None
    vector_ids: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    metadata: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    audit: Optional[Audit] = Relationship(back_populates="documents")


# Audit Step Progress Model
class AuditStepProgress(SQLModel, table=True):
    __tablename__ = "audit_step_progress"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="chat_sessions.id")
    step_name: str
    step_order: int
    status: str  # pending, in_progress, completed, failed
    progress_percentage: int = Field(default=0)
    agent_name: Optional[str] = None
    result: dict = Field(default_factory=dict, sa_column=Column(JSON))
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# Agent Learning Model
class AgentLearning(SQLModel, table=True):
    __tablename__ = "agent_learning"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    agent_name: str = Field(index=True)
    learning_type: str  # pattern, preference, improvement
    context: str
    learning_data: dict = Field(sa_column=Column(JSON))
    confidence_score: float = Field(default=0.0)
    usage_count: int = Field(default=0)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_used_at: Optional[datetime] = None
