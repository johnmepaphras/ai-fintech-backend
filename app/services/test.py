import logging
import os
from typing import Annotated, Any, AsyncGenerator, Dict, List, Optional

import pandas as pd
import structlog
from langchain_openai import AzureChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.message import AnyMessage, add_messages
from pydantic import BaseModel, Field, validator
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.services.retail_v1 import DB_SCHEMA_PROMPT

# logger = structlog.get_logger()
logger = logging.getLogger()

mysql_db_url = "mysql+mysqldb://root:ird43DsT0GKBqCXWroaODHzVUx5ACcc3AP4S3ZkrlKb6S5gEcBr7JiDuJV15v7BT@4.213.225.179:3306/default"
engine = create_engine(mysql_db_url, pool_pre_ping=True)


# AZURE_OPENAI_API_KEY
# AZURE_OPENAI_API_KEY
model = AzureChatOpenAI(
    azure_deployment=os.getenv('AZURE_DEPLOYMENT'),
    api_version="2023-06-01-preview",  # anything for now
    temperature=1,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)

class State(MessagesState):
    messages: Annotated[list[AnyMessage], add_messages]
    user_query: str
    db_schema_prompt: str
    data_folder: str
    sql_query: str
    is_valid: bool = False
    is_safe: bool = False
    analysis_desc: str = None
    tables: dict
    charts: dict
    status: str
    dialect: str
    data: list | dict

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


def init_workflow(state: State):
    data_folder = 'data' # get from request body
    print(state)

    user_query = state['messages'][-1]
    print(user_query)

    # get from db
    db_schema_prompt = DB_SCHEMA_PROMPT

    return { 'db_schema_prompt' : db_schema_prompt, 'user_query': user_query }

def read_xlsx_data(state: State):
    dfs = {}
    files_loaded = []
    files_failed = []

    # folder_path = os.path.join(os.getcwd(), data_folder)
    folder_path = r'D:\EOD_AI\ai-fintech-backend\data'
    logger.error('folder_path is fixed')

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
    

class SQLQuery(BaseModel):
    """SQL Query in MySQL dialect based on the user query and the database schema"""
    sql_query: str = Field(..., desciption="SQL Query")

def generate_sql(state: State):

    # user_query: str, db_schema: str
    # print(state)

    user_query = state['user_query']
    db_schema_prompt = state['db_schema_prompt']
    sql_dialect = 'MySQL'

    prompt = f"""
    Read the following Database schema:

    {db_schema_prompt}
    \n\n\n

    And based on the following user query, generate a sql_query in the dialect of {sql_dialect}
    
    {user_query}

    sql_query: 

    """

    llm_with_tools = model.bind_tools([SQLQuery])

    # add retry, fallback
    response = llm_with_tools.invoke(prompt)

    # print(response)
    print(response.tool_calls[0]['args']['sql_query'])

    sql_query = response.tool_calls[0]['args']['sql_query']
    return {'sql_query' : sql_query}

def validate_sql(state: State):
    # sql_query: str
    return { 'is_valid': True, 'is_safe': True }

def execute_sql_v1(state: State):
    # sql_query: str
    data = {}
    return {'data' : data}

def execute_sql_v2(state: State):
    """
    Executes raw SQL against any dialect/driver supported by the provided engine.
    
    Args:
        state: Dictionary containing 'sql_query' and optional 'query_params'
        engine: A pre-configured SQLAlchemy Engine instance
    """
    query_str = state["sql_query"]
    params = state.get("query_params", {})  # Use bind parameters for safety
    print('Executing SQL')
    
    if not query_str:
        return {"data": None, "error": "No SQL query provided in state."}

    try:
        # The 'with' block handles connection closing/cleanup automatically
        with engine.connect() as connection:
            # 1. 'text()' makes the string executable across all dialects
            # 2. 'params' prevents SQL injection for any driver
            result = connection.execute(text(query_str), params)
            
            # 3. Handle non-SELECT queries (INSERT/UPDATE/DELETE)
            if result.returns_rows:
                # .mappings() returns RowMapping objects that behave like dicts
                # This is the most compatible way across all SQL dialects
                data = [dict(row) for row in result.mappings()]
            else:
                data = {"row_count": result.rowcount, "message": "Command executed successfully"}

            return {
                "data": data,
                "status": "success",
                "dialect": engine.dialect.name # Metadata for debugging
            }

    except SQLAlchemyError as e:
        # Log the full error for internal tracking
        logger.error(f"SQL execution failed: {str(e)}")
        
        # Return a sanitized error message to the state
        return {
            "data": None,
            "status": "error",
            "error": str(e.__dict__.get('orig', e))
        }

def execute_sql(state: State):
    """
    Executes raw SQL against any dialect/driver supported by the provided engine.
    
    Args:
        state: Dictionary containing 'sql_query' and optional 'query_params'
        engine: A pre-configured SQLAlchemy Engine instance
    """
    query_str = state["sql_query"]
    params = state.get("query_params", {})  # Use bind parameters for safety
    print('Executing SQL')

    if not query_str:
        return {"data": None, "error": "No SQL query provided in state."}

    try:
        # The 'with' block handles connection closing/cleanup automatically
        with engine.connect() as connection:
            # 1. 'text()' makes the string executable across all dialects
            # 2. 'params' prevents SQL injection for any driver
            result = connection.execute(text(query_str), params)

            # 3. Handle SELECT queries (returns rows)  # ✅ fixed comment
            if result.returns_rows:
                # .mappings() returns RowMapping objects that behave like dicts
                # This is the most compatible way across all SQL dialects
                data = [dict(row) for row in result.mappings()]
            else:
                # Handle non-SELECT queries (INSERT/UPDATE/DELETE)  # ✅ moved here
                data = {"row_count": result.rowcount, "message": "Command executed successfully"}

            return {
                "data": data,
                "status": "success",
                "dialect": engine.dialect.name  # Metadata for debugging
            }

    except SQLAlchemyError as e:
        # Log the full error for internal tracking
        logger.error(f"SQL execution failed: {str(e)}")
        
        # Return a sanitized error message to the state
        return {
            "data": None,
            "status": "error",
            "error": str(e.__dict__.get('orig', e))
        }

def post_processor(state: State):
    # data: dict, user_query: str
    # generate tables
    user_query = state['user_query']
    data = state['data']

    prompt = f""" Give a user readable markdown description, and tables (if applicable) based on the user query and the data from SQL query:

    USER QUERY: {user_query}

    DATA: {data}

    """

    tables_data = {}

    # generate charts
    charts_data = {}

    response = model.invoke(prompt)

    print(response.content)

    analysis_desc = response.content

    return { 'tables': tables_data, 'charts': charts_data, 'analysis_desc': analysis_desc }


def build_graph():
    builder = StateGraph(State)

    builder.add_node(init_workflow)
    builder.add_node(read_xlsx_data)
    builder.add_node(generate_sql)
    builder.add_node(validate_sql)
    builder.add_node(execute_sql)
    builder.add_node(post_processor)

    builder.add_edge(START, 'init_workflow')
    builder.add_edge('init_workflow', 'read_xlsx_data')
    builder.add_edge('read_xlsx_data', 'generate_sql')
    builder.add_edge('generate_sql', 'validate_sql')
    builder.add_edge('validate_sql', 'execute_sql')
    builder.add_edge('execute_sql', 'post_processor')
    builder.add_edge('post_processor', END)

    checkpointer = InMemorySaver()
    graph = builder.compile(checkpointer=checkpointer)

    # draw graph
    # data = graph.get_graph().draw_mermaid_png()
    # with open("v1.jpg", "wb") as binary_file:
    #     binary_file.write(data)

    logger.warning('Graph construction Completed')
    return graph

