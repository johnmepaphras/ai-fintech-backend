"""
Workflow Validator
"""

from typing import Any, Dict, List


class WorkflowValidator:
    """Validate workflow definitions."""

    @staticmethod
    def validate_workflow(workflow_def: Dict[str, Any]) -> tuple[bool, List[str]]:
        """Validate a workflow definition."""
        errors = []

        if "name" not in workflow_def:
            errors.append("Workflow must have a name")

        if "nodes" not in workflow_def:
            errors.append("Workflow must have nodes")
        else:
            node_errors = WorkflowValidator._validate_nodes(workflow_def["nodes"])
            errors.extend(node_errors)

        if "edges" not in workflow_def:
            errors.append("Workflow must have edges")
        else:
            edge_errors = WorkflowValidator._validate_edges(
                workflow_def["nodes"], workflow_def["edges"]
            )
            errors.extend(edge_errors)

        return len(errors) == 0, errors

    @staticmethod
    def _validate_nodes(nodes: List[Dict[str, Any]]) -> List[str]:
        """Validate nodes."""
        errors = []
        node_names = set()

        for node in nodes:
            if "name" not in node:
                errors.append("Node must have a name")
                continue

            node_name = node["name"]
            if node_name in node_names:
                errors.append(f"Duplicate node name: {node_name}")
            node_names.add(node_name)

            if "type" not in node:
                errors.append(f"Node {node_name} must have a type")

        return errors

    @staticmethod
    def _validate_edges(
        nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]
    ) -> List[str]:
        """Validate edges."""
        errors = []
        node_names = {node["name"] for node in nodes}

        for edge in edges:
            if "from" not in edge or "to" not in edge:
                errors.append("Edge must have 'from' and 'to' fields")
                continue

            if edge["from"] not in node_names:
                errors.append(f"Edge references unknown node: {edge['from']}")
            if edge["to"] not in node_names:
                errors.append(f"Edge references unknown node: {edge['to']}")

        return errors
