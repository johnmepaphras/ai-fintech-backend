"""
Slikk AI FinTech
"""
# lib imports
import time
import uuid
from datetime import datetime
from enum import Enum

import structlog

# from agno.models.openai import OpenAIChat
from agno.models.azure import AzureOpenAI
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

# local imports
from app.config import settings
from app.models.health_response import HealthResponse
from app.routes import internal_audit, retail_v2
from app.services.circuit_state import llm_circuit_breaker
from app.utils.executor import cpu_executor

logger = structlog.get_logger()

# ============================================================
# FASTAPI APPLICATION SETUP
# ============================================================

app = FastAPI(
    title="Slikk Enterprise Analytics API",
    version="1.0.0",
    description="Production-grade streaming analytics with comprehensive error handling"
)

# Rate limiting setup
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS configuration for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID", "X-Request-ID"]
)

app.include_router(internal_audit.router)
app.include_router(retail_v2.router)

@app.middleware("http")
async def add_correlation_id(request: Request, call_next):
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    # Store correlation ID in context for logging
    structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    return response


# ============================================================
# API ENDPOINTS WITH RATE LIMITING
# ============================================================

@app.get("/", response_model=dict)
def root():
    """
    Root endpoint - basic service info.
    
    Returns:
        Basic service information
    """
    return {
        "service": "Enterprise Analytics API",
        "version": "2.0.0",
        "status": "operational",
        "endpoints": {
            "health": "/health",
            "analyze": "/analyze?query=<your_question>&folder=<data_path>",
            "docs": "/docs"
        }
    }


# Initialize OpenAI model with error handling
try:
    # model = OpenAIChat(
    #     id=settings.openrouter.model,
    #     temperature=settings.openrouter.temp,
    #     base_url=settings.openrouter.base_url,
    #     api_key=settings.openrouter.api_key
    # )
    model = AzureOpenAI(
        id=settings.azure_openai.deployment,
        api_key=settings.azure_openai.api_key,
        azure_endpoint=settings.azure_openai.endpoint,
    )

    logger.info("model_initialized", model_id=settings.azure_openai.deployment)
except Exception as e:
    logger.error("model_initialization_failed", error=str(e))
    # Allow app to start but operations will fail gracefully
    model = None


@app.get("/health", response_model=HealthResponse)
def health_check():
    """
    Comprehensive health check endpoint.
    
    Checks:
    - API availability
    - Model initialization status
    - Circuit breaker state
    
    Returns:
        Detailed health status
    """
    start_time = getattr(app.state, 'start_time', time.time())
    uptime = time.time() - start_time
    
    dependencies = {
        "llm_model": "healthy" if model is not None else "unavailable",
        "circuit_breaker": llm_circuit_breaker.state.value,
        "pandas": "healthy",
        "structlog": "healthy"
    }
    
    # Determine overall status
    all_healthy = all(status == "healthy" for status in dependencies.values() if status != "closed")
    status_value = "healthy" if all_healthy else "degraded"
    
    return HealthResponse(
        status=status_value,
        timestamp=datetime.utcnow().isoformat(),
        version="2.0.0",
        dependencies=dependencies,
        uptime_seconds=round(uptime, 2)
    )



# ============================================================
# STARTUP/SHUTDOWN EVENTS
# ============================================================

@app.on_event("startup")
async def startup_event():
    """Initialize application state on startup"""
    app.state.start_time = time.time()
    logger.info("application_startup", version="2.0.0", status="ready")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on application shutdown"""
    uptime = time.time() - app.state.start_time
    
    # Properly shutdown thread pool
    cpu_executor.shutdown(wait=True)
    
    # For async database engine, it should be disposed
    from app.services.retail_v2 import engine as retail_engine
    await retail_engine.dispose()
    
    logger.info("application_shutdown", uptime_seconds=uptime)


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Custom HTTP exception handler with logging"""
    logger.warning(
        "http_exception",
        status_code=exc.status_code,
        detail=exc.detail,
        path=request.url.path,
        client_ip=request.client.host
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler"""
    correlation_id = str(uuid.uuid4())
    logger.error(
        "unhandled_exception",
        correlation_id=correlation_id,
        error=str(exc),
        path=request.url.path,
        client_ip=request.client.host,
        exc_info=True
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal server error",
            "correlation_id": correlation_id,
            "message": "An unexpected error occurred. Please try again.",
            "timestamp": datetime.utcnow().isoformat()
        }
    )




if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app", 
        host="0.0.0.0",
        port=settings.port,
        log_level="debug",
        reload=True
    )
