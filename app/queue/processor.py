"""Azure Queue Processor"""

import asyncio
import json
from typing import Any, Callable, Optional

from azure.storage.queue import QueueClient

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class QueueProcessor:
    """Process messages from Azure Queue."""

    def __init__(
        self,
        queue_name: str = None,
        connection_string: str = None,
    ):
        self.queue_name = queue_name or settings.AZURE_QUEUE_NAME
        self.connection_string = (
            connection_string or settings.AZURE_QUEUE_STORAGE_CONNECTION_STRING
        )
        self._queue_client: Optional[QueueClient] = None
        self._running = False

    @property
    def queue_client(self) -> QueueClient:
        """Get or create queue client."""
        if self._queue_client is None:
            self._queue_client = QueueClient.from_connection_string(
                self.connection_string,
                self.queue_name,
            )
        return self._queue_client

    async def start(self, handler: Callable[[dict], Any], interval: int = None):
        """Start polling the queue."""
        self._running = True
        interval = interval or settings.AZURE_POLL_INTERVAL_SECONDS

        logger.info(f"Starting queue processor for: {self.queue_name}")

        while self._running:
            try:
                messages = self.queue_client.receive_messages(
                    max_messages=10, timeout=1
                )

                for msg in messages:
                    try:
                        content = json.loads(msg.content)
                        await handler(content)
                        self.queue_client.delete_message(msg)
                        logger.info(f"Processed message: {msg.id}")
                    except Exception as e:
                        logger.error(f"Error processing message: {e}")

            except Exception as e:
                logger.error(f"Queue poll error: {e}")

            await asyncio.sleep(interval)

    def stop(self):
        """Stop the queue processor."""
        self._running = False
        logger.info("Queue processor stopped")

    def send_message(self, message: dict) -> str:
        """Send a message to the queue."""
        content = json.dumps(message)
        response = self.queue_client.send_message(content)
        return response.id
