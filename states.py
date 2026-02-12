import pandas as pd
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph.message import AnyMessage, add_messages

class State(TypedDict):
    """State management for graphs"""
    user_id: str
    client_id: str
    message_id: str
    room_id: str
    thread_id: str
    persona: str
    messages: Annotated[list[AnyMessage], add_messages]
    filtered_messages: list[AnyMessage]
    
    df : pd.DataFrame  # Current loaded dataframe
    file_path: str  # Path to data file
    user_query: str  # Current user query
    generated_code: str  # Generated Python code
    cached_code: str  # Code retrieved from cache
    execution_result: dict  # Result of code execution
    final_output: str  # Final formatted output
    error: str  # Any errors encountered
    next_step: str  # Which node to go to next
