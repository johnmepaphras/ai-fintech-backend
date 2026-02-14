"""Streaming Service for Live Analytics Updates"""

import asyncio
from typing import Dict, List, Optional, Callable, Any

from app.core.logging import get_logger
from app.schemas.session import AnalyticsStreamEvent, AnalyticsStep

logger = get_logger(__name__)


class StreamingService:
    """Service for managing streaming connections and broadcasting updates."""

    def __init__(self):
        # Store active connections: {run_id: [queue1, queue2, ...]}
        self._connections: Dict[str, List[asyncio.Queue]] = {}
        # Store callbacks for background updates
        self._callbacks: Dict[str, List[Callable]] = {}

    async def subscribe(self, run_id: str) -> asyncio.Queue:
        """Subscribe to updates for a specific analytics run.

        Returns:
            An asyncio.Queue that will receive streaming events
        """
        if run_id not in self._connections:
            self._connections[run_id] = []

        queue = asyncio.Queue()
        self._connections[run_id].append(queue)
        logger.info(f"Client subscribed to run {run_id}")

        return queue

    def unsubscribe(self, run_id: str, queue: asyncio.Queue) -> None:
        """Unsubscribe from updates."""
        if run_id in self._connections:
            if queue in self._connections[run_id]:
                self._connections[run_id].remove(queue)
                logger.info(f"Client unsubscribed from run {run_id}")

            # Clean up if no more connections
            if not self._connections[run_id]:
                del self._connections[run_id]

    async def broadcast_event(self, run_id: str, event: AnalyticsStreamEvent) -> None:
        """Broadcast an event to all subscribers of a run."""
        if run_id not in self._connections:
            return

        # Convert event to JSON-serializable dict
        event_dict = {
            "event_type": event.event_type,
            "run_id": event.run_id,
            "step": event.step.dict() if event.step else None,
            "data": event.data,
            "timestamp": event.timestamp.isoformat(),
        }

        # Send to all connected clients
        dead_queues = []
        for queue in self._connections[run_id]:
            try:
                await queue.put(event_dict)
            except Exception as e:
                logger.error(f"Error sending event to queue: {e}")
                dead_queues.append(queue)

        # Clean up dead connections
        for queue in dead_queues:
            self.unsubscribe(run_id, queue)

    async def broadcast_step(
        self,
        run_id: str,
        step_number: int,
        step_name: str,
        status: str,
        message: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Broadcast a step update."""
        step = AnalyticsStep(
            step_number=step_number,
            name=step_name,
            status=status,
            message=message,
            data=data,
        )

        event = AnalyticsStreamEvent(
            event_type="step",
            run_id=run_id,
            step=step,
        )

        await self.broadcast_event(run_id, event)

    async def broadcast_progress(
        self,
        run_id: str,
        progress: float,
        message: Optional[str] = None,
    ) -> None:
        """Broadcast a progress update."""
        event = AnalyticsStreamEvent(
            event_type="progress",
            run_id=run_id,
            data={"progress": progress, "message": message},
        )

        await self.broadcast_event(run_id, event)

    async def broadcast_result(
        self,
        run_id: str,
        result: Dict[str, Any],
    ) -> None:
        """Broadcast the final result."""
        event = AnalyticsStreamEvent(
            event_type="result",
            run_id=run_id,
            data=result,
        )

        await self.broadcast_event(run_id, event)

    async def broadcast_error(
        self,
        run_id: str,
        error_message: str,
        error_details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Broadcast an error."""
        event = AnalyticsStreamEvent(
            event_type="error",
            run_id=run_id,
            data={"error": error_message, "details": error_details},
        )

        await self.broadcast_event(run_id, event)

    async def broadcast_complete(self, run_id: str) -> None:
        """Broadcast completion."""
        event = AnalyticsStreamEvent(
            event_type="complete",
            run_id=run_id,
        )

        await self.broadcast_event(run_id, event)

    def register_callback(self, run_id: str, callback: Callable) -> None:
        """Register a callback for background updates."""
        if run_id not in self._callbacks:
            self._callbacks[run_id] = []
        self._callbacks[run_id].append(callback)

    def unregister_callback(self, run_id: str, callback: Callable) -> None:
        """Unregister a callback."""
        if run_id in self._callbacks and callback in self._callbacks[run_id]:
            self._callbacks[run_id].remove(callback)

    async def execute_callback(self, run_id: str, event_type: str, data: Any) -> None:
        """Execute registered callbacks."""
        if run_id not in self._callbacks:
            return

        for callback in self._callbacks[run_id]:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(event_type, data)
                else:
                    callback(event_type, data)
            except Exception as e:
                logger.error(f"Error executing callback: {e}")


# Singleton instance
_streaming_service: Optional[StreamingService] = None


def get_streaming_service() -> StreamingService:
    """Get singleton StreamingService instance."""
    global _streaming_service
    if _streaming_service is None:
        _streaming_service = StreamingService()
    return _streaming_service
