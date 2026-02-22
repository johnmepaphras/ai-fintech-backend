import logging
import os
from typing import Annotated, Any, AsyncGenerator, Dict, List, Optional

import pandas as pd
import structlog
from langchain_openai import AzureChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.message import AnyMessage, add_messages

# logger = structlog.get_logger()
logger = logging.getLogger()

# AZURE_OPENAI_API_KEY
# AZURE_OPENAI_API_KEY
model = AzureChatOpenAI(
    azure_deployment=os.getenv('AZURE_DEPLOYMENT'),
    api_version="2023-06-01-preview",  # anything for now
    temperature=0,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)

class State(MessagesState):
    messages: Annotated[list[AnyMessage], add_messages]
    sql_query: str
    is_valid: bool = False
    is_safe: bool = False
    tables: dict
    charts: dict

# Phase 1
# ========
# Send Query + SQL schemas
# Generate SQL
# Validate SQL
# Exdecute SQL
# Send Query + SQL output to LLM for user readablae plots, tables, reports
# retail_sql_analyzer(query=data.query)

def validate_dataframe(df: pd.DataFrame, min_rows: int = 1) -> tuple[bool, Optional[str]]:
    """
    Validate DataFrame for analysis.
    
    Args:
        df: DataFrame to validate
        min_rows: Minimum required rows
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if df is None:
        return False, "DataFrame is None"
    
    if df.empty:
        return False, "DataFrame is empty"
    
    if len(df) < min_rows:
        return False, f"DataFrame has only {len(df)} rows, minimum {min_rows} required"
    
    # Check for all-null columns
    null_columns = df.columns[df.isnull().all()].tolist()
    if null_columns:
        logger.warning("all_null_columns_detected %s", null_columns)
    
    return True, None

def read_xlsx_data(data_folder='data'):
    dfs = {}
    files_loaded = []
    files_failed = []

    # folder_path = os.path.join(os.getcwd(), data_folder)
    folder_path = r'D:\EOD_AI\ai-fintech-backend\data'

    
    for file in os.listdir(folder_path):
        if file.endswith((".csv", ".xlsx", ".xls")):
            path = os.path.join(folder_path, file)
            try:
                # Load with error handling
                if file.endswith(".csv"):
                    df = pd.read_csv(path)
                else:
                    df = pd.read_excel(path)
                
                # Validate loaded data
                is_valid, error_msg = validate_dataframe(df, min_rows=1)
                if not is_valid:
                    logger.warning("invalid_dataframe", file=file, reason=error_msg)
                    files_failed.append(f"{file}: {error_msg}")
                    continue
                
                dfs[file] = df
                files_loaded.append(file)
                
                logger.info("file_loaded", file=file, rows=len(df), columns=len(df.columns))
            except Exception as e:
                logger.error("file_load_failed", file=file, error=str(e))
                files_failed.append(f"{file}: {str(e)}")
    return { 'dfs' : dfs }
    

def generate_sql(state: State):

    # user_query: str, db_schema: str
    print(state)
    sql_query = ""
    return {'sql_query' : sql_query}

def validate_sql(state: State):
    # sql_query: str
    return { 'is_valid': True, 'is_safe': True }

def execute_sql(state: State):
    # sql_query: str
    data = {}
    return {'data' : data}

def post_processor(sql_query: str):
    # data: dict, user_query: str
    # generate tables
    tables_data = {}

    # generate charts
    charts_data = {}

    return { 'tables': tables_data, 'charts': charts_data }


def build_graph():
    builder = StateGraph(State)

    builder.add_node(read_xlsx_data)
    builder.add_node(generate_sql)
    builder.add_node(validate_sql)
    builder.add_node(post_processor)

    builder.add_edge(START, 'read_xlsx_data')
    builder.add_edge('read_xlsx_data', 'generate_sql')
    builder.add_edge('generate_sql', 'validate_sql')
    builder.add_edge('validate_sql', 'post_processor')
    builder.add_edge('post_processor', END)

    checkpointer = InMemorySaver()
    graph = builder.compile(checkpointer=checkpointer)

    # draw graph
    data = graph.get_graph().draw_mermaid_png()
    with open("v1.jpg", "wb") as binary_file:
        binary_file.write(data)

    logger.warning('Graph construction Completed')
    return graph

