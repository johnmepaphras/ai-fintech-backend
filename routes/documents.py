from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from typing import List, Optional
from app.database import get_async_session
from app.models import Document, User
from app.schemas import DocumentResponse
from app.auth import get_current_user
from app.document_processor import get_document_processor
from app.config import get_settings
import logging

router = APIRouter(prefix="/api/documents", tags=["Documents"])
settings = get_settings()
logger = logging.getLogger(__name__)


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    audit_id: Optional[int] = Form(None),
    category: Optional[str] = Form(None),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Upload a document and add to knowledge base"""
    # Validate file size
    file_content = await file.read()
    if len(file_content) > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE} bytes"
        )
    
    # Get file extension
    file_type = file.filename.split(".")[-1].lower() if "." in file.filename else ""
    
    # Validate file type
    allowed_types = ["pdf", "docx", "doc", "xlsx", "xls", "csv", "txt"]
    if file_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not supported. Allowed types: {', '.join(allowed_types)}"
        )
    
    try:
        # Save file
        processor = get_document_processor()
        file_path = await processor.save_uploaded_file(
            file_content,
            file.filename,
            audit_id
        )
        
        # Create document record
        new_document = Document(
            audit_id=audit_id,
            filename=file.filename,
            file_path=str(file_path),
            file_type=file_type,
            file_size=len(file_content),
            uploaded_by=current_user.id,
            category=category,
            is_processed=False,
            processing_status="pending"
        )
        
        session.add(new_document)
        await session.commit()
        await session.refresh(new_document)
        
        # Process document asynchronously (in background)
        try:
            await processor.ingest_document(new_document, session)
        except Exception as e:
            logger.error(f"Error processing document: {e}")
            # Document is saved but processing failed
            pass
        
        return new_document
        
    except Exception as e:
        logger.error(f"Error uploading document: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error uploading document: {str(e)}"
        )


@router.get("", response_model=List[DocumentResponse])
async def list_documents(
    audit_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """List all documents"""
    query = select(Document)
    
    if audit_id:
        query = query.where(Document.audit_id == audit_id)
    
    query = query.offset(skip).limit(limit).order_by(Document.created_at.desc())
    result = await session.execute(query)
    documents = result.scalars().all()
    
    return documents


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Get document by ID"""
    result = await session.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Delete document and remove from knowledge base"""
    result = await session.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    try:
        processor = get_document_processor()
        await processor.delete_document(document, session)
    except Exception as e:
        logger.error(f"Error deleting document: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting document: {str(e)}"
        )


@router.post("/{document_id}/reprocess", response_model=DocumentResponse)
async def reprocess_document(
    document_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Reprocess a document and update knowledge base"""
    result = await session.execute(select(Document).where(Document.id == document_id))
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    try:
        processor = get_document_processor()
        
        # Delete old vectors if they exist
        if document.vector_ids:
            for vector_id in document.vector_ids:
                processor.vector_db.delete(ids=[vector_id])
        
        # Reprocess
        document.is_processed = False
        document.processing_status = "reprocessing"
        document.vector_ids = []
        await session.commit()
        
        await processor.ingest_document(document, session)
        await session.refresh(document)
        
        return document
        
    except Exception as e:
        logger.error(f"Error reprocessing document: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error reprocessing document: {str(e)}"
        )
