# analytics_agent.py
import os
import pandas as pd
from psycopg2.extras import RealDictCursor
from psycopg2.pool import SimpleConnectionPool
import json
import hashlib
from typing import TypedDict, Annotated, Sequence, Optional
from langgraph.graph import StateGraph, END

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
import operator
from io import StringIO
import sys
import traceback
from datetime import datetime
from config import DB_CONFIG

from llms import get_llm

# ============================================================================
# CONNECTION POOL
# ============================================================================

class DatabasePool:
    """PostgreSQL connection pool manager"""
    _pool: Optional[SimpleConnectionPool] = None
    
    @classmethod
    def get_pool(cls) -> SimpleConnectionPool:
        """Get or create connection pool"""
        if cls._pool is None:
            cls._pool = SimpleConnectionPool(
                minconn=1,
                maxconn=10,
                **DB_CONFIG.get_connection_params()
            )
            print("✅ PostgreSQL connection pool created")
        return cls._pool
    
    @classmethod
    def get_connection(cls):
        """Get connection from pool"""
        return cls.get_pool().getconn()
    
    @classmethod
    def release_connection(cls, conn):
        """Return connection to pool"""
        cls.get_pool().putconn(conn)
    
    @classmethod
    def close_pool(cls):
        """Close all connections in pool"""
        if cls._pool:
            cls._pool.closeall()
            print("🔒 PostgreSQL connection pool closed")

# ============================================================================
# STATE DEFINITION
# ============================================================================

class AnalyticsState(TypedDict):
    """State for the analytics agent"""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    dataframe: pd.DataFrame
    file_path: str
    user_query: str
    generated_code: str
    cached_code: str
    execution_result: dict
    final_output: str
    error: str
    next_step: str
    query_metadata: dict  # Additional metadata about the query

# ============================================================================
# DATABASE SETUP FOR CODE CACHING
# ============================================================================

def init_code_database():
    """Initialize PostgreSQL database for code caching"""
    conn = None
    try:
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
        # Create schema if not exists
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS code_cache (
                id SERIAL PRIMARY KEY,
                query_hash VARCHAR(32) UNIQUE NOT NULL,
                query_text TEXT NOT NULL,
                python_code TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                execution_count INTEGER DEFAULT 0,
                last_executed_at TIMESTAMP,
                avg_execution_time_ms FLOAT,
                success_rate FLOAT DEFAULT 1.0,
                metadata JSONB
            )
        ''')
        
        # Create indexes for better performance
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_query_hash 
            ON code_cache(query_hash)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_created_at 
            ON code_cache(created_at DESC)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_execution_count 
            ON code_cache(execution_count DESC)
        ''')
        
        # Create a table for execution logs
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS execution_logs (
                id SERIAL PRIMARY KEY,
                query_hash VARCHAR(32) NOT NULL,
                executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                execution_time_ms FLOAT,
                success BOOLEAN,
                error_message TEXT,
                result_summary TEXT,
                FOREIGN KEY (query_hash) REFERENCES code_cache(query_hash) ON DELETE CASCADE
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_execution_logs_query_hash 
            ON execution_logs(query_hash)
        ''')
        
        conn.commit()
        print("✅ PostgreSQL database initialized successfully")
        
    except Exception as e:
        print(f"❌ Error initializing database: {str(e)}")
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            DatabasePool.release_connection(conn)

def get_query_hash(query: str) -> str:
    """Generate hash for query to use as cache key"""
    return hashlib.md5(query.lower().strip().encode()).hexdigest()

# ============================================================================
# TOOL 1: LOAD DATA FROM FILE
# ============================================================================

def load_data_from_file(state: AnalyticsState) -> AnalyticsState:
    """Load data from Excel/CSV file into pandas DataFrame"""
    print(f"📂 Loading data from: {state['file_path']}")
    
    try:
        file_path = state['file_path']
        
        # Support multiple file formats
        if file_path.endswith('.xlsx') or file_path.endswith('.xls'):
            df = pd.read_excel(file_path)
        elif file_path.endswith('.csv'):
            df = pd.read_csv(file_path)
        elif file_path.endswith('.json'):
            df = pd.read_json(file_path)
        elif file_path.endswith('.parquet'):
            df = pd.read_parquet(file_path)
        else:
            raise ValueError(f"Unsupported file format: {file_path}")
        
        print(f"✅ Data loaded successfully: {df.shape[0]} rows, {df.shape[1]} columns")
        print(f"📊 Columns: {list(df.columns)}")
        
        state['dataframe'] = df
        state['query_metadata'] = {
            'data_shape': df.shape,
            'columns': list(df.columns),
            'dtypes': df.dtypes.to_dict()
        }
        state['messages'].append(
            AIMessage(content=f"Data loaded: {df.shape[0]} rows × {df.shape[1]} columns\nColumns: {', '.join(df.columns)}")
        )
        state['next_step'] = 'check_cache'
        
    except Exception as e:
        error_msg = f"Error loading data: {str(e)}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# TOOL 2: CHECK CODE CACHE
# ============================================================================

def check_code_cache(state: AnalyticsState) -> AnalyticsState:
    """Check if code for this query exists in PostgreSQL database"""
    print(f"🔍 Checking code cache for query...")
    
    conn = None
    try:
        query = state['user_query']
        query_hash = get_query_hash(query)
        
        conn = DatabasePool.get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute('''
            SELECT 
                python_code, 
                execution_count, 
                avg_execution_time_ms,
                success_rate,
                last_executed_at
            FROM code_cache 
            WHERE query_hash = %s
        ''', (query_hash,))
        
        result = cursor.fetchone()
        
        if result:
            cached_code = result['python_code']
            print(f"✅ Found cached code!")
            print(f"   - Executed {result['execution_count']} times")
            print(f"   - Avg execution time: {result['avg_execution_time_ms']:.2f}ms")
            print(f"   - Success rate: {result['success_rate']*100:.1f}%")
            
            state['cached_code'] = cached_code
            state['generated_code'] = cached_code
            state['query_metadata']['cache_hit'] = True
            state['query_metadata']['cache_stats'] = dict(result)
            
            # Update execution count and last executed time
            cursor.execute('''
                UPDATE code_cache 
                SET execution_count = execution_count + 1,
                    last_executed_at = CURRENT_TIMESTAMP
                WHERE query_hash = %s
            ''', (query_hash,))
            
            conn.commit()
            state['next_step'] = 'execute_code'
        else:
            print(f"❌ No cached code found, will generate new code")
            state['query_metadata']['cache_hit'] = False
            state['next_step'] = 'generate_code'
        
    except Exception as e:
        print(f"⚠️ Cache check error: {str(e)}, proceeding to generate code")
        state['query_metadata']['cache_hit'] = False
        state['next_step'] = 'generate_code'
    finally:
        if conn:
            DatabasePool.release_connection(conn)
    
    return state

# ============================================================================
# TOOL 3: GENERATE PYTHON CODE
# ============================================================================

def generate_python_code(state: AnalyticsState) -> AnalyticsState:
    """Generate Python code using LLM based on user query"""
    print(f"🤖 Generating Python code for query...")
    
    try:
        df = state['dataframe']
        query = state['user_query']
        
        # Create prompt for code generation
        df_info = f"""
DataFrame Information:
- Shape: {df.shape[0]} rows × {df.shape[1]} columns
- Columns: {list(df.columns)}
- Data types:
{df.dtypes.to_string()}

First few rows:
{df.head(3).to_string()}

Basic statistics:
{df.describe().to_string()}
"""
        
        system_prompt = """You are an expert Python data analyst. Generate clean, efficient pandas code to answer the user's query.

CRITICAL REQUIREMENTS:
1. The DataFrame is already loaded as 'df' - DO NOT reload it
2. Store final result in a variable called 'result'
3. Use only pandas, numpy, and standard library
4. Include comments explaining your logic
5. Handle potential errors gracefully (check for null values, empty data, etc.)
6. The code should be executable as-is
7. Do NOT include any markdown formatting, code blocks, or explanations
8. Return ONLY the raw Python code
9. Ensure proper data type handling

Example format:
# Calculate total sales by region
result = df.groupby('region')['sales'].sum().reset_index()
result = result.sort_values('sales', ascending=False)
"""
        
        llm = get_llm()
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"{df_info}\n\nUser Query: {query}\n\nGenerate Python code:")
        ]
        
        response = llm.invoke(messages)
        code = response.content.strip()
        
        # Clean up code (remove markdown if present)
        if code.startswith('```python'):
            code = code.split('```python')[1].split('```')[0].strip()
        elif code.startswith('```'):
            code = code.split('```')[1].split('```')[0].strip()
        
        print(f"✅ Code generated successfully")
        print(f"📝 Generated code:\n{code}\n")
        
        state['generated_code'] = code
        state['query_metadata']['code_generated'] = True
        
        # Cache the generated code
        save_code_to_cache(query, code, state['query_metadata'])
        
        state['next_step'] = 'execute_code'
        
    except Exception as e:
        error_msg = f"Error generating code: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

def save_code_to_cache(query: str, code: str, metadata: dict):
    """Save generated code to PostgreSQL cache"""
    conn = None
    try:
        query_hash = get_query_hash(query)
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
        # Convert metadata to JSON
        metadata_json = json.dumps(metadata)
        
        cursor.execute('''
            INSERT INTO code_cache (query_hash, query_text, python_code, metadata)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (query_hash) 
            DO UPDATE SET 
                python_code = EXCLUDED.python_code,
                updated_at = CURRENT_TIMESTAMP,
                metadata = EXCLUDED.metadata
        ''', (query_hash, query, code, metadata_json))
        
        conn.commit()
        print(f"💾 Code cached successfully in PostgreSQL")
        
    except Exception as e:
        print(f"⚠️ Failed to cache code: {str(e)}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            DatabasePool.release_connection(conn)

# ============================================================================
# TOOL 4: EXECUTE PYTHON CODE
# ============================================================================

def execute_python_code(state: AnalyticsState) -> AnalyticsState:
    """Execute the generated/cached Python code on the DataFrame"""
    print(f"⚙️ Executing Python code...")
    
    start_time = datetime.now()
    conn = None
    
    try:
        df = state['dataframe'].copy()
        code = state['generated_code']
        query_hash = get_query_hash(state['user_query'])
        
        # Prepare execution environment
        exec_globals = {
            'df': df,
            'pd': pd,
            'result': None
        }
        
        # Import common libraries
        import numpy as np
        exec_globals['np'] = np
        
        # Capture stdout
        old_stdout = sys.stdout
        sys.stdout = captured_output = StringIO()
        
        try:
            # Execute the code
            exec(code, exec_globals)
            
            # Get the result
            result = exec_globals.get('result')
            
            # Restore stdout
            sys.stdout = old_stdout
            output_text = captured_output.getvalue()
            
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            
            print(f"✅ Code executed successfully in {execution_time:.2f}ms")
            
            # Store execution result
            execution_result = {
                'success': True,
                'result': result,
                'output': output_text,
                'result_type': type(result).__name__,
                'execution_time_ms': execution_time
            }
            
            state['execution_result'] = execution_result
            
            # Log execution to database
            log_execution(query_hash, execution_time, True, None, result)
            
            # Update cache statistics
            update_cache_statistics(query_hash, execution_time, True)
            
            state['next_step'] = 'format_output'
            
        except Exception as exec_error:
            sys.stdout = old_stdout
            raise exec_error
            
    except Exception as e:
        execution_time = (datetime.now() - start_time).total_seconds() * 1000
        error_msg = f"Error executing code: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        
        state['error'] = error_msg
        state['execution_result'] = {
            'success': False,
            'error': error_msg,
            'execution_time_ms': execution_time
        }
        
        # Log failed execution
        query_hash = get_query_hash(state['user_query'])
        log_execution(query_hash, execution_time, False, error_msg, None)
        update_cache_statistics(query_hash, execution_time, False)
        
        state['next_step'] = 'end'
    
    return state

def log_execution(query_hash: str, execution_time_ms: float, success: bool, 
                  error_message: Optional[str], result):
    """Log execution details to database"""
    conn = None
    try:
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
        # Create result summary
        result_summary = None
        if success and result is not None:
            if isinstance(result, pd.DataFrame):
                result_summary = f"DataFrame: {result.shape[0]} rows × {result.shape[1]} columns"
            elif isinstance(result, pd.Series):
                result_summary = f"Series: {len(result)} values"
            else:
                result_summary = f"Type: {type(result).__name__}"
        
        cursor.execute('''
            INSERT INTO execution_logs 
            (query_hash, execution_time_ms, success, error_message, result_summary)
            VALUES (%s, %s, %s, %s, %s)
        ''', (query_hash, execution_time_ms, success, error_message, result_summary))
        
        conn.commit()
        
    except Exception as e:
        print(f"⚠️ Failed to log execution: {str(e)}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            DatabasePool.release_connection(conn)

def update_cache_statistics(query_hash: str, execution_time_ms: float, success: bool):
    """Update cache statistics based on execution"""
    conn = None
    try:
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
        # Calculate new average execution time and success rate
        cursor.execute('''
            WITH stats AS (
                SELECT 
                    AVG(execution_time_ms) as avg_time,
                    AVG(CASE WHEN success THEN 1.0 ELSE 0.0 END) as success_rate
                FROM execution_logs
                WHERE query_hash = %s
            )
            UPDATE code_cache
            SET 
                avg_execution_time_ms = stats.avg_time,
                success_rate = stats.success_rate
            FROM stats
            WHERE query_hash = %s
        ''', (query_hash, query_hash))
        
        conn.commit()
        
    except Exception as e:
        print(f"⚠️ Failed to update statistics: {str(e)}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            DatabasePool.release_connection(conn)

# ============================================================================
# TOOL 5: FORMAT AND GENERATE OUTPUT
# ============================================================================

def format_output(state: AnalyticsState) -> AnalyticsState:
    """Format execution results into user-friendly markdown output"""
    print(f"📊 Formatting output...")
    
    try:
        exec_result = state['execution_result']
        result = exec_result['result']
        
        # Generate formatted output using LLM
        system_prompt = """You are an analytics expert presenting data insights.

Your task:
1. Analyze the data result
2. Present it in clear markdown format with tables where appropriate
3. Provide brief explanations and insights
4. Include key metrics and trends
5. Add a summary with actionable insights

Format guidelines:
- Use markdown tables for tabular data
- Include brief reasoning for insights
- Highlight important findings
- Keep it concise but informative
- Use bullet points for key takeaways
- Add context and business implications
"""
        
        # Convert result to string representation
        if isinstance(result, pd.DataFrame):
            result_str = f"DataFrame with {result.shape[0]} rows × {result.shape[1]} columns:\n\n{result.to_markdown(index=False)}"
        elif isinstance(result, pd.Series):
            result_str = f"Series:\n\n{result.to_markdown()}"
        else:
            result_str = f"Result: {result}"
        
        # Add execution metadata
        exec_time = exec_result.get('execution_time_ms', 0)
        metadata_str = f"\n\nExecution time: {exec_time:.2f}ms"
        
        if state['query_metadata'].get('cache_hit'):
            metadata_str += f"\n(Retrieved from cache)"
        
        llm = get_llm()
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"User Query: {state['user_query']}\n\nAnalysis Result:\n{result_str}\n\nGenerated Code:\n```python\n{state['generated_code']}\n```{metadata_str}\n\nPlease format this into an insightful analytics report.")
        ]
        
        response = llm.invoke(messages)
        formatted_output = response.content
        
        print(f"✅ Output formatted successfully")
        
        state['final_output'] = formatted_output
        state['messages'].append(AIMessage(content=formatted_output))
        state['next_step'] = 'end'
        
    except Exception as e:
        error_msg = f"Error formatting output: {str(e)}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# ROUTING LOGIC
# ============================================================================

def route_next_step(state: AnalyticsState) -> str:
    """Determine which node to go to next"""
    next_step = state.get('next_step', 'end')
    print(f"➡️ Routing to: {next_step}")
    return next_step

# ============================================================================
# BUILD THE GRAPH
# ============================================================================

def create_analytics_graph():
    """Create the LangGraph workflow"""
    
    # Initialize database
    init_code_database()
    
    # Create the graph
    workflow = StateGraph(AnalyticsState)
    
    # Add nodes
    workflow.add_node("load_data", load_data_from_file)
    workflow.add_node("check_cache", check_code_cache)
    workflow.add_node("generate_code", generate_python_code)
    workflow.add_node("execute_code", execute_python_code)
    workflow.add_node("format_output", format_output)
    
    # Set entry point
    workflow.set_entry_point("load_data")
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "load_data",
        route_next_step,
        {
            "check_cache": "check_cache",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "check_cache",
        route_next_step,
        {
            "generate_code": "generate_code",
            "execute_code": "execute_code",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "generate_code",
        route_next_step,
        {
            "execute_code": "execute_code",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "execute_code",
        route_next_step,
        {
            "format_output": "format_output",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "format_output",
        route_next_step,
        {
            "end": END
        }
    )
    
    return workflow.compile()

# ============================================================================
# MAIN EXECUTION FUNCTION
# ============================================================================

def run_analytics_query(file_path: str, user_query: str):
    """
    Main function to run analytics query
    
    Args:
        file_path: Path to Excel/CSV file
        user_query: Natural language query from user
    """
    print("="*80)
    print("🚀 ANALYTICS AGENT STARTING")
    print("="*80)
    
    # Create initial state
    initial_state = AnalyticsState(
        messages=[HumanMessage(content=user_query)],
        dataframe=pd.DataFrame(),
        file_path=os.path.join(os.getcwd(), 'data', file_path),
        user_query=user_query,
        generated_code="",
        cached_code="",
        execution_result={},
        final_output="",
        error="",
        next_step="load_data",
        query_metadata={}
    )
    
    # Create and run graph
    graph = create_analytics_graph()
    
    try:
        # Execute the workflow
        final_state = graph.invoke(initial_state)
        
        print("\n" + "="*80)
        print("✅ ANALYTICS COMPLETE")
        print("="*80)
        
        # Display final output
        if final_state.get('final_output'):
            print("\n📊 FINAL OUTPUT:\n")
            print(final_state['final_output'])
        elif final_state.get('error'):
            print(f"\n❌ ERROR: {final_state['error']}")
        
        return final_state
        
    finally:
        # Don't close pool here, keep it alive for subsequent queries
        pass

def cleanup():
    """Cleanup function to call at application shutdown"""
    DatabasePool.close_pool()

# ============================================================================
# EXAMPLE USAGE
# ============================================================================

if __name__ == "__main__":
    try:
        # Example 1: First run - generates code
        print("\n" + "🔵 EXAMPLE 1: First Query (will generate code)")
        print("-"*80)
        
        result1 = run_analytics_query(
            file_path="sales_data.xlsx",
            user_query="What are the top 5 products by total sales? Show revenue and units sold."
        )
        
        # Example 2: Same query - uses cached code
        print("\n\n" + "🔵 EXAMPLE 2: Same Query (will use cached code)")
        print("-"*80)
        
        result2 = run_analytics_query(
            file_path="sales_data.xlsx",
            user_query="What are the top 5 products by total sales? Show revenue and units sold."
        )
        
        # Example 3: Different query
        print("\n\n" + "🔵 EXAMPLE 3: Different Query")
        print("-"*80)
        
        result3 = run_analytics_query(
            file_path="sales_data.xlsx",
            user_query="Calculate the monthly sales trend for the last 6 months and identify if there's growth or decline"
        )
        
    finally:
        # Cleanup connections
        cleanup()

