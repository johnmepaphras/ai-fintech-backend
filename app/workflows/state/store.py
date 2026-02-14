"""
State Store (Persistence)
"""

from typing import Any, Dict, Optional
import json


class StateStore:
    """Persistent storage for workflow state."""

    def __init__(self):
        self._store: Dict[str, str] = {}

    def save(self, key: str, state: Dict[str, Any]) -> None:
        """Save state to store."""
        self._store[key] = json.dumps(state)

    def load(self, key: str) -> Optional[Dict[str, Any]]:
        """Load state from store."""
        if key in self._store:
            return json.loads(self._store[key])
        return None

    def delete(self, key: str) -> None:
        """Delete state from store."""
        if key in self._store:
            del self._store[key]

    def exists(self, key: str) -> bool:
        """Check if state exists."""
        return key in self._store


state_store = StateStore()
