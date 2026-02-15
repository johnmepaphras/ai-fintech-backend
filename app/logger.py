import logging
import sys
import structlog
from typing import Any

#local imports
from app.config import settings

def setup_logging(environment: str = "prod"):
    # 1. Standard library logging config
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=logging.INFO,
    )

    # 2. Shared processors for both JSON and Console
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if environment == "prod":
        # Production: Pure JSON output
        processors = shared_processors + [structlog.processors.JSONRenderer()]
    else:
        # Development: Pretty, colorful console output
        processors = shared_processors + [structlog.dev.ConsoleRenderer()]

    structlog.configure(
        processors=processors,
        cache_logger_on_first_use=True,
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(),
    )

# Initialize using your Pydantic settings from earlier
# setup_logging(environment=settings.environment)
# logger = structlog.get_logger()

# use uvicorn logger - overwrite any exisitng format
logger = logging.getLogger("uvicorn.error")
