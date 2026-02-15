"""Graph templating engine - Dynamic workflow builder"""

import logging
from datetime import datetime
from typing import Dict, List

from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph
from langgraph.prebuilt import tools_condition

# local imports
from app.llms import get_llm
from app.states import State
from app.assistant import Assistant
from app.workflows.nodes.fetch_user_info import user_info
from app.workflows.nodes.load_blob_files import load_blob_files_node
from app.workflows.nodes.fetch_use_case_prompt import create_use_case_node
from app.workflows.nodes.cache_manager import create_cache_node
from app.tools.util import create_tool_node_with_fallback

# from database.pg_helper_v2 import checkpointer
from langgraph.checkpoint.memory import InMemorySaver


logger = logging.getLogger(__name__)


def build_analytics_graphs(
    llm=None,
    assistant_prompt: ChatPromptTemplate = None,
    tools: list = None,
    client_id: str = None,
    session_id: str = None,
    use_case_name: str = "general",
    file_ids: List[str] = None,
    dataframes: Dict = None,
):
    """
    Dynamic template engine for analytics graphs.

    A graph can be built with:
    - Client-specific system prompts (from use_cases table)
    - Runtime-loaded files from Azure Blob Storage
    - Pandas code caching for client use cases

    Args:
        llm: Language model to use (default: get_llm())
        assistant_prompt: Custom prompt template (if not provided, uses use_case prompt)
        tools: List of tools for the assistant
        client_id: Client identifier for fetching use case prompt
        session_id: Session ID for loading files from blob storage
        use_case_name: Name of use case (default: "general")
        file_ids: Optional list of specific file IDs to load
        dataframes: Optional pre-loaded DataFrames (skips blob loading)

    Returns:
        Compiled LangGraph
    """

    if tools is None:
        tools = []
    if not llm:
        llm = get_llm()

    # Build dynamic system prompt based on client and use case
    if assistant_prompt is None:
        from app.services.use_case_service import get_use_case_service

        use_case_service = get_use_case_service()
        system_prompt, use_case_id = use_case_service.get_use_case_prompt(
            client_id=client_id or "default",
            use_case_name=use_case_name,
        )

        assistant_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    system_prompt + "\nCurrent time: {time}.",
                ),
                ("placeholder", "{messages}"),
            ]
        ).partial(time=datetime.now())

    assistant_runnable = assistant_prompt | llm.bind_tools(tools)

    builder = StateGraph(State)

    # Node: Fetch user info
    builder.add_node("fetch_user_info", user_info)

    # Node: Load blob files (or use provided DataFrames)
    builder.add_node("load_files", load_blob_files_node)

    # Node: Fetch client-specific use case prompt
    builder.add_node("fetch_use_case", create_use_case_node)

    # Node: Cache manager
    builder.add_node("cache_manager", create_cache_node)

    # Node: Assistant (main agent)
    builder.add_node("assistant", Assistant(assistant_runnable))

    # Node: Tools
    builder.add_node("tools", create_tool_node_with_fallback(tools))

    # Set entry point
    builder.set_entry_point("fetch_user_info")

    # Flow: fetch_user_info -> fetch_use_case -> load_files -> assistant
    builder.add_edge("fetch_user_info", "fetch_use_case")
    builder.add_edge("fetch_use_case", "load_files")
    builder.add_edge("load_files", "assistant")

    # Conditional edges from assistant
    builder.add_conditional_edges("assistant", tools_condition)

    # Edge: tools -> assistant (after tool execution)
    builder.add_edge("tools", "assistant")

    # Compile with checkpointer
    checkpointer = InMemorySaver()
    graph = builder.compile(checkpointer=checkpointer)

    return graph


def build_simple_analytics_graph(
    client_id: str = None,
    session_id: str = None,
    use_case_name: str = "general",
    file_ids: List[str] = None,
    dataframes: Dict = None,
):
    """
    Build a simple analytics graph with default configuration.

    This is a convenience function that creates a graph with:
    - Client-specific system prompt
    - File loading from blob storage
    - Dynamic analytics tool with caching

    Args:
        client_id: Client identifier
        session_id: Session ID for file loading
        use_case_name: Use case name
        file_ids: Specific files to load
        dataframes: Pre-loaded DataFrames

    Returns:
        Compiled LangGraph
    """
    from app.analytics.dynamic_analytics import (
        dynamic_analytics_tool,
        list_available_files_tool,
    )

    tools = [dynamic_analytics_tool, list_available_files_tool]

    return build_analytics_graphs(
        tools=tools,
        client_id=client_id,
        session_id=session_id,
        use_case_name=use_case_name,
        file_ids=file_ids,
        dataframes=dataframes,
    )
