"""
Workflow Builder
"""

from typing import Any, Dict, List, Optional

from langgraph.graph import StateGraph

from app.workflows.state.manager import WorkflowState


class WorkflowBuilder:
    """Build workflow graphs dynamically."""

    def __init__(self, state_class: type[WorkflowState]):
        self.state_class = state_class
        self.builder = StateGraph(state_class)
        self.nodes: Dict[str, Any] = {}
        self.edges: List[tuple[str, str]] = []
        self.conditional_edges: Dict[str, tuple] = {}

    def add_node(self, name: str, node: Any) -> "WorkflowBuilder":
        """Add a node to the workflow."""
        self.nodes[name] = node
        self.builder.add_node(name, node)
        return self

    def set_entry_point(self, node_name: str) -> "WorkflowBuilder":
        """Set the entry point of the workflow."""
        self.builder.set_entry_point(node_name)
        return self

    def add_edge(self, from_node: str, to_node: str) -> "WorkflowBuilder":
        """Add an edge between nodes."""
        self.edges.append((from_node, to_node))
        self.builder.add_edge(from_node, to_node)
        return self

    def add_conditional_edges(
        self,
        from_node: str,
        path_fn: Any,
        conditional_map: Optional[Dict[str, str]] = None,
    ) -> "WorkflowBuilder":
        """Add conditional edges from a node."""
        self.conditional_edges[from_node] = (path_fn, conditional_map)
        self.builder.add_conditional_edges(from_node, path_fn, conditional_map)
        return self

    def compile(self, checkpointer: Any = None) -> Any:
        """Compile the workflow graph."""
        return self.builder.compile(checkpointer=checkpointer)

    def validate(self) -> tuple[bool, List[str]]:
        """Validate the workflow structure."""
        errors = []

        if not self.nodes:
            errors.append("Workflow must have at least one node")

        if not self.edges and not self.conditional_edges:
            errors.append("Workflow must have at least one edge")

        return len(errors) == 0, errors
