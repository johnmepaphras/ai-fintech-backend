"""Sessions Endpoints"""

import asyncio
import json
from typing import List, Optional
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    File,
    UploadFile,
    status,
    BackgroundTasks,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session as SQLAlchemySession

from app.db.base import get_db
from app.services.session_service import SessionService
from app.services.blob_storage_service import get_blob_storage_service
from app.schemas.session import (
    SessionCreate,
    SessionUpdate,
    SessionResponse,
    SessionWithFiles,
    SessionFileResponse,
    SessionFileUpdate,
    AnalyticsRunCreate,
    AnalyticsRunResponse,
)
from app.core.logging import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_session_service(db: SQLAlchemySession = Depends(get_db)) -> SessionService:
    """Get session service."""
    return SessionService(db)


@router.post("/", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    session_data: SessionCreate,
    service: SessionService = Depends(get_session_service),
):
    """Create a new session."""
    try:
        session = service.create_session(
            user_id=session_data.user_id,
            room_id=session_data.room_id,
            thread_id=session_data.thread_id,
            extra_metadata=session_data.extra_metadata,
        )
        logger.info(f"Created session: {session.id}")
        return session
    except Exception as e:
        logger.error(f"Error creating session: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create session: {str(e)}",
        )


@router.get("/user/{user_id}", response_model=List[SessionResponse])
async def get_user_sessions(
    user_id: str,
    skip: int = 0,
    limit: int = 100,
    service: SessionService = Depends(get_session_service),
):
    """Get all sessions for a user."""
    try:
        sessions = service.get_user_sessions(user_id, skip, limit)
        return sessions
    except Exception as e:
        logger.error(f"Error getting user sessions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get sessions: {str(e)}",
        )


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Get a session by ID."""
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )
    return session


@router.get("/{session_id}/with-files", response_model=SessionWithFiles)
async def get_session_with_files(
    session_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Get a session with all its files."""
    result = service.get_session_with_files(session_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    session = result["session"]
    files = result["files"]

    return SessionWithFiles(
        id=session.id,
        user_id=session.user_id,
        room_id=session.room_id,
        thread_id=session.thread_id,
        status=session.status,
        extra_metadata=session.extra_metadata,
        created_at=session.created_at,
        updated_at=session.updated_at,
        files=[
            SessionFileResponse(
                id=f.id,
                session_id=f.session_id,
                blob_uri=f.blob_uri,
                file_name=f.file_name,
                file_type=f.file_type,
                file_size=f.file_size,
                status=f.status,
                description=f.description,
                extra_metadata=f.extra_metadata,
                uploaded_at=f.uploaded_at,
                processed_at=f.processed_at,
            )
            for f in files
        ],
    )


@router.patch("/{session_id}", response_model=SessionResponse)
async def update_session(
    session_id: str,
    updates: SessionUpdate,
    service: SessionService = Depends(get_session_service),
):
    """Update a session."""
    update_data = updates.dict(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update",
        )

    session = service.update_session(session_id, update_data)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    return session


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Delete a session and all associated files."""
    # First delete files from blob storage
    blob_service = get_blob_storage_service()
    blob_service.delete_session_files(session_id)

    # Delete from database
    if not service.delete_session(session_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    return None


# File endpoints


@router.post(
    "/{session_id}/files",
    response_model=SessionFileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_file(
    session_id: str,
    file: UploadFile = File(...),
    description: Optional[str] = None,
    service: SessionService = Depends(get_session_service),
):
    """Upload a file to a session."""
    # Check session exists
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    try:
        # Read file content
        file_data = await file.read()
        file_size = len(file_data)

        # Upload to Azure Blob Storage
        blob_service = get_blob_storage_service()
        blob_uri = blob_service.upload_file(
            session_id=session_id,
            file_data=file_data,
            file_name=file.filename or "unnamed_file",
            content_type=file.content_type,
        )

        # Add to session
        session_file = service.add_file_to_session(
            session_id=session_id,
            blob_uri=blob_uri,
            file_name=file.filename or "unnamed_file",
            file_type=file.content_type or "application/octet-stream",
            file_size=file_size,
            description=description,
        )

        logger.info(f"Uploaded file {file.filename} to session {session_id}")
        return session_file

    except Exception as e:
        logger.error(f"Error uploading file: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload file: {str(e)}",
        )


@router.get("/{session_id}/files", response_model=List[SessionFileResponse])
async def get_session_files(
    session_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Get all files for a session."""
    files = service.get_session_files(session_id)
    return files


@router.get("/{session_id}/files/ready", response_model=List[SessionFileResponse])
async def get_ready_files(
    session_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Get files that are ready for analysis."""
    files = service.get_ready_files(session_id)
    return files


@router.patch("/files/{file_id}", response_model=SessionFileResponse)
async def update_file(
    file_id: str,
    updates: SessionFileUpdate,
    service: SessionService = Depends(get_session_service),
):
    """Update a file (status, extra_metadata, description)."""
    update_data = updates.dict(exclude_unset=True)
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update",
        )

    file_status = update_data.get("status")
    if not file_status or not isinstance(file_status, str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Status is required and must be a string",
        )

    file = service.update_file_status(
        file_id=file_id,
        status=str(file_status),
        extra_metadata=update_data.get("extra_metadata"),
    )

    if not file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Update description if provided
    if "description" in update_data:
        file.description = update_data["description"]
        service.db.commit()
        service.db.refresh(file)

    return file


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    file_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Delete a file from a session."""
    # Get file info first
    from app.db.repositories.session_repository import SessionFileRepository

    file_repo = SessionFileRepository(service.db)
    file_obj = file_repo.get(file_id)

    if not file_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Delete from blob storage
    blob_service = get_blob_storage_service()
    blob_service.delete_file(str(file_obj.blob_uri))

    # Delete from database
    if not service.remove_file_from_session(file_id):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete file {file_id}",
        )

    return None


# Analytics Run endpoints


@router.post(
    "/{session_id}/analytics",
    response_model=AnalyticsRunResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_analytics_run(
    session_id: str,
    run_data: AnalyticsRunCreate,
    service: SessionService = Depends(get_session_service),
):
    """Create a new analytics run for a session."""
    # Check session exists
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    try:
        run = service.create_analytics_run(
            session_id=session_id,
            query=run_data.query,
        )
        logger.info(f"Created analytics run {run.id} for session {session_id}")
        return run
    except Exception as e:
        logger.error(f"Error creating analytics run: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create analytics run: {str(e)}",
        )


@router.get("/{session_id}/analytics", response_model=List[AnalyticsRunResponse])
async def get_session_analytics(
    session_id: str,
    skip: int = 0,
    limit: int = 100,
    service: SessionService = Depends(get_session_service),
):
    """Get all analytics runs for a session."""
    runs = service.get_session_runs(session_id, skip, limit)
    return runs


@router.get("/analytics/{run_id}", response_model=AnalyticsRunResponse)
async def get_analytics_run(
    run_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Get an analytics run by ID."""
    run = service.get_analytics_run(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analytics run {run_id} not found",
        )
    return run


@router.post("/{session_id}/analytics/execute", response_model=AnalyticsRunResponse)
async def execute_analytics(
    session_id: str,
    query: str,
    background_tasks: BackgroundTasks,
    service: SessionService = Depends(get_session_service),
):
    """Execute analytics with session files (triggers background processing)."""
    # Check session exists
    session = service.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} not found",
        )

    # Get ready files
    files = service.prepare_files_for_analysis(session_id)

    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files ready for analysis in this session",
        )

    # Create analytics run
    run = service.create_analytics_run(session_id=session_id, query=query)

    # Trigger background processing
    from app.queue.tasks.analytics_tasks import process_analytics_run_task

    background_tasks.add_task(
        process_analytics_run_task,
        run_id=run.id,
        session_id=session_id,
        query=query,
        files=files,
    )

    logger.info(f"Triggered background analytics for run {run.id}")

    return run


@router.get("/analytics/{run_id}/stream")
async def stream_analytics(
    run_id: str,
    service: SessionService = Depends(get_session_service),
):
    """Stream analytics progress updates via SSE."""
    # Check run exists
    run = service.get_analytics_run(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Analytics run {run_id} not found",
        )

    from app.services.streaming_service import get_streaming_service

    streaming = get_streaming_service()

    async def event_generator():
        """Generate SSE events."""
        queue = await streaming.subscribe(run_id)

        try:
            while True:
                # Wait for events with timeout
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"data: {json.dumps(event)}\n\n"

                    # Stop if run is complete or errored
                    if event.get("event_type") in ["complete", "error"]:
                        break
                except asyncio.TimeoutError:
                    # Send keepalive
                    yield f"data: {json.dumps({'event_type': 'keepalive'})}\n\n"
        finally:
            streaming.unsubscribe(run_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
