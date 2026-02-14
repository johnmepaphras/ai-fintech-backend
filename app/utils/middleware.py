import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from app.utils.logging_config import get_logger

logger = get_logger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Middleware to add request ID to each request."""

    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id

        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware to log all requests."""

    async def dispatch(self, request: Request, call_next):
        logger.info(
            "Request: %s %s - Request ID: %s",
            request.method,
            request.url.path,
            request.state.request_id,
        )

        response = await call_next(request)

        logger.info(
            "Response: %s %s - Status: %d - Request ID: %s",
            request.method,
            request.url.path,
            response.status_code,
            request.state.request_id,
        )

        return response
