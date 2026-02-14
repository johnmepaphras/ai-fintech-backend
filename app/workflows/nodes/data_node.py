"""
Data Node
"""

from typing import Any, Dict

from app.workflows.nodes.base import BaseNode


class DataNode(BaseNode):
    """Node for data transformation operations."""

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute data transformation."""
        operation = self.get_config("operation", "pass_through")

        if operation == "pass_through":
            return state
        elif operation == "filter":
            return self._filter_data(state)
        elif operation == "transform":
            return self._transform_data(state)
        else:
            return state

    def _filter_data(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Filter data in state."""
        return state

    def _transform_data(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Transform data in state."""
        return state
