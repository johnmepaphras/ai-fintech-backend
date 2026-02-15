from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from typing import List
from app.database import get_async_session
from app.models import Client, Audit, User
from app.schemas import (
    ClientCreate, ClientUpdate, ClientResponse,
    AuditCreate, AuditUpdate, AuditResponse
)
from app.auth import get_current_user
from datetime import datetime

# Client Router
client_router = APIRouter(prefix="/api/clients", tags=["Clients"])


@client_router.post("", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
async def create_client(
    client_data: ClientCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Create a new client"""
    new_client = Client(**client_data.model_dump())
    session.add(new_client)
    await session.commit()
    await session.refresh(new_client)
    return new_client


@client_router.get("", response_model=List[ClientResponse])
async def list_clients(
    skip: int = 0,
    limit: int = 100,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """List all clients"""
    result = await session.execute(
        select(Client).where(Client.is_active == True).offset(skip).limit(limit)
    )
    clients = result.scalars().all()
    return clients


@client_router.get("/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Get client by ID"""
    result = await session.execute(select(Client).where(Client.id == client_id))
    client = result.scalar_one_or_none()
    
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    return client


@client_router.patch("/{client_id}", response_model=ClientResponse)
async def update_client(
    client_id: int,
    client_data: ClientUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Update client"""
    result = await session.execute(select(Client).where(Client.id == client_id))
    client = result.scalar_one_or_none()
    
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    # Update fields
    update_data = client_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(client, key, value)
    
    client.updated_at = datetime.utcnow()
    session.add(client)
    await session.commit()
    await session.refresh(client)
    
    return client


@client_router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(
    client_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Soft delete client"""
    result = await session.execute(select(Client).where(Client.id == client_id))
    client = result.scalar_one_or_none()
    
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    client.is_active = False
    client.updated_at = datetime.utcnow()
    session.add(client)
    await session.commit()


# Audit Router
audit_router = APIRouter(prefix="/api/audits", tags=["Audits"])


@audit_router.post("", response_model=AuditResponse, status_code=status.HTTP_201_CREATED)
async def create_audit(
    audit_data: AuditCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Create a new audit"""
    # Verify client exists
    result = await session.execute(select(Client).where(Client.id == audit_data.client_id))
    client = result.scalar_one_or_none()
    
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    new_audit = Audit(
        **audit_data.model_dump(),
        auditor_id=current_user.id,
        start_date=datetime.utcnow()
    )
    
    session.add(new_audit)
    await session.commit()
    await session.refresh(new_audit)
    
    return new_audit


@audit_router.get("", response_model=List[AuditResponse])
async def list_audits(
    skip: int = 0,
    limit: int = 100,
    client_id: int = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """List all audits"""
    query = select(Audit)
    
    if client_id:
        query = query.where(Audit.client_id == client_id)
    
    query = query.offset(skip).limit(limit)
    result = await session.execute(query)
    audits = result.scalars().all()
    
    return audits


@audit_router.get("/{audit_id}", response_model=AuditResponse)
async def get_audit(
    audit_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Get audit by ID"""
    result = await session.execute(select(Audit).where(Audit.id == audit_id))
    audit = result.scalar_one_or_none()
    
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    
    return audit


@audit_router.patch("/{audit_id}", response_model=AuditResponse)
async def update_audit(
    audit_id: int,
    audit_data: AuditUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Update audit"""
    result = await session.execute(select(Audit).where(Audit.id == audit_id))
    audit = result.scalar_one_or_none()
    
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    
    # Update fields
    update_data = audit_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(audit, key, value)
    
    audit.updated_at = datetime.utcnow()
    session.add(audit)
    await session.commit()
    await session.refresh(audit)
    
    return audit


@audit_router.delete("/{audit_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_audit(
    audit_id: int,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user)
):
    """Delete audit"""
    result = await session.execute(select(Audit).where(Audit.id == audit_id))
    audit = result.scalar_one_or_none()
    
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    
    await session.delete(audit)
    await session.commit()
