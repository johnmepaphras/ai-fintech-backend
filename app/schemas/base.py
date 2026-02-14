"""Base Pydantic schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    """Base schema with ORM mode."""

    model_config = ConfigDict(from_attributes=True)


class BaseCreateSchema(BaseSchema):
    """Base schema for create operations."""

    pass


class BaseUpdateSchema(BaseSchema):
    """Base schema for update operations."""

    pass


class BaseResponseSchema(BaseSchema):
    """Base schema for responses."""

    id: str
    created_at: datetime
    updated_at: Optional[datetime] = None
