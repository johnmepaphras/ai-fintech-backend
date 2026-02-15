from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from typing import Dict, List
from datetime import datetime
import json
import logging
import asyncio
from app.database import get_async_session
from app.models import (
    ChatSession, ChatMessage, MessageRole, 
    AuditStepProgress, User, Audit
)
from app.agents import get_agents_factory
from app.schemas import WSMessage, ProgressUpdate
from jose import jwt, JWTError
from app.config import get_settings

router = APIRouter()
settings = get_settings()
logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manage WebSocket connections"""
    
    def __init__(self):
        self.active_connections: Dict[int, WebSocket] = {}
    
    async def connect(self, websocket: WebSocket, session_id: int):
        await websocket.accept()
        self.active_connections[session_id] = websocket
        logger.info(f"WebSocket connected for session {session_id}")
    
    def disconnect(self, session_id: int):
        if session_id in self.active_connections:
            del self.active_connections[session_id]
            logger.info(f"WebSocket disconnected for session {session_id}")
    
    async def send_message(self, session_id: int, message: dict):
        if session_id in self.active_connections:
            try:
                await self.active_connections[session_id].send_json(message)
            except Exception as e:
                logger.error(f"Error sending message to session {session_id}: {e}")
    
    async def send_progress(
        self, 
        session_id: int, 
        step_name: str,
        step_order: int,
        status: str,
        progress_percentage: int,
        message: str,
        agent_name: str = None
    ):
        """Send progress update to frontend"""
        progress_data = {
            "type": "progress",
            "data": {
                "step_name": step_name,
                "step_order": step_order,
                "status": status,
                "progress_percentage": progress_percentage,
                "message": message,
                "agent_name": agent_name,
                "timestamp": datetime.utcnow().isoformat()
            }
        }
        await self.send_message(session_id, progress_data)


manager = ConnectionManager()


async def get_user_from_token(token: str, session: AsyncSession) -> User:
    """Validate token and get user"""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: int = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    return user


async def create_or_get_session(
    session_id: int | None,
    user_id: int,
    audit_id: int | None,
    db_session: AsyncSession
) -> ChatSession:
    """Create new session or get existing one"""
    if session_id:
        result = await db_session.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id
            )
        )
        chat_session = result.scalar_one_or_none()
        if chat_session:
            return chat_session
    
    # Create new session
    new_session = ChatSession(
        user_id=user_id,
        audit_id=audit_id,
        title="New Audit Session"
    )
    db_session.add(new_session)
    await db_session.commit()
    await db_session.refresh(new_session)
    return new_session


async def save_message(
    session_id: int,
    role: MessageRole,
    content: str,
    metadata: dict,
    db_session: AsyncSession
) -> ChatMessage:
    """Save chat message to database"""
    message = ChatMessage(
        session_id=session_id,
        role=role,
        content=content,
        metadata=metadata
    )
    db_session.add(message)
    await db_session.commit()
    await db_session.refresh(message)
    return message


async def save_step_progress(
    session_id: int,
    step_name: str,
    step_order: int,
    status: str,
    progress_percentage: int,
    agent_name: str,
    result: dict,
    db_session: AsyncSession
) -> AuditStepProgress:
    """Save audit step progress"""
    # Check if step exists
    query = await db_session.execute(
        select(AuditStepProgress).where(
            AuditStepProgress.session_id == session_id,
            AuditStepProgress.step_order == step_order
        )
    )
    step_progress = query.scalar_one_or_none()
    
    if step_progress:
        # Update existing
        step_progress.status = status
        step_progress.progress_percentage = progress_percentage
        step_progress.agent_name = agent_name
        step_progress.result = result
        if status == "in_progress" and not step_progress.started_at:
            step_progress.started_at = datetime.utcnow()
        if status == "completed":
            step_progress.completed_at = datetime.utcnow()
    else:
        # Create new
        step_progress = AuditStepProgress(
            session_id=session_id,
            step_name=step_name,
            step_order=step_order,
            status=status,
            progress_percentage=progress_percentage,
            agent_name=agent_name,
            result=result,
            started_at=datetime.utcnow() if status == "in_progress" else None,
            completed_at=datetime.utcnow() if status == "completed" else None
        )
        db_session.add(step_progress)
    
    await db_session.commit()
    await db_session.refresh(step_progress)
    return step_progress


async def execute_audit_workflow(
    query: str,
    session_id: int,
    audit_id: int | None,
    websocket: WebSocket,
    db_session: AsyncSession
):
    """Execute the audit workflow with progress updates"""
    
    # Define audit workflow steps
    workflow_steps = [
        {"name": "Planning & Risk Assessment", "order": 1, "agent": "Risk Assessment Agent"},
        {"name": "Control Testing", "order": 2, "agent": "Compliance Agent"},
        {"name": "Evidence Collection", "order": 3, "agent": "Evidence Collection Agent"},
        {"name": "Substantive Procedures", "order": 4, "agent": "Testing Agent"},
        {"name": "Finding Documentation", "order": 5, "agent": "Testing Agent"},
        {"name": "Report Drafting", "order": 6, "agent": "Report Agent"},
        {"name": "Management Review", "order": 7, "agent": "Internal Audit Team Lead"}
    ]
    
    try:
        # Get agents
        factory = get_agents_factory()
        team_lead = factory.create_audit_team_lead()
        
        # Send initial progress
        await manager.send_progress(
            session_id=session_id,
            step_name="Initializing Audit",
            step_order=0,
            status="in_progress",
            progress_percentage=0,
            message="Starting audit workflow..."
        )
        
        # Execute workflow step by step
        full_response = ""
        
        for step in workflow_steps:
            step_name = step["name"]
            step_order = step["order"]
            agent_name = step["agent"]
            
            # Send step started
            await manager.send_progress(
                session_id=session_id,
                step_name=step_name,
                step_order=step_order,
                status="in_progress",
                progress_percentage=int((step_order - 1) / len(workflow_steps) * 100),
                message=f"Executing {step_name}...",
                agent_name=agent_name
            )
            
            # Save step progress
            await save_step_progress(
                session_id=session_id,
                step_name=step_name,
                step_order=step_order,
                status="in_progress",
                progress_percentage=int((step_order - 1) / len(workflow_steps) * 100),
                agent_name=agent_name,
                result={},
                db_session=db_session
            )
            
            # Build context-aware prompt
            step_query = f"""
{query}

Current Step: {step_name}
Step {step_order} of {len(workflow_steps)}

Focus on: {step_name}
Agent: {agent_name}

Please provide detailed analysis and findings for this step.
"""
            
            # Execute agent
            try:
                # Stream response
                response_chunks = []
                async for chunk in team_lead.astream(step_query):
                    chunk_text = str(chunk)
                    response_chunks.append(chunk_text)
                    
                    # Send incremental update
                    await manager.send_message(session_id, {
                        "type": "message_chunk",
                        "data": {
                            "step_order": step_order,
                            "chunk": chunk_text
                        }
                    })
                
                step_response = "".join(response_chunks)
                full_response += f"\n\n## {step_name}\n\n{step_response}"
                
                # Send step completed
                await manager.send_progress(
                    session_id=session_id,
                    step_name=step_name,
                    step_order=step_order,
                    status="completed",
                    progress_percentage=int(step_order / len(workflow_steps) * 100),
                    message=f"Completed {step_name}",
                    agent_name=agent_name
                )
                
                # Save completed step
                await save_step_progress(
                    session_id=session_id,
                    step_name=step_name,
                    step_order=step_order,
                    status="completed",
                    progress_percentage=int(step_order / len(workflow_steps) * 100),
                    agent_name=agent_name,
                    result={"response": step_response[:1000]},  # Truncate for storage
                    db_session=db_session
                )
                
            except Exception as e:
                logger.error(f"Error in step {step_name}: {e}")
                await manager.send_progress(
                    session_id=session_id,
                    step_name=step_name,
                    step_order=step_order,
                    status="failed",
                    progress_percentage=int((step_order - 1) / len(workflow_steps) * 100),
                    message=f"Error in {step_name}: {str(e)}",
                    agent_name=agent_name
                )
                
                await save_step_progress(
                    session_id=session_id,
                    step_name=step_name,
                    step_order=step_order,
                    status="failed",
                    progress_percentage=int((step_order - 1) / len(workflow_steps) * 100),
                    agent_name=agent_name,
                    result={},
                    db_session=db_session
                )
                raise
            
            # Small delay between steps
            await asyncio.sleep(0.5)
        
        # Send completion
        await manager.send_message(session_id, {
            "type": "complete",
            "data": {
                "message": "Audit workflow completed successfully",
                "full_response": full_response
            }
        })
        
        return full_response
        
    except Exception as e:
        logger.error(f"Error executing audit workflow: {e}")
        await manager.send_message(session_id, {
            "type": "error",
            "data": {
                "error": str(e)
            }
        })
        raise


@router.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    """WebSocket endpoint for real-time chat with progress updates"""
    session_id = None
    
    try:
        # Get token from query params
        token = websocket.query_params.get("token")
        if not token:
            await websocket.close(code=1008, reason="Missing authentication token")
            return
        
        # Create database session
        async for db_session in get_async_session():
            # Validate user
            try:
                user = await get_user_from_token(token, db_session)
            except HTTPException:
                await websocket.close(code=1008, reason="Invalid authentication token")
                return
            
            # Accept connection
            await websocket.accept()
            
            # Send connection confirmation
            await websocket.send_json({
                "type": "connected",
                "data": {"message": "Connected to audit system"}
            })
            
            while True:
                try:
                    # Receive message
                    data = await websocket.receive_json()
                    
                    query = data.get("query")
                    session_id_param = data.get("session_id")
                    audit_id = data.get("audit_id")
                    
                    if not query:
                        await websocket.send_json({
                            "type": "error",
                            "data": {"error": "Query is required"}
                        })
                        continue
                    
                    # Create or get session
                    chat_session = await create_or_get_session(
                        session_id_param,
                        user.id,
                        audit_id,
                        db_session
                    )
                    session_id = chat_session.id
                    
                    # Register connection
                    manager.active_connections[session_id] = websocket
                    
                    # Save user message
                    await save_message(
                        session_id=session_id,
                        role=MessageRole.USER,
                        content=query,
                        metadata={"audit_id": audit_id},
                        db_session=db_session
                    )
                    
                    # Execute workflow
                    response = await execute_audit_workflow(
                        query=query,
                        session_id=session_id,
                        audit_id=audit_id,
                        websocket=websocket,
                        db_session=db_session
                    )
                    
                    # Save assistant message
                    await save_message(
                        session_id=session_id,
                        role=MessageRole.ASSISTANT,
                        content=response,
                        metadata={"workflow_completed": True},
                        db_session=db_session
                    )
                    
                except WebSocketDisconnect:
                    logger.info(f"WebSocket disconnected for session {session_id}")
                    break
                except json.JSONDecodeError:
                    await websocket.send_json({
                        "type": "error",
                        "data": {"error": "Invalid JSON format"}
                    })
                except Exception as e:
                    logger.error(f"Error in WebSocket handler: {e}")
                    await websocket.send_json({
                        "type": "error",
                        "data": {"error": str(e)}
                    })
    
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        if session_id:
            manager.disconnect(session_id)


# REST endpoints for chat history
chat_router = APIRouter(prefix="/api/chat", tags=["Chat"])


@chat_router.get("/sessions")
async def list_chat_sessions(
    skip: int = 0,
    limit: int = 100,
    db_session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """List user's chat sessions"""
    result = await db_session.execute(
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
        .offset(skip)
        .limit(limit)
    )
    sessions = result.scalars().all()
    return sessions


@chat_router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: int,
    db_session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Get messages for a session"""
    # Verify session belongs to user
    result = await db_session.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id
        )
    )
    session = result.scalar_one_or_none()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get messages
    result = await db_session.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
    )
    messages = result.scalars().all()
    return messages


@chat_router.get("/sessions/{session_id}/progress")
async def get_session_progress(
    session_id: int,
    db_session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Get audit workflow progress for a session"""
    # Verify session belongs to user
    result = await db_session.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id
        )
    )
    session = result.scalar_one_or_none()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get progress
    result = await db_session.execute(
        select(AuditStepProgress)
        .where(AuditStepProgress.session_id == session_id)
        .order_by(AuditStepProgress.step_order)
    )
    progress = result.scalars().all()
    return progress
