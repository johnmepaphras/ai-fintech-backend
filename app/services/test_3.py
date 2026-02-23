import asyncio
import json
import logging
import operator
import os
from datetime import datetime
from pprint import pprint
from typing import (
    Annotated,
    Any,
    AsyncGenerator,
    Dict,
    List,
    Literal,
    Optional,
    TypedDict,
    Union,
)

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import AzureChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.services.sql_data_serializer import serialize_sqlalchemy_result
from app.services.test_2 import SQL_SYSTEM_PROMPT

logger = logging.getLogger()

mysql_db_url = "mysql+mysqldb://root:ird43DsT0GKBqCXWroaODHzVUx5ACcc3AP4S3ZkrlKb6S5gEcBr7JiDuJV15v7BT@4.213.225.179:3306/default"
engine = create_engine(mysql_db_url, pool_pre_ping=True)

model = AzureChatOpenAI(
    azure_deployment=os.getenv('AZURE_DEPLOYMENT'),
    api_version="2024-06-01",  # anything for now
    temperature=1,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)

class AgentState(TypedDict):
    user_query: str
    scenario: str
    plan: str
    sql_query: str
    sql_result: List[Dict[str, Any]]
    interpretation: str
    error: str
    iterations: int
    is_confirmed: bool
    thread_id: str



class QueryAnalysis(BaseModel):
    scenario: Literal["fast_mover", "sales_drop", "margin_leak", "aging", "phantom", "cannibal", "attach", "launch", "adhoc"] = Field(description="The retail scenario category")
    plan: str = Field(description="Detailed step-by-step diagnostic and data retrieval plan")

async def analyse_query(state: AgentState):
    system_prompt = f"""
    You are a Retail Strategy Expert. Analyze the user query based on this DB Schema: {SQL_SYSTEM_PROMPT}.
    Identify which of the 8 scenarios this fits: [fast_mover, sales_drop, margin_leak, aging, phantom, cannibal, attach, launch, adhoc].
    Return a JSON object: {{"scenario": "string", "plan": "detailed step-by-step diagnostic plan"}}
    """
    print('In Analyze query')
    print(state["user_query"])
    model_with_tools = model.bind_tools([QueryAnalysis])
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=state["user_query"]),
    ]

    response = model_with_tools.invoke(messages, tool_choice='required')
    data = response.tool_calls[0]['args']
    print(response)
    return {
        "scenario": data["scenario"],
        "plan": data["plan"],
        "is_confirmed": False,
        "iterations": 0,
        "error": None
    }


class SQLGeneration(BaseModel):
    sql_query: str = Field(description="The generated MySQL SELECT query")
    explanation: Optional[str] = Field(description="Brief logic behind the query")

class SQLValidation(BaseModel):
    is_valid: bool = Field(description="Whether the query is safe and syntactically correct")
    error_message: Optional[str] = Field(description="Detailed error if the query is invalid, otherwise null")


async def generate_sql(state: AgentState):
    system_prompt = f"""
    You are a MySQL Expert. Generate a single, optimized SELECT query.
    Schema: {SQL_SYSTEM_PROMPT}
    Plan to follow: {state['plan']}
    {f"Previous Error to fix: {state['error']}" if state.get('error') else ""}
    """
    model_with_tools = model.bind_tools([SQLGeneration], tool_choice='required')
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=state["user_query"]),
    ]
    print('In generate_sql')

    response = model_with_tools.invoke(messages)
    print(response)
    print(response.tool_calls)

    data = response.tool_calls[0]['args']
    return {"sql_query": data["sql_query"], "iterations": state["iterations"] + 1}

async def validate_sql(state: AgentState):
    system_prompt = """
    You are a SQL Auditor. Verify if the provided SQL is a valid MySQL SELECT query.
    Strictly ensure it does not contain DROP, DELETE, UPDATE, INSERT, or ALTER.
    """
    model_with_tools = model.bind_tools([SQLValidation])
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=state["sql_query"]),
    ]
    response = model_with_tools.invoke(messages, tool_choice='required')
    data = response.tool_calls[0]['args']
    print(response)

    if not data["is_valid"]:
        return {"error": data["error_message"]}
    return {"error": None}

def execute_sql(state: AgentState):
    """
    Executes raw SQL against any dialect/driver supported by the provided engine.
    
    Args:
        state: Dictionary containing 'sql_query' and optional 'query_params'
        engine: A pre-configured SQLAlchemy Engine instance
    """
    query_str = state["sql_query"]
    params = state.get("query_params", {})
    print('Executing SQL')

    if not query_str:
        return {"data": None, "error": "No SQL query provided in state."}

    try:
        # The 'with' block handles connection closing/cleanup automatically
        with engine.connect() as connection:
            # 1. 'text()' makes the string executable across all dialects
            # 2. 'params' prevents SQL injection for any driver
            result = connection.execute(text(query_str), params)

            print('result = ', result)
            print('result = ', result.cursor)

            data_json = serialize_sqlalchemy_result(result)
            pprint(data_json)

            # # 3. Handle SELECT queries (returns rows)  # ✅ fixed comment
            # if result.returns_rows:
            #     # .mappings() returns RowMapping objects that behave like dicts
            #     # This is the most compatible way across all SQL dialects
            #     data = [dict(row) for row in result.mappings()]
            # else:
            #     # Handle non-SELECT queries (INSERT/UPDATE/DELETE)  # ✅ moved here
            #     data = {"row_count": result.rowcount, "message": "Command executed successfully"}

            print('data= ', data_json)
            return {
                "sql_result": data_json,
            }
    except SQLAlchemyError as e:
        # Log the full error for internal tracking
        logger.error(f"SQL execution failed: {str(e)}")
        
        # Return a sanitized error message to the state
        return {
            "sql_result": None,
        }


async def interpret_recommend(state: AgentState):
    system_prompt = f"""
    You are a Store Operations Consultant. 
    Interpret these SQL results: {json.dumps(state['sql_result'])}
    Context: {state['scenario']} - {state['plan']}
    Provide a professional recommendation for the store owner.
    """
    response = model.invoke(system_prompt)
    interpretation = response.content
    print(interpretation)
    return {"interpretation": interpretation}

def create_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("analyse_query", analyse_query)
    workflow.add_node("generate_sql", generate_sql)
    workflow.add_node("validate_sql", validate_sql)
    workflow.add_node("execute_sql", execute_sql)
    workflow.add_node("interpret_recommend", interpret_recommend)

    workflow.set_entry_point("analyse_query")

    workflow.add_edge("analyse_query", "generate_sql")
    workflow.add_edge("generate_sql", "validate_sql")

    def router_logic(state: AgentState):
        if state["error"] and state["iterations"] < 3:
            return "generate_sql"
        if state["error"]:
            return END
        return "execute_sql"

    workflow.add_conditional_edges("validate_sql", router_logic)
    workflow.add_edge("execute_sql", "interpret_recommend")
    workflow.add_edge("interpret_recommend", END)

    memory = InMemorySaver()
    return workflow.compile(checkpointer=memory) #, interrupt_before=["generate_sql"])
