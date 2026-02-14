"""Notification Service"""

from typing import Any, Dict


class NotificationService:
    """Send notifications."""

    def send_email(self, to: str, subject: str, body: str) -> bool:
        """Send email notification."""
        return True

    def send_webhook(self, url: str, payload: Dict[str, Any]) -> bool:
        """Send webhook notification."""
        return True


notification_service = NotificationService()
