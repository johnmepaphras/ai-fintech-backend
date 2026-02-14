"""API Router"""

from fastapi import APIRouter
from app.api.v1.endpoints import (
    health,
    workflows,
    executions,
    analytics,
    nodes,
    sessions,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health.router)
api_router.include_router(workflows.router)
api_router.include_router(executions.router)
api_router.include_router(analytics.router)
api_router.include_router(nodes.router)
api_router.include_router(sessions.router)
