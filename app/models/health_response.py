from typing import Dict
from pydantic import BaseModel

class HealthResponse(BaseModel):
    """Health check response model"""
    status: str
    timestamp: str
    version: str
    dependencies: Dict[str, str]
    uptime_seconds: float
