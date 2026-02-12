"""
analytics_v3.py - Enhanced Plan-and-Execute Analytics Agent with Validation and Visualization

Features:
- Planning phase for analytics flow
- Basic validation checks
- Query-aware visualization generation
- Markdown-based post-processing
- Integration with existing dataframes
- Multi-dataframe support with automatic relationship detection
"""
import os
import pandas as pd
import numpy as np
from typing import TypedDict, Annotated, Sequence, Optional, List, Dict, Any
from langgraph.graph import StateGraph, END
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
import operator
from io import StringIO
import sys
import traceback
from datetime import datetime
import json
import hashlib
import logging
from pathlib import Path

from llms import get_llm
from config import DB_CONFIG

# Setup logging
logger = logging.getLogger(__name__)

# ============================================================================
# DATABASE CONNECTION POOL (from analytics_agent.py)
# ============================================================================

class DatabasePool:
    """PostgreSQL connection pool manager"""
    _pool = None
    
    @classmethod
    def get_pool(cls):
        """Get or create connection pool"""
        if cls._pool is None:
            from psycopg2.pool import SimpleConnectionPool
            cls._pool = SimpleConnectionPool(
                minconn=1,
                maxconn=10,
                **DB_CONFIG.get_connection_params()
            )
            logger.info("✅ PostgreSQL connection pool created")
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
            logger.info("🔒 PostgreSQL connection pool closed")

# ============================================================================
# STATE DEFINITION
# ============================================================================

class AnalyticsV3State(TypedDict):
    """Enhanced state for the plan-and-execute analytics agent with multi-dataframe support"""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    dataframe: pd.DataFrame  # Legacy single dataframe (for backward compatibility)
    file_path: str  # Legacy single file path
    user_query: str
    generated_code: str
    cached_code: str
    execution_result: dict
    final_output: str
    error: str
    next_step: str
    query_metadata: dict
    
    # Multi-dataframe fields (NEW)
    dataframes: Dict[str, pd.DataFrame]  # All loaded dataframes with names as keys
    dataframe_metadata: Dict[str, Dict]  # Schema and stats for each dataframe
    dataframe_relationships: Dict[str, List[str]]  # Potential relationships between dataframes
    data_folder_path: str  # Path to folder containing all data files
    
    # Planning fields
    analysis_plan: List[str]  # Planned analysis steps
    analysis_type: str  # Type of analysis (summary, trend, comparison, distribution)
    visualization_type: Optional[str]  # Type of visualization
    visualization_code: Optional[str]  # Code for generating visualizations
    
    # Validation fields
    validation_results: Dict[str, Any]  # Results of validation checks
    validation_passed: bool  # Overall validation status
    warnings: List[str]  # Any warnings from validation

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def get_query_hash(query: str) -> str:
    """Generate hash for query to use as cache key"""
    return hashlib.md5(query.lower().strip().encode()).hexdigest()

# ============================================================================
# VALIDATION FUNCTIONS
# ============================================================================

def validate_dataframe(df: pd.DataFrame) -> Dict[str, Any]:
    """Perform basic validation checks on dataframe"""
    validation_results = {
        'passed': True,
        'checks': [],
        'warnings': [],
        'errors': []
    }
    
    try:
        # Check 1: DataFrame is not empty
        if df.empty:
            validation_results['passed'] = False
            validation_results['errors'].append("DataFrame is empty")
            return validation_results
        validation_results['checks'].append("✓ DataFrame not empty")
        
        # Check 2: Check for columns
        if len(df.columns) == 0:
            validation_results['passed'] = False
            validation_results['errors'].append("DataFrame has no columns")
            return validation_results
        validation_results['checks'].append(f"✓ Has {len(df.columns)} columns")
        
        # Check 3: Check for missing values
        missing_counts = df.isnull().sum()
        total_missing = missing_counts.sum()
        if total_missing > 0:
            missing_cols = missing_counts[missing_counts > 0].to_dict()
            warning = f"Missing values found: {missing_cols}"
            validation_results['warnings'].append(warning)
            validation_results['checks'].append(f"⚠ {total_missing} missing values across columns")
        else:
            validation_results['checks'].append("✓ No missing values")
        
        # Check 4: Check data types
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object']).columns.tolist()
        datetime_cols = df.select_dtypes(include=['datetime64']).columns.tolist()
        
        validation_results['checks'].append(f"✓ {len(numeric_cols)} numeric columns")
        validation_results['checks'].append(f"✓ {len(categorical_cols)} categorical columns")
        if datetime_cols:
            validation_results['checks'].append(f"✓ {len(datetime_cols)} datetime columns")
        
        # Check 5: Check for duplicate rows
        duplicates = df.duplicated().sum()
        if duplicates > 0:
            validation_results['warnings'].append(f"Found {duplicates} duplicate rows")
            validation_results['checks'].append(f"⚠ {duplicates} duplicate rows")
        else:
            validation_results['checks'].append("✓ No duplicate rows")
        
        # Check 6: Basic statistics for numeric columns
        if numeric_cols:
            for col in numeric_cols[:3]:  # Check first 3 numeric columns
                try:
                    mean_val = df[col].mean()
                    std_val = df[col].std()
                    validation_results['checks'].append(f"✓ {col}: mean={mean_val:.2f}, std={std_val:.2f}")
                except:
                    pass
        
        validation_results['data_types'] = {
            'numeric': numeric_cols,
            'categorical': categorical_cols,
            'datetime': datetime_cols
        }
        
    except Exception as e:
        validation_results['passed'] = False
        validation_results['errors'].append(f"Validation error: {str(e)}")
    
    return validation_results

def validate_execution_result(result: Any) -> Dict[str, Any]:
    """Validate the result of code execution"""
    validation_results = {
        'passed': True,
        'checks': [],
        'warnings': [],
        'errors': []
    }
    
    try:
        # Check if result exists
        if result is None:
            validation_results['passed'] = False
            validation_results['errors'].append("Execution result is None")
            return validation_results
        validation_results['checks'].append("✓ Result exists")
        
        # Check result type
        result_type = type(result).__name__
        validation_results['checks'].append(f"✓ Result type: {result_type}")
        
        # Check if DataFrame
        if isinstance(result, pd.DataFrame):
            if result.empty:
                validation_results['warnings'].append("Result DataFrame is empty")
            else:
                validation_results['checks'].append(f"✓ DataFrame has {result.shape[0]} rows × {result.shape[1]} columns")
        
        # Check if Series
        elif isinstance(result, pd.Series):
            validation_results['checks'].append(f"✓ Series has {len(result)} values")
        
        # Check if numeric
        elif isinstance(result, (int, float, np.number)):
            validation_results['checks'].append(f"✓ Numeric result: {result}")
        
        # Check if list or dict
        elif isinstance(result, (list, dict)):
            validation_results['checks'].append(f"✓ Result is {result_type}")
        
        else:
            validation_results['warnings'].append(f"Unexpected result type: {result_type}")
        
    except Exception as e:
        validation_results['passed'] = False
        validation_results['errors'].append(f"Result validation error: {str(e)}")
    
    return validation_results

# ============================================================================
# MULTI-DATAFRAME ANALYSIS FUNCTIONS (NEW)
# ============================================================================

def analyze_dataframe_schemas(dataframes: Dict[str, pd.DataFrame]) -> Dict[str, Dict]:
    """
    Analyze schemas of all dataframes to extract metadata
    
    Returns: Dictionary with schema information for each dataframe
    """
    metadata = {}
    
    for df_name, df in dataframes.items():
        logger.info(f"📊 Analyzing schema for {df_name}...")
        
        df_metadata = {
            'shape': df.shape,
            'columns': list(df.columns),
            'dtypes': {col: str(dtype) for col, dtype in df.dtypes.items()},
            'numeric_cols': df.select_dtypes(include=[np.number]).columns.tolist(),
            'categorical_cols': df.select_dtypes(include=['object']).columns.tolist(),
            'datetime_cols': df.select_dtypes(include=['datetime64']).columns.tolist(),
            'sample': df.head(3).to_dict(),
            'stats': df.describe().to_dict() if len(df.select_dtypes(include=[np.number]).columns) > 0 else {}
        }
        
        metadata[df_name] = df_metadata
    
    return metadata

def detect_relationships(dataframes: Dict[str, pd.DataFrame], 
                        metadata: Dict[str, Dict]) -> Dict[str, List[str]]:
    """
    Detect potential relationships between dataframes based on common columns
    
    Returns: Dictionary mapping dataframe names to list of related dataframes
    """
    relationships = {}
    df_names = list(dataframes.keys())
    
    # Keywords that indicate potential join keys
    join_key_keywords = ['id', '_id', 'key', 'code', 'number', 'ref', 'no.', 'no']
    
    for i, df1_name in enumerate(df_names):
        df1 = dataframes[df1_name]
        df1_cols = [col.lower() for col in df1.columns]
        df1_key_cols = [col for col in df1.columns if any(kw in col.lower() for kw in join_key_keywords)]
        
        relationships[df1_name] = []
        
        for j, df2_name in enumerate(df_names):
            if i == j:
                continue
            
            df2 = dataframes[df2_name]
            df2_cols = [col.lower() for col in df2.columns]
            
            # Find common columns
            common_cols = set(df1_cols) & set(df2_cols)
            
            if common_cols:
                relationships[df1_name].append({
                    'dataframe': df2_name,
                    'common_columns': list(common_cols),
                    'relationship_type': 'direct_match'
                })
            
            # Check for potential join keys (e.g., 'id' in df1 matches 'customer_id' in df2)
            for col1 in df1_key_cols:
                col1_lower = col1.lower()
                for col2 in df2.columns:
                    col2_lower = col2.lower()
                    if col1_lower in col2_lower or col2_lower in col1_lower:
                        if col1_lower != col2_lower:  # Not already counted as direct match
                            relationships[df1_name].append({
                                'dataframe': df2_name,
                                'potential_join': f"{col1} -> {col2}",
                                'relationship_type': 'potential_key_match'
                            })
    
    return relationships

def create_multi_dataframe_plan(query: str, 
                                 dataframes: Dict[str, pd.DataFrame],
                                 metadata: Dict[str, Dict],
                                 relationships: Dict[str, List[str]]) -> List[str]:
    """
    Create analysis plan considering all available dataframes
    
    Returns: List of analysis steps
    """
    plan = []
    df_names = list(dataframes.keys())
    query_lower = query.lower()
    
    # Step 1: Analyze query
    plan.append(f"1. Analyze query: '{query}'")
    
    # Step 2: Identify relevant dataframes
    relevant_dfs = []
    for df_name in df_names:
        # Check if dataframe name or columns appear in query
        df_cols_lower = [col.lower() for col in dataframes[df_name].columns]
        df_name_lower = df_name.lower()
        
        # Simple relevance check
        if (df_name_lower in query_lower or 
            any(col in query_lower for col in df_cols_lower)):
            relevant_dfs.append(df_name)
    
    # If no specific dataframes mentioned, use all
    if not relevant_dfs:
        relevant_dfs = df_names
    
    plan.append(f"2. Relevant dataframes: {', '.join(relevant_dfs)}")
    
    # Step 3: Check for potential joins
    join_needed = False
    if len(relevant_dfs) > 1:
        plan.append("3. Multiple dataframes detected - checking for join opportunities...")
        for df_name in relevant_dfs:
            if df_name in relationships and relationships[df_name]:
                for rel in relationships[df_name]:
                    if rel['dataframe'] in relevant_dfs:
                        join_needed = True
                        if rel['relationship_type'] == 'direct_match':
                            plan.append(f"   - Potential join: {df_name} ↔ {rel['dataframe']} (common: {rel['common_columns']})")
                        else:
                            plan.append(f"   - Potential join: {df_name} ↔ {rel['dataframe']} (possible: {rel['potential_join']})")
    
    # Step 4: Determine analysis type
    analysis_type = determine_analysis_type_multi(query, dataframes)
    plan.append(f"4. Analysis type: {analysis_type}")
    
    # Step 5: Determine visualization
    viz_type = determine_visualization_type(analysis_type, query, list(dataframes.values())[0])
    if viz_type:
        plan.append(f"5. Recommended visualization: {viz_type}")
    
    # Step 6: Data validation
    plan.append("6. Validate data quality across all relevant dataframes")
    
    # Step 7: Execute analysis
    if join_needed:
        plan.append("7. Execute multi-dataframe analysis with appropriate joins/merges")
    else:
        plan.append("7. Execute analysis on relevant dataframes")
    
    # Step 8: Validate results
    plan.append("8. Validate analysis results")
    
    # Step 9: Format output
    plan.append("9. Format output with multi-dataframe attribution")
    
    return plan

def determine_analysis_type_multi(query: str, dataframes: Dict[str, pd.DataFrame]) -> str:
    """
    Determine analysis type considering multiple dataframes
    """
    query_lower = query.lower()
    
    # Check for multi-dataframe keywords
    multi_keywords = ['combine', 'join', 'merge', 'compare between', 'cross', 'across', 'multiple', 'all']
    if any(kw in query_lower for kw in multi_keywords) and len(dataframes) > 1:
        return 'multi_dataframe_comparison'
    
    # Fall back to single dataframe analysis type
    first_df = list(dataframes.values())[0]
    return determine_analysis_type(query, first_df)

# ============================================================================
# PLANNING FUNCTIONS (SINGLE DATAFRAME)
# ============================================================================

def determine_analysis_type(query: str, df: pd.DataFrame) -> str:
    """
    Determine the type of analysis needed based on query
    
    Returns: 'summary', 'trend', 'comparison', 'distribution', or 'correlation'
    """
    query_lower = query.lower()
    
    # Trend-related keywords
    trend_keywords = ['trend', 'over time', 'monthly', 'weekly', 'yearly', 'time series', 
                      'growth', 'decline', 'increase', 'decrease', 'period', 'evolution']
    
    # Comparison-related keywords
    comparison_keywords = ['compare', 'vs', 'versus', 'difference', 'better', 'worse', 
                          'ranking', 'top', 'bottom', 'best', 'worst']
    
    # Distribution-related keywords
    distribution_keywords = ['distribution', 'spread', 'range', 'frequency', 'histogram',
                            'average', 'mean', 'median', 'mode', 'variance']
    
    # Correlation-related keywords
    correlation_keywords = ['correlation', 'relationship', 'associated', 'related',
                          'affect', 'impact', 'connection']
    
    # Check each type
    if any(kw in query_lower for kw in trend_keywords):
        return 'trend'
    elif any(kw in query_lower for kw in comparison_keywords):
        return 'comparison'
    elif any(kw in query_lower for kw in distribution_keywords):
        return 'distribution'
    elif any(kw in query_lower for kw in correlation_keywords):
        return 'correlation'
    else:
        return 'summary'

def determine_visualization_type(analysis_type: str, query: str, df: pd.DataFrame) -> Optional[str]:
    """
    Determine appropriate visualization type based on analysis and query
    """
    # Check if user explicitly mentions visualization
    query_lower = query.lower()
    viz_keywords = {
        'line chart': ['line', 'plot', 'graph'],
        'bar chart': ['bar'],
        'pie chart': ['pie'],
        'histogram': ['histogram'],
        'scatter plot': ['scatter'],
        'box plot': ['box']
    }
    
    for viz_type, keywords in viz_keywords.items():
        if any(kw in query_lower for kw in keywords):
            return viz_type
    
    # Default based on analysis type
    default_viz = {
        'trend': 'line chart',
        'comparison': 'bar chart',
        'distribution': 'histogram',
        'correlation': 'scatter plot',
        'summary': 'bar chart',
        'multi_dataframe_comparison': 'bar chart'
    }
    
    return default_viz.get(analysis_type, None)

def generate_visualization_code(viz_type: str, df: pd.DataFrame, query: str) -> Optional[str]:
    """
    Generate Python code for visualization
    """
    if viz_type is None:
        return None
    
    # Get first numeric column for simple visualization
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    categorical_cols = df.select_dtypes(include=['object']).columns.tolist()
    
    if not numeric_cols:
        return None
    
    code_templates = {
        'line chart': """import matplotlib.pyplot as plt
import seaborn as sns

# Line chart for trends
plt.figure(figsize=(12, 6))
df_plot = df.copy()

# Assuming there's a date/time column, use it; otherwise use index
if len({0}) > 0:
    x_col = '{1}'
else:
    x_col = df_plot.index

y_col = '{2}'

plt.plot(x_col, df_plot[y_col], marker='o', linewidth=2, markersize=6)
plt.title('Trend Analysis: {3}...', fontsize=14, fontweight='bold')
plt.xlabel(x_col, fontsize=12)
plt.ylabel(y_col, fontsize=12)
plt.grid(True, alpha=0.3)
plt.xticks(rotation=45, ha='right')
plt.tight_layout()
plt.show()
""".format(len(categorical_cols), categorical_cols[0] if categorical_cols else '', numeric_cols[0], query[:50]),
        
        'bar chart': """import matplotlib.pyplot as plt
import seaborn as sns

# Bar chart for comparisons
plt.figure(figsize=(12, 6))

if len({0}) > 0:
    x_col = '{1}'
    y_col = '{2}'
    sns.barplot(x=x_col, y=y_col, data=df, palette='viridis')
else:
    # No categorical column, use first few numeric columns
    df_plot = df[{3}].head(10)
    df_plot.plot(kind='bar', figsize=(12, 6), colormap='viridis')
    x_col = 'Index'

plt.title('Comparison Analysis: {4}...', fontsize=14, fontweight='bold')
plt.xlabel(x_col, fontsize=12)
plt.ylabel('{5}', fontsize=12)
plt.xticks(rotation=45, ha='right')
plt.grid(axis='y', alpha=0.3)
plt.tight_layout()
plt.show()
""".format(len(categorical_cols), categorical_cols[0] if categorical_cols else '', numeric_cols[0], 
             numeric_cols[:5] if len(numeric_cols) >= 5 else numeric_cols, query[:50], numeric_cols[0]),
        
        'histogram': """import matplotlib.pyplot as plt
import seaborn as sns

# Histogram for distribution
plt.figure(figsize=(12, 6))
plt.hist(df['{0}'].dropna(), bins=30, edgecolor='black', alpha=0.7, color='steelblue')
plt.title('Distribution Analysis: {1}...', fontsize=14, fontweight='bold')
plt.xlabel('{0}', fontsize=12)
plt.ylabel('Frequency', fontsize=12)
plt.grid(axis='y', alpha=0.3)
plt.tight_layout()
plt.show()

# Display statistics
print("Statistics:")
print(df['{0}'].describe())
""".format(numeric_cols[0], query[:50], numeric_cols[0]),
        
        'scatter plot': """import matplotlib.pyplot as plt
import seaborn as sns

# Scatter plot for correlation
plt.figure(figsize=(12, 6))

if len({0}) >= 2:
    x_col = '{1}'
    y_col = '{2}'
    plt.scatter(df[x_col], df[y_col], alpha=0.6, s=50)
    plt.title('Correlation Analysis: {3}...', fontsize=14, fontweight='bold')
    plt.xlabel(x_col, fontsize=12)
    plt.ylabel(y_col, fontsize=12)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.show()
    
    # Calculate correlation
    correlation = df[[x_col, y_col]].corr().iloc[0, 1]
    print("Correlation coefficient: {{:.3f}}".format(correlation))
""".format(len(numeric_cols), numeric_cols[0], numeric_cols[1] if len(numeric_cols) >= 2 else '', query[:50]),
        
        'box plot': """import matplotlib.pyplot as plt
import seaborn as sns

# Box plot for distribution statistics
plt.figure(figsize=(12, 6))

if len({0}) > 0 and len({1}) > 0:
    x_col = '{2}'
    y_col = '{3}'
    sns.boxplot(x=x_col, y=y_col, data=df, palette='Set2')
    plt.title('Distribution by Category: {4}...', fontsize=14, fontweight='bold')
else:
    sns.boxplot(data=df[{5}])
    plt.title('Distribution Analysis: {6}...', fontsize=14, fontweight='bold')

plt.xticks(rotation=45, ha='right')
plt.grid(axis='y', alpha=0.3)
plt.tight_layout()
plt.show()
""".format(len(categorical_cols), len(numeric_cols), categorical_cols[0] if categorical_cols else '', 
             numeric_cols[0], query[:50], numeric_cols[:5] if len(numeric_cols) >= 5 else numeric_cols, query[:50]),
        
        'pie chart': """import matplotlib.pyplot as plt

# Pie chart for proportions
plt.figure(figsize=(10, 8))

if len({0}) > 0:
    cat_col = '{1}'
    value_counts = df[cat_col].value_counts().head(8)
    plt.pie(value_counts, labels=value_counts.index, autopct='%1.1f%%', startangle=90, 
            colors=plt.cm.Set3(range(len(value_counts))))
    plt.title('Proportion Analysis: {1}', fontsize=14, fontweight='bold')
else:
    # Use numeric column
    num_col = '{2}'
    bins = pd.cut(df[num_col], bins=5)
    value_counts = bins.value_counts()
    plt.pie(value_counts, labels=[str(x) for x in value_counts.index], autopct='%1.1f%%',
            startangle=90, colors=plt.cm.Set3(range(len(value_counts))))
    plt.title('Distribution of {3}', fontsize=14, fontweight='bold')

plt.axis('equal')
plt.tight_layout()
plt.show()
""".format(len(categorical_cols), categorical_cols[0] if categorical_cols else '', 
             numeric_cols[0], numeric_cols[0])
    }
    
    return code_templates.get(viz_type, None)

# ============================================================================
# NODES
# ============================================================================

def load_multiple_dataframes(state: AnalyticsV3State) -> AnalyticsV3State:
    """Load multiple Excel files from data folder"""
    logger.info(f"📂 Loading multiple dataframes from: {state['data_folder_path']}")
    
    try:
        folder_path = state['data_folder_path']
        folder = Path(folder_path)
        
        # Initialize dictionary to store dataframes
        dataframes = {}
        metadata = {}
        
        # Get all Excel files in the folder
        excel_files = list(folder.glob("*.xlsx")) + list(folder.glob("*.xls"))
        
        if not excel_files:
            raise FileNotFoundError(f"No Excel files found in {folder_path}")
        
        # Load each Excel file
        for file_path in excel_files:
            # Skip temporary files
            if file_path.name.startswith('~$'):
                continue
            
            try:
                # Get filename without extension to use as key
                file_name = file_path.stem
                
                # Load Excel file into DataFrame
                df = pd.read_excel(file_path)
                
                # Validate dataframe
                validation = validate_dataframe(df)
                
                # Store DataFrame
                dataframes[file_name] = df
                metadata[file_name] = {
                    'validation': validation,
                    'shape': df.shape,
                    'columns': list(df.columns)
                }
                
                logger.info(f"✅ Loaded {file_name}: {df.shape[0]} rows × {df.shape[1]} columns")
                
            except Exception as e:
                logger.warning(f"⚠️ Error loading {file_path.name}: {str(e)}")
                continue
        
        if not dataframes:
            raise ValueError("No DataFrames were successfully loaded")
        
        # Analyze schemas and detect relationships
        schema_metadata = analyze_dataframe_schemas(dataframes)
        relationships = detect_relationships(dataframes, schema_metadata)
        
        # Update state
        state['dataframes'] = dataframes
        state['dataframe_metadata'] = schema_metadata
        state['dataframe_relationships'] = relationships
        
        # For backward compatibility, set the first dataframe as default
        first_df_name = list(dataframes.keys())[0]
        state['dataframe'] = dataframes[first_df_name]
        state['query_metadata'] = {
            'dataframe_count': len(dataframes),
            'dataframe_names': list(dataframes.keys()),
            'metadata': metadata
        }
        
        # Log loaded dataframes
        df_info = f"Loaded {len(dataframes)} dataframes: {', '.join(dataframes.keys())}"
        logger.info(f"✅ {df_info}")
        
        state['messages'].append(AIMessage(content=df_info))
        state['next_step'] = 'plan_analysis'
        
    except Exception as e:
        error_msg = f"Error loading dataframes: {str(e)}"
        logger.error(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

def load_data_from_file(state: AnalyticsV3State) -> AnalyticsV3State:
    """Load data from single file into pandas DataFrame (legacy mode)"""
    logger.info(f"📂 Loading data from: {state['file_path']}")
    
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
        
        logger.info(f"✅ Data loaded: {df.shape[0]} rows, {df.shape[1]} columns")
        logger.info(f"📊 Columns: {list(df.columns)}")
        
        # Perform initial validation
        validation = validate_dataframe(df)
        
        state['dataframe'] = df
        state['query_metadata'] = {
            'data_shape': df.shape,
            'columns': list(df.columns),
            'dtypes': df.dtypes.to_dict(),
            'validation': validation
        }
        state['messages'].append(
            AIMessage(content=f"Data loaded: {df.shape[0]} rows × {df.shape[1]} columns\nColumns: {', '.join(df.columns)}")
        )
        state['next_step'] = 'plan_analysis'
        
    except Exception as e:
        error_msg = f"Error loading data: {str(e)}"
        logger.error(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

def plan_analysis(state: AnalyticsV3State) -> AnalyticsV3State:
    """Plan the analysis based on user query and available data (multi-dataframe aware)"""
    logger.info(f"🎯 Planning analysis for query...")
    
    try:
        query = state['user_query']
        
        # Check if we have multiple dataframes
        if state.get('dataframes') and len(state['dataframes']) > 1:
            # Multi-dataframe planning
            dataframes = state['dataframes']
            metadata = state['dataframe_metadata']
            relationships = state['dataframe_relationships']
            
            # Create multi-dataframe plan
            analysis_plan = create_multi_dataframe_plan(query, dataframes, metadata, relationships)
            analysis_type = determine_analysis_type_multi(query, dataframes)
            
            state['analysis_plan'] = analysis_plan
            state['analysis_type'] = analysis_type
            
            # Determine visualization
            viz_type = determine_visualization_type(analysis_type, query, list(dataframes.values())[0])
            state['visualization_type'] = viz_type
            
            if viz_type:
                viz_code = generate_visualization_code(viz_type, list(dataframes.values())[0], query)
                state['visualization_code'] = viz_code
            
            # Collect validation warnings from all dataframes
            all_warnings = []
            all_passed = True
            for df_name, meta in metadata.items():
                validation = meta.get('validation', {})
                if validation.get('passed', True):
                    all_warnings.extend(validation.get('warnings', []))
                else:
                    all_passed = False
                    all_warnings.extend(validation.get('errors', []))
            
            state['warnings'] = all_warnings
            state['validation_passed'] = all_passed
            state['validation_results'] = {'dataframe_validations': {name: metadata[name].get('validation') for name in dataframes}}
            
            logger.info(f"✅ Multi-dataframe analysis plan created with {len(analysis_plan)} steps")
            
        else:
            # Single dataframe planning (existing logic)
            df = state['dataframe']
            
            # Determine analysis type
            analysis_type = determine_analysis_type(query, df)
            state['analysis_type'] = analysis_type
            logger.info(f"✓ Analysis type: {analysis_type}")
            
            # Determine visualization type
            viz_type = determine_visualization_type(analysis_type, query, df)
            state['visualization_type'] = viz_type
            logger.info(f"✓ Visualization type: {viz_type}")
            
            # Generate visualization code
            viz_code = generate_visualization_code(viz_type, df, query)
            state['visualization_code'] = viz_code
            
            # Create analysis plan
            analysis_plan = [
                f"1. Analyze query: '{query}'",
                f"2. Determine analysis type: {analysis_type}",
                f"3. Check data validation and quality",
                f"4. Execute analysis using pandas operations",
                f"5. Validate results",
                f"6. Format output with markdown",
            ]
            
            if viz_type and viz_code:
                analysis_plan.append(f"7. Generate {viz_type} visualization")
            
            state['analysis_plan'] = analysis_plan
            state['warnings'] = state['query_metadata']['validation'].get('warnings', [])
            state['validation_passed'] = state['query_metadata']['validation'].get('passed', True)
            state['validation_results'] = state['query_metadata']['validation']
            
            logger.info(f"✅ Analysis plan created with {len(analysis_plan)} steps")
        
        state['messages'].append(
            AIMessage(content="Analysis plan created:\n" + "\n".join(state['analysis_plan']))
        )
        
        state['next_step'] = 'generate_code'
        
    except Exception as e:
        error_msg = f"Error in planning: {str(e)}"
        logger.error(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

def generate_python_code(state: AnalyticsV3State) -> AnalyticsV3State:
    """Generate Python code using LLM based on user query and analysis type (multi-dataframe aware)"""
    logger.info(f"🤖 Generating Python code...")
    
    try:
        query = state['user_query']
        analysis_type = state.get('analysis_type', 'summary')
        
        # Check if we have multiple dataframes
        if state.get('dataframes') and len(state['dataframes']) > 1:
            # Multi-dataframe code generation
            dataframes = state['dataframes']
            metadata = state['dataframe_metadata']
            
            # Create comprehensive context for LLM
            df_info = "Available DataFrames:\n\n"
            for df_name, df in dataframes.items():
                df_info += f"DataFrame: {df_name}\n"
                df_info += f"  - Shape: {df.shape[0]} rows × {df.shape[1]} columns\n"
                df_info += f"  - Columns: {list(df.columns)}\n"
                df_info += f"  - Data types: {df.dtypes.to_string()}\n"
                df_info += f"  - Sample data:\n{df.head(2).to_string()}\n\n"
            
            # Add relationship information
            if state.get('dataframe_relationships'):
                df_info += "\nPotential Relationships:\n"
                for df_name, rels in state['dataframe_relationships'].items():
                    if rels:
                        df_info += f"\n{df_name} can join with:\n"
                        for rel in rels:
                            if rel['relationship_type'] == 'direct_match':
                                df_info += f"  - {rel['dataframe']} (common columns: {rel['common_columns']})\n"
                            else:
                                df_info += f"  - {rel['dataframe']} (possible: {rel['potential_join']})\n"
            
            system_prompt = f"""You are an expert Python data analyst specializing in {analysis_type} analysis with multiple dataframes.

CRITICAL REQUIREMENTS:
1. All DataFrames are already loaded with their names as keys (e.g., 'sale_invoices', 'po_dump', etc.)
2. You can access any dataframe using: df = dataframes['name']
3. Store final result in a variable called 'result'
4. Use only pandas, numpy, and standard library
5. When joining dataframes, use appropriate merge operations (pd.merge, pd.concat, etc.)
6. Handle potential errors gracefully (check for null values, empty data, etc.)
7. The code should be executable as-is
8. Do NOT include any markdown formatting, code blocks, or explanations
9. Return ONLY raw Python code
10. Ensure proper data type handling

Analysis Type Guidelines:
- For 'multi_dataframe_comparison': Combine data from multiple dataframes using joins/merges
- For 'trend': Use time-based grouping, calculate trends over periods
- For 'comparison': Compare categories, rankings, or differences
- For 'distribution': Calculate statistics, frequencies, ranges
- For 'correlation': Calculate correlations between numeric variables
- For 'summary': Provide overview statistics and key metrics

Example format for multi-dataframe:
# Merge sales and purchase data
sales_df = dataframes['sale_invoices']
po_df = dataframes['po_dump']
merged_df = pd.merge(sales_df, po_df, on='product_id', how='left')
result = merged_df.groupby('category').agg({'amount': 'sum'}).reset_index()
"""
        else:
            # Single dataframe code generation (existing logic)
            df = state['dataframe']
            
            # Create prompt for code generation
            df_info = f"""
DataFrame Information:
- Shape: {df.shape[0]} rows × {df.shape[1]} columns
- Columns: {list(df.columns)}
- Data types:
{df.dtypes.to_string()}

Analysis Type: {analysis_type}

First few rows:
{df.head(3).to_string()}

Basic statistics:
{df.describe().to_string()}
"""
            
            system_prompt = f"""You are an expert Python data analyst specializing in {analysis_type} analysis.

CRITICAL REQUIREMENTS:
1. The DataFrame is already loaded as 'df' - DO NOT reload it
2. Store final result in a variable called 'result'
3. Use only pandas, numpy, and standard library
4. Include comments explaining your logic
5. Handle potential errors gracefully (check for null values, empty data, etc.)
6. The code should be executable as-is
7. Do NOT include any markdown formatting, code blocks, or explanations
8. Return ONLY raw Python code
9. Ensure proper data type handling

Analysis Type Guidelines:
- For 'trend': Use time-based grouping, calculate trends over periods
- For 'comparison': Compare categories, rankings, or differences
- For 'distribution': Calculate statistics, frequencies, ranges
- For 'correlation': Calculate correlations between numeric variables
- For 'summary': Provide overview statistics and key metrics

Example format:
# Calculate total by category
result = df.groupby('category')['value'].sum().reset_index()
result = result.sort_values('value', ascending=False)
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
        
        logger.info(f"✅ Code generated successfully")
        logger.info(f"📝 Generated code:\n{code}\n")
        
        state['generated_code'] = code
        state['query_metadata']['code_generated'] = True
        
        state['next_step'] = 'execute_code'
        
    except Exception as e:
        error_msg = f"Error generating code: {str(e)}\n{traceback.format_exc()}"
        logger.error(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

def execute_python_code(state: AnalyticsV3State) -> AnalyticsV3State:
    """Execute the generated Python code with validation (multi-dataframe aware)"""
    logger.info(f"⚙️ Executing Python code with validation...")
    
    start_time = datetime.now()
    
    try:
        # Prepare execution environment
        if state.get('dataframes') and len(state['dataframes']) > 1:
            # Multi-dataframe execution
            exec_globals = {
                'dataframes': {name: df.copy() for name, df in state['dataframes'].items()},
                'pd': pd,
                'result': None
            }
        else:
            # Single dataframe execution
            exec_globals = {
                'df': state['dataframe'].copy(),
                'pd': pd,
                'result': None
            }
        
        # Import common libraries
        exec_globals['np'] = np
        
        code = state['generated_code']
        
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
            
            logger.info(f"✅ Code executed successfully in {execution_time:.2f}ms")
            
            # Validate the result
            result_validation = validate_execution_result(result)
            
            # Store execution result
            execution_result = {
                'success': True,
                'result': result,
                'output': output_text,
                'result_type': type(result).__name__,
                'execution_time_ms': execution_time,
                'validation': result_validation
            }
            
            state['execution_result'] = execution_result
            state['validation_results'].update(result_validation)
            state['validation_passed'] = state['validation_passed'] and result_validation['passed']
            
            # Add validation warnings to state warnings
            state['warnings'].extend(result_validation.get('warnings', []))
            
            state['next_step'] = 'format_output'
            
        except Exception as exec_error:
            sys.stdout = old_stdout
            raise exec_error
            
    except Exception as e:
        execution_time = (datetime.now() - start_time).total_seconds() * 1000
        error_msg = f"Error executing code: {str(e)}\n{traceback.format_exc()}"
        logger.error(f"❌ {error_msg}")
        
        state['error'] = error_msg
        state['execution_result'] = {
            'success': False,
            'error': error_msg,
            'execution_time_ms': execution_time,
            'validation': {'passed': False, 'errors': [error_msg]}
        }
        state['validation_passed'] = False
        
        state['next_step'] = 'end'
    
    return state

def format_output(state: AnalyticsV3State) -> AnalyticsV3State:
    """Format execution results into user-friendly markdown output with validation info"""
    logger.info(f"📊 Formatting output...")
    
    try:
        exec_result = state['execution_result']
        result = exec_result['result']
        query = state['user_query']
        analysis_type = state.get('analysis_type', 'summary')
        viz_type = state.get('visualization_type')
        viz_code = state.get('visualization_code')
        
        # Generate markdown output
        output_parts = []
        
        # Header
        output_parts.append(f"# Analytics Results\n")
        
        # Query Summary
        output_parts.append(f"## Query\n**{query}**\n")
        
        # Analysis Type
        output_parts.append(f"## Analysis Type\n{analysis_type}\n")
        
        # Data Source Information
        if state.get('dataframes') and len(state['dataframes']) > 1:
            output_parts.append("## Data Sources\n")
            output_parts.append(f"Used {len(state['dataframes'])} dataframes:\n")
            for df_name in state['dataframes'].keys():
                output_parts.append(f"- {df_name}: {state['dataframes'][df_name].shape[0]} rows × {state['dataframes'][df_name].shape[1]} columns\n")
            output_parts.append("")
        
        # Validation Status
        validation_passed = state.get('validation_passed', True)
        validation_warnings = state.get('warnings', [])
        
        output_parts.append("## Validation Status\n")
        if validation_passed and not validation_warnings:
            output_parts.append("✅ All validation checks passed\n")
        else:
            output_parts.append("⚠️ Validation Results:\n")
            if validation_warnings:
                for warning in validation_warnings:
                    output_parts.append(f"- {warning}\n")
        output_parts.append("")
        
        # Results
        output_parts.append("## Results\n")
        
        if isinstance(result, pd.DataFrame):
            if result.shape[0] <= 50:
                output_parts.append(result.to_markdown(index=False))
            else:
                output_parts.append(f"Showing first 50 of {result.shape[0]} rows:\n\n")
                output_parts.append(result.head(50).to_markdown(index=False))
            output_parts.append(f"\n\n*Total: {result.shape[0]} rows × {result.shape[1]} columns*\n")
        
        elif isinstance(result, pd.Series):
            output_parts.append(result.to_markdown())
            output_parts.append(f"\n\n*Total: {len(result)} values*\n")
        
        elif isinstance(result, (int, float, np.number)):
            output_parts.append(f"**Result:** {result}\n")
        
        elif isinstance(result, (list, dict, str)):
            output_parts.append(f"**Result:** {result}\n")
        
        else:
            output_parts.append(f"**Result:** {str(result)}\n")
        
        # Execution Info
        execution_time = exec_result.get('execution_time_ms', 0)
        output_parts.append(f"\n## Execution Details\n")
        output_parts.append(f"- Execution time: {execution_time:.2f}ms\n")
        output_parts.append(f"- Result type: {type(result).__name__}\n")
        
        # Visualization
        if viz_type and viz_code:
            output_parts.append(f"\n## Recommended Visualization: {viz_type}\n")
            output_parts.append("```python\n")
            output_parts.append(viz_code)
            output_parts.append("\n```\n")
            output_parts.append("*Run this code in a Python environment with matplotlib and seaborn installed to generate visualization.*\n")
        
        # Add any printed output
        if exec_result.get('output'):
            output_parts.append(f"\n## Additional Output\n```\n")
            output_parts.append(exec_result['output'])
            output_parts.append("\n```\n")
        
        final_output = "\n".join(output_parts)
        
        logger.info(f"✅ Output formatted successfully")
        
        state['final_output'] = final_output
        state['messages'].append(AIMessage(content=final_output))
        state['next_step'] = 'end'
        
    except Exception as e:
        error_msg = f"Error formatting output: {str(e)}"
        logger.error(f"❌ {error_msg}")
        state['error'] = error_msg
        state['next_step'] = 'end'
    
    return state

# ============================================================================
# ROUTING
# ============================================================================

def route_next_step(state: AnalyticsV3State) -> str:
    """Determine which node to go to next"""
    next_step = state.get('next_step', 'end')
    logger.info(f"➡️ Routing to: {next_step}")
    return next_step

# ============================================================================
# BUILD THE GRAPH
# ============================================================================

def create_analytics_v3_graph(use_multiple_dataframes: bool = False):
    """
    Create the enhanced LangGraph workflow with planning and validation
    
    Args:
        use_multiple_dataframes: If True, use multi-dataframe loading node
    """
    # Create the graph
    workflow = StateGraph(AnalyticsV3State)
    
    # Add nodes
    if use_multiple_dataframes:
        workflow.add_node("load_data", load_multiple_dataframes)
    else:
        workflow.add_node("load_data", load_data_from_file)
    
    workflow.add_node("plan_analysis", plan_analysis)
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
            "plan_analysis": "plan_analysis",
            "end": END
        }
    )
    
    workflow.add_conditional_edges(
        "plan_analysis",
        route_next_step,
        {
            "generate_code": "generate_code",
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
# MAIN EXECUTION FUNCTIONS
# ============================================================================

def run_analytics_v3(file_path: str, user_query: str):
    """
    Main function to run enhanced analytics query with planning and validation (single file mode)
    
    Args:
        file_path: Path to Excel/CSV file
        user_query: Natural language query from user
    """
    print("="*80)
    print("🚀 ANALYTICS V3 AGENT STARTING")
    print("🎯 Plan-Execute-Validate-Post-Process (Single DataFrame Mode)")
    print("="*80)
    
    # Create initial state
    initial_state = AnalyticsV3State(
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
        query_metadata={},
        
        # Multi-dataframe fields (empty for single mode)
        dataframes={},
        dataframe_metadata={},
        dataframe_relationships={},
        data_folder_path="",
        
        # Planning fields
        analysis_plan=[],
        analysis_type="",
        visualization_type=None,
        visualization_code=None,
        
        # Validation fields
        validation_results={},
        validation_passed=True,
        warnings=[]
    )
    
    # Create and run graph
    graph = create_analytics_v3_graph(use_multiple_dataframes=False)
    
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
        # Keep pool alive for subsequent queries
        pass

def run_analytics_v3_multi(data_folder: str, user_query: str):
    """
    Main function to run enhanced analytics query with multiple dataframes
    
    Args:
        data_folder: Path to folder containing Excel/CSV files
        user_query: Natural language query from user
    """
    print("="*80)
    print("🚀 ANALYTICS V3 AGENT STARTING")
    print("🎯 Plan-Execute-Validate-Post-Process (Multi-DataFrame Mode)")
    print("="*80)
    
    # Create initial state
    initial_state = AnalyticsV3State(
        messages=[HumanMessage(content=user_query)],
        dataframe=pd.DataFrame(),
        file_path="",
        user_query=user_query,
        generated_code="",
        cached_code="",
        execution_result={},
        final_output="",
        error="",
        next_step="load_data",
        query_metadata={},
        
        # Multi-dataframe fields
        dataframes={},
        dataframe_metadata={},
        dataframe_relationships={},
        data_folder_path=os.path.join(os.getcwd(), data_folder),
        
        # Planning fields
        analysis_plan=[],
        analysis_type="",
        visualization_type=None,
        visualization_code=None,
        
        # Validation fields
        validation_results={},
        validation_passed=True,
        warnings=[]
    )
    
    # Create and run graph
    graph = create_analytics_v3_graph(use_multiple_dataframes=True)
    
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
        # Keep pool alive for subsequent queries
        pass

def cleanup():
    """Cleanup function to call at application shutdown"""
    DatabasePool.close_pool()

# ============================================================================
# EXAMPLE USAGE
# ============================================================================

if __name__ == "__main__":
    try:
        # Example 1: Single dataframe analysis (legacy mode)
        print("\n" + "🔵 EXAMPLE 1: Single DataFrame Analysis")
        print("-"*80)
        
        result1 = run_analytics_v3(
            file_path="sale_invoices.xlsx",
            user_query="Show me sales trends over time with monthly grouping"
        )
        
        # Example 2: Multi-dataframe analysis (NEW!)
        print("\n\n" + "🔵 EXAMPLE 2: Multi-DataFrame Analysis")
        print("-"*80)
        
        result2 = run_analytics_v3_multi(
            data_folder="data",
            user_query="Compare sales across different data sources and identify trends"
        )
        
        # Example 3: Multi-dataframe with join suggestion
        print("\n\n" + "🔵 EXAMPLE 3: Multi-DataFrame with Join")
        print("-"*80)
        
        result3 = run_analytics_v3_multi(
            data_folder="data",
            user_query="What are the top products by combining sales and purchase data?"
        )
        
    finally:
        # Cleanup connections
        cleanup()