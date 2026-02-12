# multi_file_analytics_agent.py
import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import SimpleConnectionPool
import json
import hashlib
from typing import TypedDict, Annotated, Sequence, Optional, Dict, List
from langgraph.graph import StateGraph, END
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
import operator
from io import StringIO
import sys
import traceback
from datetime import datetime
from pathlib import Path
from config import DB_CONFIG, DATA_CONFIG
from llms import get_llm

# ============================================================================
# CONNECTION POOL
# ============================================================================
from dotenv import load_dotenv
load_dotenv(override=True)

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

class FileMetadata(TypedDict):
    """Metadata for a single file"""
    file_path: str
    file_name: str
    file_size: int
    columns: List[str]
    row_count: int
    description: str
    is_selected: bool

class AnalyticsPlan(TypedDict):
    """Structure for analytics plan"""
    objective: str
    selected_files: List[str]
    steps: List[Dict[str, str]]
    expected_output: str
    reasoning: str

class AnalyticsState(TypedDict):
    """State for the multi-file analytics agent"""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    data_directory: str
    available_files: List[FileMetadata]
    selected_files: List[str]
    dataframes: Dict[str, pd.DataFrame]  # filename -> dataframe mapping
    user_query: str
    analytics_plan: AnalyticsPlan
    generated_code: str
    cached_code: str
    execution_result: dict
    final_output: str
    error: str
    next_step: str
    query_metadata: dict

# ============================================================================
# DATABASE SETUP
# ============================================================================

def init_code_database():
    """Initialize PostgreSQL database for code caching"""
    conn = None
    try:
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
        # Create code cache table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS code_cache (
                id SERIAL PRIMARY KEY,
                query_hash VARCHAR(32) UNIQUE NOT NULL,
                query_text TEXT NOT NULL,
                python_code TEXT NOT NULL,
                analytics_plan JSONB,
                file_list TEXT[],
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                execution_count INTEGER DEFAULT 0,
                last_executed_at TIMESTAMP,
                avg_execution_time_ms FLOAT,
                success_rate FLOAT DEFAULT 1.0,
                metadata JSONB
            )
        ''')
        
        # Create indexes
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_query_hash 
            ON code_cache(query_hash)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_created_at 
            ON code_cache(created_at DESC)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_file_list
            ON code_cache USING GIN(file_list)
        ''')
        
        # Create execution logs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS execution_logs (
                id SERIAL PRIMARY KEY,
                query_hash VARCHAR(32) NOT NULL,
                executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                execution_time_ms FLOAT,
                success BOOLEAN,
                error_message TEXT,
                result_summary TEXT,
                files_used TEXT[],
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

def get_query_hash(query: str, files: List[str]) -> str:
    """Generate hash for query + file combination"""
    # Sort files for consistent hashing
    files_sorted = sorted(files)
    combined = f"{query.lower().strip()}|{','.join(files_sorted)}"
    return hashlib.md5(combined.encode()).hexdigest()

# ============================================================================
# TOOL 1: DISCOVER AND CATALOG FILES
# ============================================================================

def discover_files(state: AnalyticsState) -> AnalyticsState:
    """Discover all data files in the directory and catalog them"""
    print(f"🔍 Discovering files in: {state['data_directory']}")
    
    try:
        data_dir = Path(state['data_directory'])
        if not data_dir.exists():
            raise ValueError(f"Directory does not exist: {data_dir}")
        
        available_files = []
        
        # Find all supported files
        for ext in DATA_CONFIG.supported_formats:
            for file_path in data_dir.glob(f"*{ext}"):
                try:
                    print(f"📂 Analyzing: {file_path.name}")
                    
                    # Load file to get metadata
                    if ext in ['.xlsx', '.xls']:
                        df = pd.read_excel(file_path, nrows=5)
                    elif ext == '.csv':
                        df = pd.read_csv(file_path, nrows=5)
                    elif ext == '.json':
                        df = pd.read_json(file_path)
                        df = df.head(5)
                    elif ext == '.parquet':
                        df = pd.read_parquet(file_path)
                        df = df.head(5)
                    else:
                        continue
                    
                    # Get full row count
                    if ext in ['.xlsx', '.xls']:
                        full_df = pd.read_excel(file_path)
                    elif ext == '.csv':
                        full_df = pd.read_csv(file_path)
                    else:
                        full_df = df
                    
                    file_metadata = FileMetadata(
                        file_path=str(file_path),
                        file_name=file_path.name,
                        file_size=file_path.stat().st_size,
                        columns=list(df.columns),
                        row_count=len(full_df),
                        description=f"{file_path.stem.replace('_', ' ').title()}",
                        is_selected=False
                    )
                    
                    available_files.append(file_metadata)
                    print(f"   ✓ {file_path.name}: {len(full_df)} rows, {len(df.columns)} columns")
                    
                except Exception as e:
                    print(f"   ⚠️ Error reading {file_path.name}: {str(e)}")
                    continue
        
        if not available_files:
            raise ValueError(f"No valid data files found in {data_dir}")
        
        print(f"\n✅ Discovered {len(available_files)} files")
        
        state['available_files'] = available_files
        state['next_step'] = 'select_files'
        
    except Exception as e:
        error_msg = f"Error discovering files: {str(e)}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# TOOL 2: SELECT RELEVANT FILES
# ============================================================================

def select_relevant_files(state: AnalyticsState) -> AnalyticsState:
    """Use LLM to select which files are relevant to the query"""
    print(f"🎯 Selecting relevant files for query...")
    
    try:
        available_files = state['available_files']
        user_query = state['user_query']
        
        # Create file catalog for LLM
        file_catalog = []
        for idx, file_meta in enumerate(available_files):
            file_catalog.append({
                'index': idx,
                'name': file_meta['file_name'],
                'description': file_meta['description'],
                'columns': file_meta['columns'],
                'rows': file_meta['row_count'],
                'size_kb': file_meta['file_size'] / 1024
            })
        
        system_prompt = """You are a data analyst helping to select relevant data files for analysis.

Your task:
1. Review the available data files and their contents
2. Determine which files are needed to answer the user's query
3. Select ALL relevant files (queries may need multiple files for joins, comparisons, etc.)
4. Explain your selection reasoning

Respond ONLY with a JSON object in this exact format:
{
    "selected_indices": [0, 2, 3],
    "reasoning": "Brief explanation of why these files were selected"
}

Do not include any markdown formatting, just the raw JSON.
"""
        
        llm = get_llm()
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"""
User Query: {user_query}

Available Files:
{json.dumps(file_catalog, indent=2)}

Select the relevant files for this query.
""")
        ]
        
        response = llm.invoke(messages)
        
        # Parse response
        response_text = response.content.strip()
        if response_text.startswith('```json'):
            response_text = response_text.split('```json')[1].split('```')[0].strip()
        elif response_text.startswith('```'):
            response_text = response_text.split('```')[1].split('```')[0].strip()
        
        selection = json.loads(response_text)
        
        selected_indices = selection['selected_indices']
        reasoning = selection['reasoning']
        
        # Mark selected files
        selected_files = []
        for idx in selected_indices:
            if 0 <= idx < len(available_files):
                available_files[idx]['is_selected'] = True
                selected_files.append(available_files[idx]['file_name'])
        
        print(f"✅ Selected {len(selected_files)} files:")
        for fname in selected_files:
            print(f"   • {fname}")
        print(f"📝 Reasoning: {reasoning}")
        
        state['selected_files'] = selected_files
        state['available_files'] = available_files
        state['query_metadata']['file_selection_reasoning'] = reasoning
        state['next_step'] = 'load_files'
        
    except Exception as e:
        error_msg = f"Error selecting files: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# TOOL 3: LOAD SELECTED FILES
# ============================================================================

def load_selected_files(state: AnalyticsState) -> AnalyticsState:
    """Load all selected files into dataframes"""
    print(f"📂 Loading selected files...")
    
    try:
        dataframes = {}
        
        for file_meta in state['available_files']:
            if not file_meta['is_selected']:
                continue
            
            file_path = file_meta['file_path']
            file_name = file_meta['file_name']
            
            print(f"   Loading: {file_name}")
            
            # Load based on file type
            if file_path.endswith('.xlsx') or file_path.endswith('.xls'):
                df = pd.read_excel(file_path)
            elif file_path.endswith('.csv'):
                df = pd.read_csv(file_path)
            elif file_path.endswith('.json'):
                df = pd.read_json(file_path)
            elif file_path.endswith('.parquet'):
                df = pd.read_parquet(file_path)
            else:
                continue
            
            # Use a clean variable name (remove extension, spaces, special chars)
            var_name = Path(file_name).stem.replace(' ', '_').replace('-', '_')
            var_name = ''.join(c for c in var_name if c.isalnum() or c == '_')
            
            dataframes[var_name] = df
            
            print(f"      ✓ Loaded as '{var_name}': {df.shape[0]} rows × {df.shape[1]} columns")
        
        if not dataframes:
            raise ValueError("No files were loaded")
        
        print(f"\n✅ All files loaded successfully")
        
        state['dataframes'] = dataframes
        state['next_step'] = 'create_plan'
        
    except Exception as e:
        error_msg = f"Error loading files: {str(e)}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# TOOL 4: CREATE ANALYTICS PLAN
# ============================================================================

def create_analytics_plan(state: AnalyticsState) -> AnalyticsState:
    """Create a detailed analytics plan using LLM"""
    print(f"📋 Creating analytics plan...")
    
    try:
        dataframes = state['dataframes']
        user_query = state['user_query']
        
        # Create dataframe summaries
        df_summaries = []
        for var_name, df in dataframes.items():
            summary = f"""
DataFrame: {var_name}
Shape: {df.shape[0]} rows × {df.shape[1]} columns
Columns: {list(df.columns)}
Data Types:
{df.dtypes.to_string()}

Sample Data (first 3 rows):
{df.head(3).to_string()}

Basic Statistics:
{df.describe().to_string()}
"""
            df_summaries.append(summary)
        
        system_prompt = """You are an expert data analyst creating a comprehensive analytics plan.

Your task:
1. Understand the user's query and objectives
2. Analyze the available dataframes
3. Create a step-by-step analytics plan
4. Identify what needs to be calculated, joined, or analyzed
5. Determine the expected output format

Respond with a JSON object in this exact format:
{
    "objective": "Clear statement of what we're trying to achieve",
    "selected_files": ["file1", "file2"],
    "steps": [
        {
            "step_number": 1,
            "description": "What this step does",
            "action": "Specific pandas operation",
            "reasoning": "Why this step is needed"
        }
    ],
    "expected_output": "Description of final result format",
    "reasoning": "Overall approach and methodology"
}

Do not include markdown formatting, just the raw JSON.
"""
        
        llm = get_llm()
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"""
User Query: {user_query}

Available DataFrames:
{chr(10).join(df_summaries)}

Create a detailed analytics plan to answer this query.
""")
        ]
        
        response = llm.invoke(messages)
        
        # Parse response
        response_text = response.content.strip()
        if response_text.startswith('```json'):
            response_text = response_text.split('```json')[1].split('```')[0].strip()
        elif response_text.startswith('```'):
            response_text = response_text.split('```')[1].split('```')[0].strip()
        
        plan = json.loads(response_text)
        
        print(f"\n✅ Analytics Plan Created:")
        print(f"   Objective: {plan['objective']}")
        print(f"   Steps: {len(plan['steps'])}")
        for step in plan['steps']:
            print(f"      {step['step_number']}. {step['description']}")
        print(f"   Expected Output: {plan['expected_output']}")
        
        state['analytics_plan'] = plan
        state['next_step'] = 'check_cache'
        
    except Exception as e:
        error_msg = f"Error creating analytics plan: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# TOOL 5: CHECK CODE CACHE
# ============================================================================

def check_code_cache(state: AnalyticsState) -> AnalyticsState:
    """Check if code for this query and file combination exists"""
    print(f"🔍 Checking code cache...")
    
    conn = None
    try:
        query = state['user_query']
        selected_files = state['selected_files']
        query_hash = get_query_hash(query, selected_files)
        
        conn = DatabasePool.get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute('''
            SELECT 
                python_code, 
                analytics_plan,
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
            
            # Update execution count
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
# TOOL 6: GENERATE PYTHON CODE FROM PLAN
# ============================================================================

def generate_python_code(state: AnalyticsState) -> AnalyticsState:
    """Generate Python code based on the analytics plan"""
    print(f"🤖 Generating Python code from analytics plan...")
    
    try:
        dataframes = state['dataframes']
        plan = state['analytics_plan']
        user_query = state['user_query']
        
        # Create dataframe info
        df_info = []
        for var_name, df in dataframes.items():
            info = f"""
{var_name}:
  Shape: {df.shape[0]} rows × {df.shape[1]} columns
  Columns: {list(df.columns)}
  Sample:
{df.head(2).to_string()}
"""
            df_info.append(info)
        
        system_prompt = """You are an expert Python programmer generating pandas code for multi-dataframe analysis.

CRITICAL REQUIREMENTS:
1. DataFrames are already loaded with these variable names - DO NOT reload them
2. Store final result in a variable called 'result'
3. Use only pandas, numpy, and standard library
4. Include comments for each major step
5. Handle potential errors (null values, empty data, type mismatches)
6. The code should be executable as-is
7. Do NOT include markdown formatting or explanations
8. Return ONLY raw Python code
9. When joining dataframes, ensure proper key handling
10. Consider data quality issues

The code will have access to these DataFrame variables already loaded in scope.
"""
        
        llm = get_llm()
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"""
User Query: {user_query}

Analytics Plan:
{json.dumps(plan, indent=2)}

Available DataFrames:
{chr(10).join(df_info)}

Generate Python code to execute this analytics plan.
""")
        ]
        
        response = llm.invoke(messages)
        code = response.content.strip()
        
        # Clean up code
        if code.startswith('```python'):
            code = code.split('```python')[1].split('```')[0].strip()
        elif code.startswith('```'):
            code = code.split('```')[1].split('```')[0].strip()
        
        print(f"✅ Code generated successfully")
        print(f"📝 Generated code:\n{code}\n")
        
        state['generated_code'] = code
        state['query_metadata']['code_generated'] = True
        
        # Cache the code
        save_code_to_cache(
            user_query, 
            code, 
            state['selected_files'],
            plan,
            state['query_metadata']
        )
        
        state['next_step'] = 'execute_code'
        
    except Exception as e:
        error_msg = f"Error generating code: {str(e)}\n{traceback.format_exc()}"
        print(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

def save_code_to_cache(query: str, code: str, files: List[str], plan: dict, metadata: dict):
    """Save generated code to PostgreSQL cache"""
    conn = None
    try:
        query_hash = get_query_hash(query, files)
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
        # Convert to JSON
        plan_json = json.dumps(plan)
        metadata_json = json.dumps(metadata)
        
        cursor.execute('''
            INSERT INTO code_cache 
            (query_hash, query_text, python_code, analytics_plan, file_list, metadata)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (query_hash) 
            DO UPDATE SET 
                python_code = EXCLUDED.python_code,
                analytics_plan = EXCLUDED.analytics_plan,
                updated_at = CURRENT_TIMESTAMP,
                metadata = EXCLUDED.metadata
        ''', (query_hash, query, code, plan_json, files, metadata_json))
        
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
# TOOL 7: EXECUTE CODE ON MULTIPLE DATAFRAMES
# ============================================================================

def execute_python_code(state: AnalyticsState) -> AnalyticsState:
    """Execute the generated code on all dataframes"""
    print(f"⚙️ Executing Python code...")
    
    start_time = datetime.now()
    
    try:
        dataframes = state['dataframes']
        code = state['generated_code']
        query_hash = get_query_hash(state['user_query'], state['selected_files'])
        
        # Prepare execution environment with all dataframes
        exec_globals = {
            'pd': pd,
            'result': None
        }
        
        # Add all dataframes to the execution environment
        for var_name, df in dataframes.items():
            exec_globals[var_name] = df.copy()
        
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
                'execution_time_ms': execution_time,
                'files_used': state['selected_files']
            }
            
            state['execution_result'] = execution_result
            
            # Log execution
            log_execution(query_hash, execution_time, True, None, result, state['selected_files'])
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
        
        query_hash = get_query_hash(state['user_query'], state['selected_files'])
        log_execution(query_hash, execution_time, False, error_msg, None, state['selected_files'])
        update_cache_statistics(query_hash, execution_time, False)
        
        state['next_step'] = 'end'
    
    return state

def log_execution(query_hash: str, execution_time_ms: float, success: bool, 
                  error_message: Optional[str], result, files_used: List[str]):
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
            (query_hash, execution_time_ms, success, error_message, result_summary, files_used)
            VALUES (%s, %s, %s, %s, %s, %s)
        ''', (query_hash, execution_time_ms, success, error_message, result_summary, files_used))
        
        conn.commit()
        
    except Exception as e:
        print(f"⚠️ Failed to log execution: {str(e)}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            DatabasePool.release_connection(conn)

def update_cache_statistics(query_hash: str, execution_time_ms: float, success: bool):
    """Update cache statistics"""
    conn = None
    try:
        conn = DatabasePool.get_connection()
        cursor = conn.cursor()
        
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
# TOOL 8: FORMAT OUTPUT
# ============================================================================

def format_output(state: AnalyticsState) -> AnalyticsState:
    """Format execution results with plan context"""
    print(f"📊 Formatting output...")
    
    try:
        exec_result = state['execution_result']
        result = exec_result['result']
        plan = state['analytics_plan']
        
        system_prompt = """You are an analytics expert presenting comprehensive multi-file analysis results.

Your task:
1. Present the analytics plan that was executed
2. Show the data results in clear markdown tables
3. Provide insights and reasoning for each finding
4. Include context about which files were used
5. Add actionable recommendations

Format guidelines:
- Start with the objective and approach
- Use markdown tables for data
- Explain each major finding
- Connect insights back to the original question
- Be concise but thorough
- Highlight key metrics and trends
"""
        
        # Convert result to string
        if isinstance(result, pd.DataFrame):
            result_str = f"DataFrame with {result.shape[0]} rows × {result.shape[1]} columns:\n\n{result.to_markdown(index=False)}"
        elif isinstance(result, pd.Series):
            result_str = f"Series:\n\n{result.to_markdown()}"
        else:
            result_str = f"Result: {result}"
        
        # Add metadata
        exec_time = exec_result.get('execution_time_ms', 0)
        files_used = ', '.join(state['selected_files'])
        
        metadata_str = f"""
Execution Metadata:
- Files analyzed: {files_used}
- Execution time: {exec_time:.2f}ms
- Cache hit: {'Yes' if state['query_metadata'].get('cache_hit') else 'No'}
"""
        
        llm = ChatAnthropic(model="claude-sonnet-4-20250514", temperature=0.3)
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"""
User Query: {state['user_query']}

Analytics Plan:
{json.dumps(plan, indent=2)}

Analysis Result:
{result_str}

{metadata_str}

Generated Code:
```python
{state['generated_code']}
```

Please format this into a comprehensive analytics report.
""")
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
# ROUTING
# ============================================================================

def route_next_step(state: AnalyticsState) -> str:
    """Route to next step"""
    next_step = state.get('next_step', 'end')
    print(f"➡️ Routing to: {next_step}")
    return next_step

# ============================================================================
# BUILD GRAPH
# ============================================================================

def create_analytics_graph():
    """Create the LangGraph workflow"""
    
    init_code_database()
    
    workflow = StateGraph(AnalyticsState)
    
    # Add nodes
    workflow.add_node("discover_files", discover_files)
    workflow.add_node("select_files", select_relevant_files)
    workflow.add_node("load_files", load_selected_files)
    workflow.add_node("create_plan", create_analytics_plan)
    workflow.add_node("check_cache", check_code_cache)
    workflow.add_node("generate_code", generate_python_code)
    workflow.add_node("execute_code", execute_python_code)
    workflow.add_node("format_output", format_output)
    
    # Set entry point
    workflow.set_entry_point("discover_files")
    
    # Add edges
    workflow.add_conditional_edges(
        "discover_files",
        route_next_step,
        {"select_files": "select_files", "end": END}
    )
    
    workflow.add_conditional_edges(
        "select_files",
        route_next_step,
        {"load_files": "load_files", "end": END}
    )
    
    workflow.add_conditional_edges(
        "load_files",
        route_next_step,
        {"create_plan": "create_plan", "end": END}
    )
    
    workflow.add_conditional_edges(
        "create_plan",
        route_next_step,
        {"check_cache": "check_cache", "end": END}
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
        {"execute_code": "execute_code", "end": END}
    )
    
    workflow.add_conditional_edges(
        "execute_code",
        route_next_step,
        {"format_output": "format_output", "end": END}
    )
    
    workflow.add_conditional_edges(
        "format_output",
        route_next_step,
        {"end": END}
    )
    
    return workflow.compile()

# ============================================================================
# MAIN EXECUTION
# ============================================================================

def run_analytics_query(data_directory: str, user_query: str):
    """
    Main function to run multi-file analytics query
    
    Args:
        data_directory: Directory containing Excel/CSV files
        user_query: Natural language query
    """
    print("="*80)
    print("🚀 MULTI-FILE ANALYTICS AGENT STARTING")
    print("="*80)
    
    initial_state = AnalyticsState(
        messages=[HumanMessage(content=user_query)],
        data_directory=data_directory,
        available_files=[],
        selected_files=[],
        dataframes={},
        user_query=user_query,
        analytics_plan={},
        generated_code="",
        cached_code="",
        execution_result={},
        final_output="",
        error="",
        next_step="discover_files",
        query_metadata={}
    )
    
    graph = create_analytics_graph()
    
    try:
        final_state = graph.invoke(initial_state)
        
        print("\n" + "="*80)
        print("✅ ANALYTICS COMPLETE")
        print("="*80)
        
        if final_state.get('final_output'):
            print("\n📊 FINAL OUTPUT:\n")
            print(final_state['final_output'])
        elif final_state.get('error'):
            print(f"\n❌ ERROR: {final_state['error']}")
        
        return final_state
        
    finally:
        pass

def cleanup():
    """Cleanup connections"""
    DatabasePool.close_pool()

# ============================================================================
# EXAMPLE USAGE
# ============================================================================

if __name__ == "__main__":
    try:
        # Example 1: Cross-file analysis
        print("\n" + "🔵 EXAMPLE 1: Cross-file comparison")
        print("-"*80)
        
        result1 = run_analytics_query(
            data_directory="./data",
            user_query="Compare sales performance across all regions and identify the top performing products in each region"
        )
        
        # Example 2: Time series analysis
        print("\n\n" + "🔵 EXAMPLE 2: Trend analysis")
        print("-"*80)
        
        result2 = run_analytics_query(
            data_directory="./data",
            user_query="Analyze monthly revenue trends and customer acquisition rates over the past year"
        )
        
        # Example 3: Join operation
        print("\n\n" + "🔵 EXAMPLE 3: Multi-file join")
        print("-"*80)
        
        result3 = run_analytics_query(
            data_directory="./data",
            user_query="Join customer data with purchase history and calculate customer lifetime value by segment"
        )
        
    finally:
        cleanup()
    