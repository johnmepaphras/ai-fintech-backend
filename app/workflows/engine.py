"""
Workflow Engine
"""

from typing import Any, Dict, List, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph
from langgraph.prebuilt import tools_condition
from langchain_core.prompts import ChatPromptTemplate

from app.ai.providers.openai import get_llm
from app.workflows.state.manager import WorkflowState
from app.workflows.nodes.llm_node import Assistant
from app.core.logging import get_logger

logger = get_logger(__name__)


class WorkflowEngine:
    """Main workflow execution engine."""

    def __init__(self):
        self.graphs: Dict[str, Any] = {}
        self._checkpointer = MemorySaver()

    def register_workflow(
        self,
        name: str,
        prompt: ChatPromptTemplate,
        tools: List[Any],
        llm: Optional[Any] = None,
    ) -> None:
        """Register a workflow."""
        if llm is None:
            llm = get_llm()

        assistant_runnable = prompt | llm.bind_tools(tools)

        builder = StateGraph(WorkflowState)
        builder.add_node("assistant", Assistant(assistant_runnable))
        builder.add_node("tools", self._create_tool_node(tools))
        builder.set_entry_point("assistant")
        builder.add_conditional_edges("assistant", tools_condition)
        builder.add_edge("tools", "assistant")

        graph = builder.compile(checkpointer=self._checkpointer)
        self.graphs[name] = graph
        logger.info(f"Registered workflow: {name}")

    def get_workflow(self, name: str) -> Optional[Any]:
        """Get a workflow by name."""
        return self.graphs.get(name)

    def execute(
        self,
        workflow_name: str,
        input_data: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Execute a workflow."""
        workflow = self.get_workflow(workflow_name)
        if not workflow:
            raise ValueError(f"Workflow not found: {workflow_name}")

        logger.info(f"Executing workflow: {workflow_name}")
        result = workflow.invoke(input_data, config=config or {})
        return result

    async def execute_async(
        self,
        workflow_name: str,
        input_data: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Execute a workflow asynchronously."""
        workflow = self.get_workflow(workflow_name)
        if not workflow:
            raise ValueError(f"Workflow not found: {workflow_name}")

        logger.info(f"Executing workflow async: {workflow_name}")
        result = await workflow.ainvoke(input_data, config=config or {})
        return result

    def _create_tool_node(self, tools: List[Any]) -> Any:
        """Create a tool node with fallback."""
        from langgraph.prebuilt import ToolNode
        from langchain_core.runnables import RunnableLambda

        def handle_tool_error(state: dict) -> dict:
            error = state.get("error")
            tool_calls = state["messages"][-1].tool_calls
            from langchain_core.messages import ToolMessage

            return {
                "messages": [
                    ToolMessage(
                        content=f"Error: {repr(error)}\n please fix your mistakes.",
                        tool_call_id=tc["id"],
                    )
                    for tc in tool_calls
                ]
            }

        return ToolNode(tools).with_fallbacks(
            [RunnableLambda(handle_tool_error)], exception_key="error"
        )

    def list_workflows(self) -> List[str]:
        """List all registered workflows."""
        return list(self.graphs.keys())


workflow_engine = WorkflowEngine()
