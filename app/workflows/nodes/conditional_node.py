"""
Conditional Node
"""

from typing import Any, Callable, Dict

from app.workflows.nodes.base import BaseNode


class ConditionalNode(BaseNode):
    """Node for conditional logic routing."""

    def __init__(
        self,
        name: str,
        condition: Callable[[Dict[str, Any]], str],
        config: Dict[str, Any] | None = None,
    ):
        super().__init__(name, config)
        self.condition = condition

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute conditional logic."""
        result = self.condition(state)
        return {"next_step": result}
