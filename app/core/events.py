"""
Application startup and shutdown events
"""

from typing import Any, Callable

from app.core.logging import get_logger

logger = get_logger(__name__)


class StartupEvent:
    """Handler for application startup events."""

    def __init__(self):
        self.handlers: list[Callable[[], Any]] = []

    def register(self, handler: Callable[[], Any]) -> None:
        """Register a startup handler."""
        self.handlers.append(handler)

    async def trigger(self) -> None:
        """Trigger all startup handlers."""
        logger.info("Running startup handlers...")
        for handler in self.handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler()
                else:
                    handler()
                logger.info(f"Startup handler {handler.__name__} completed")
            except Exception as e:
                logger.error(f"Startup handler {handler.__name__} failed: {e}")


class ShutdownEvent:
    """Handler for application shutdown events."""

    def __init__(self):
        self.handlers: list[Callable[[], Any]] = []

    def register(self, handler: Callable[[], Any]) -> None:
        """Register a shutdown handler."""
        self.handlers.append(handler)

    async def trigger(self) -> None:
        """Trigger all shutdown handlers."""
        logger.info("Running shutdown handlers...")
        for handler in self.handlers:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler()
                else:
                    handler()
                logger.info(f"Shutdown handler {handler.__name__} completed")
            except Exception as e:
                logger.error(f"Shutdown handler {handler.__name__} failed: {e}")


import asyncio

startup = StartupEvent()
shutdown = ShutdownEvent()
