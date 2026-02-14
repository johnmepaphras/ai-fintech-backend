"""Graph templating engine"""

import logging
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph
from langgraph.prebuilt import tools_condition

# local imports
from app.llms import get_llm
from app.states import State
from app.assistant import Assistant
from app.workflows.nodes.fetch_user_info import user_info
from app.tools.util import create_tool_node_with_fallback

# from database.pg_helper_v2 import checkpointer
from langgraph.checkpoint.memory import InMemorySaver


logger = logging.getLogger(__name__)


def build_analytics_graphs(
    llm: None,
    assistant_prompt: ChatPromptTemplate,
    tools: list = [],
):
    """
    Template engine for graphs.
    A graph would have its own tools, system prompt, llm
    """

    if not llm:
        llm = get_llm()

    assistant_runnable = assistant_prompt | llm.bind_tools(tools)

    builder = StateGraph(State)
    builder.add_node("fetch_user_info", user_info)
    builder.set_entry_point("fetch_user_info")
    builder.add_node("assistant", Assistant(assistant_runnable))
    builder.add_node("tools", create_tool_node_with_fallback(tools))
    builder.add_edge("fetch_user_info", "assistant")
    builder.add_conditional_edges("assistant", tools_condition)
    builder.add_edge("tools", "assistant")

    checkpointer = InMemorySaver()
    graph = builder.compile(checkpointer=checkpointer)
    return graph
