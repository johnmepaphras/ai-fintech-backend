"""
State Manager
"""

from typing import Any, Dict, Optional

from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class WorkflowState(TypedDict):
    """Workflow state definition."""

    user_id: str
    client_id: str
    message_id: str
    room_id: str
    thread_id: str
    persona: str
    messages: list
    filtered_messages: list

    user_query: str
    generated_code: str
    cached_code: str
    execution_result: dict
    final_output: str
    error: Optional[str]
    next_step: str


class StateManager:
    """Manage workflow state."""

    def __init__(self):
        self._states: Dict[str, WorkflowState] = {}

    def create_state(
        self,
        thread_id: str,
        user_id: str = "",
        client_id: str = "",
    ) -> WorkflowState:
        """Create a new workflow state."""
        state: WorkflowState = {
            "user_id": user_id,
            "client_id": client_id,
            "message_id": "",
            "room_id": "",
            "thread_id": thread_id,
            "persona": "internal_audit",
            "messages": [],
            "filtered_messages": [],
            "user_query": "",
            "generated_code": "",
            "cached_code": "",
            "execution_result": {},
            "final_output": "",
            "error": None,
            "next_step": "",
        }
        self._states[thread_id] = state
        return state

    def get_state(self, thread_id: str) -> Optional[WorkflowState]:
        """Get workflow state by thread ID."""
        return self._states.get(thread_id)

    def update_state(self, thread_id: str, updates: Dict[str, Any]) -> None:
        """Update workflow state."""
        if thread_id in self._states:
            self._states[thread_id].update(updates)

    def add_message(self, thread_id: str, message: Any) -> None:
        """Add a message to the state."""
        if thread_id in self._states:
            self._states[thread_id]["messages"] = add_messages(
                self._states[thread_id]["messages"], message
            )

    def delete_state(self, thread_id: str) -> None:
        """Delete workflow state."""
        if thread_id in self._states:
            del self._states[thread_id]


state_manager = StateManager()
