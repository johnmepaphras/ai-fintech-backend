"""
LLM Node
"""

from typing import Any, Dict

from langchain_core.runnables import Runnable, RunnableConfig

from app.workflows.nodes.base import BaseNode


class LLMNode(BaseNode):
    """Node that processes using LLM."""

    def __init__(
        self,
        name: str,
        runnable: Runnable,
        config: Dict[str, Any] | None = None,
    ):
        super().__init__(name, config)
        self.runnable = runnable

    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute LLM processing."""
        result = self.runnable.invoke(state)
        return {"messages": result}

    def __call__(self, state: Dict[str, Any], config: RunnableConfig) -> Dict[str, Any]:
        """Call method for LangGraph compatibility."""
        while True:
            result = self.runnable.invoke(state)

            if not result.tool_calls and (
                not result.content
                or isinstance(result.content, list)
                and not result.content[0].get("text")
            ):
                messages = state["messages"] + [("user", "Respond with a real output.")]
                state = {**state, "messages": messages}
            else:
                break
        return {"messages": result}


class Assistant:
    """Assistant wrapper for LLM nodes."""

    def __init__(self, runnable: Runnable):
        self.runnable = runnable

    def __call__(self, state: Dict[str, Any], config: RunnableConfig) -> Dict[str, Any]:
        """Execute assistant."""
        while True:
            result = self.runnable.invoke(state)

            if not result.tool_calls and (
                not result.content
                or isinstance(result.content, list)
                and not result.content[0].get("text")
            ):
                messages = state["messages"] + [("user", "Respond with a real output.")]
                state = {**state, "messages": messages}
            else:
                break
        return {"messages": result}
