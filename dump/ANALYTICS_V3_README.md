# Analytics V3 - Plan-and-Execute Agent

## Overview

`analytics_v3.py` is an enhanced analytics agent built with LangGraph that implements a comprehensive **Plan-Execute-Validate-Post-Process** workflow for data analysis.

## Features

### 1. Planning Phase
- **Query Analysis**: Automatically determines analysis type (trend, comparison, distribution, correlation, summary) based on user keywords
- **Visualization Planning**: Selects appropriate visualization type (line chart, bar chart, histogram, scatter plot, box plot, pie chart)
- **Validation Planning**: Checks data schema and quality before execution
- **Step Generation**: Creates a detailed analysis plan with 6-7 steps

### 2. Execution Phase
- **LLM-Powered Code Generation**: Uses LangChain LLM to generate pandas code tailored to the specific analysis type
- **Context-Aware Prompts**: Provides DataFrame schema, statistics, and analysis guidelines to the LLM
- **Safe Execution**: Executes code in a controlled environment with error handling

### 3. Validation Phase
- **Data Validation**:
  - Empty DataFrame check
  - Column count verification
  - Missing value detection
  - Data type analysis (numeric, categorical, datetime)
  - Duplicate row detection
  - Statistical sanity checks

- **Result Validation**:
  - Result existence check
  - Result type verification
  - DataFrame/Series size validation
  - Empty result warnings

### 4. Post-Processing Phase
- **Markdown Formatting**: Generates clean, readable output
- **Validation Status**: Displays all validation checks and warnings
- **Results Display**: Shows data in markdown tables (with truncation for large datasets)
- **Visualization Code**: Generates matplotlib/seaborn code for appropriate visualizations
- **Execution Details**: Includes execution time and result type information

## Workflow Diagram

```
User Query
    ↓
Load Data
    ↓
Validate DataFrame
    ↓
Plan Analysis
    ├─ Determine Analysis Type
    ├─ Determine Visualization Type
    ├─ Generate Visualization Code
    └─ Create Analysis Plan
    ↓
Generate Code
    ↓
Execute Code
    ↓
Validate Result
    ↓
Format Output
    ├─ Markdown Report
    ├─ Validation Summary
    ├─ Data Tables
    ├─ Visualization Code
    └─ Execution Details
    ↓
End
```

## Analysis Types

The agent automatically detects analysis type from query keywords:

| Type | Keywords | Default Visualization |
|-------|-----------|---------------------|
| **Trend** | trend, over time, monthly, weekly, yearly, time series, growth, decline, increase, decrease | Line Chart |
| **Comparison** | compare, vs, versus, difference, ranking, top, bottom, best, worst | Bar Chart |
| **Distribution** | distribution, spread, range, frequency, histogram, average, mean, median, variance | Histogram |
| **Correlation** | correlation, relationship, associated, related, affect, impact | Scatter Plot |
| **Summary** | (fallback for general queries) | Bar Chart |

## Usage

### Single DataFrame Mode (Legacy)

```python
from analytics_v3 import run_analytics_v3, cleanup

# Run a simple analysis
result = run_analytics_v3(
    file_path="sale_invoices.xlsx",
    user_query="Show me sales trends over time with monthly grouping"
)

# Access the results
print(result['final_output'])
print(result['validation_results'])
print(result['analysis_type'])
print(result['visualization_code'])

# Cleanup
cleanup()
```

### Multi-DataFrame Mode (NEW!)

```python
from analytics_v3 import run_analytics_v3_multi, cleanup

# Load all Excel files from data folder and analyze them together
result = run_analytics_v3_multi(
    data_folder="data",
    user_query="Compare sales across different data sources and identify trends"
)

# Access multi-dataframe results
print(result['final_output'])
print(result['dataframes'])  # All loaded dataframes
print(result['dataframe_metadata'])  # Schema information
print(result['dataframe_relationships'])  # Detected relationships
print(result['analysis_plan'])  # Multi-df analysis plan

# Cleanup
cleanup()
```
  +++++++ REPLACE

### Advanced Usage

```python
from analytics_v3 import run_analytics_v3, cleanup, AnalyticsV3State
import pandas as pd

# Example 1: Trend Analysis
result1 = run_analytics_v3(
    file_path="sale_invoices.xlsx",
    user_query="Show me sales trends over time with monthly grouping"
)

# Example 2: Comparison Analysis  
result2 = run_analytics_v3(
    file_path="sale_invoices.xlsx",
    user_query="What are the top 5 products by total sales?"
)

# Example 3: Distribution Analysis
result3 = run_analytics_v3(
    file_path="sale_invoices.xlsx",
    user_query="Show the distribution of invoice amounts and identify outliers"
)

# Example 4: Correlation Analysis
result4 = run_analytics_v3(
    file_path="sale_invoices.xlsx",
    user_query="Is there a correlation between invoice amount and quantity?"
)

# Example 5: Explicit Visualization Request
result5 = run_analytics_v3(
    file_path="sale_invoices.xlsx",
    user_query="Create a pie chart showing sales by region"
)

# Access detailed information
for result in [result1, result2, result3, result4, result5]:
    print(f"\n{'='*80}")
    print(f"Analysis: {result['user_query']}")
    print(f"Type: {result['analysis_type']}")
    print(f"Validation Passed: {result['validation_passed']}")
    print(f"Warnings: {result['warnings']}")
    print(f"Execution Time: {result['execution_result']['execution_time_ms']:.2f}ms")

cleanup()
```

## State Structure

The `AnalyticsV3State` TypedDict contains:

```python
{
    # Core fields
    'messages': List[Message],
    'dataframe': pd.DataFrame,  # Legacy single dataframe
    'file_path': str,  # Legacy single file path
    'user_query': str,
    'generated_code': str,
    'cached_code': str,
    'execution_result': dict,
    'final_output': str,
    'error': str,
    'next_step': str,
    'query_metadata': dict,
    
    # Multi-dataframe fields (NEW in V3)
    'dataframes': Dict[str, pd.DataFrame],  # All loaded dataframes with names as keys
    'dataframe_metadata': Dict[str, Dict],  # Schema and stats for each dataframe
    'dataframe_relationships': Dict[str, List[str]],  # Potential relationships
    'data_folder_path': str,  # Path to folder containing all data files
    
    # Planning fields (NEW in V3)
    'analysis_plan': List[str],
    'analysis_type': str,  # 'trend', 'comparison', 'distribution', 'correlation', 'summary', 'multi_dataframe_comparison'
    'visualization_type': Optional[str],
    'visualization_code': Optional[str],
    
    # Validation fields (NEW in V3)
    'validation_results': Dict[str, Any],
    'validation_passed': bool,
    'warnings': List[str]
}
```

## Multi-DataFrame Features (NEW!)

### Automatic Relationship Detection

The agent automatically analyzes all loaded dataframes and detects potential relationships:

- **Direct Column Matches**: Identifies columns with exact names across dataframes
- **Key Column Matches**: Detects potential join keys (e.g., 'id', 'product_id', 'customer_id')
- **Relationship Mapping**: Creates a map of which dataframes can be joined together

### Schema Analysis

For each dataframe, the agent extracts:
- Shape (rows × columns)
- Column names
- Data types
- Numeric columns
- Categorical columns
- Datetime columns
- Sample data (first 3 rows)
- Statistical summary

### Smart Planning

The multi-dataframe planning phase:
1. Identifies relevant dataframes based on query keywords
2. Checks for join opportunities between relevant dataframes
3. Determines appropriate analysis type (including 'multi_dataframe_comparison')
4. Suggests visualization approaches
5. Creates step-by-step analysis plan

### Example Multi-DataFrame Analysis

```python
from analytics_v3 import run_analytics_v3_multi, cleanup

# Query that requires combining multiple data sources
result = run_analytics_v3_multi(
    data_folder="data",
    user_query="What are the top products by combining sales and purchase data?"
)

# The agent will:
# 1. Load all Excel files from data folder
# 2. Analyze schemas of all dataframes
# 3. Detect that 'sale_invoices' and 'po_dump' share 'product_id'
# 4. Create a plan to merge these dataframes
# 5. Generate code that performs the merge and analysis
# 6. Validate results from both dataframes
# 7. Format output showing data sources used

print(result['analysis_plan'])
# Output:
# 1. Analyze query: 'What are the top products by combining sales and purchase data?'
# 2. Relevant dataframes: sale_invoices, po_dump
# 3. Multiple dataframes detected - checking for join opportunities...
#    - Potential join: sale_invoices ↔ po_dump (common: ['product_id'])
# 4. Analysis type: multi_dataframe_comparison
# 5. Recommended visualization: bar chart
# 6. Validate data quality across all relevant dataframes
# 7. Execute multi-dataframe analysis with appropriate joins/merges
# 8. Validate analysis results
# 9. Format output with multi-dataframe attribution

cleanup()
```
  +++++++ REPLACE

## Visualization Types Supported

The agent generates matplotlib/seaborn code for:

1. **Line Charts**: For time series and trend analysis
2. **Bar Charts**: For comparisons and rankings
3. **Histograms**: For distribution analysis
4. **Scatter Plots**: For correlation analysis
5. **Box Plots**: For distribution statistics and outliers
6. **Pie Charts**: For proportional analysis

### Running Visualization Code

The visualization code is provided as Python code that can be executed:

```python
import matplotlib.pyplot as plt
import seaborn as sns

# The agent provides the complete code
plt.figure(figsize=(12, 6))
# ... plotting code ...
plt.show()
```

## Validation Checks

### Data Validation

1. ✅ DataFrame not empty
2. ✅ Has columns
3. ⚠️ Missing values (if any)
4. ✅ Data types detected
5. ⚠️ Duplicate rows (if any)
6. ✅ Statistical checks

### Result Validation

1. ✅ Result exists
2. ✅ Result type valid
3. ⚠️ Empty result (if applicable)
4. ✅ Result dimensions

## Output Format

The final output is structured markdown:

```markdown
# Analytics Results

## Query
**Your question here**

## Analysis Type
trend

## Validation Status
✅ All validation checks passed

## Results
[markdown table with data]

## Execution Details
- Execution time: 123.45ms
- Result type: DataFrame

## Recommended Visualization: Line Chart
```python
import matplotlib.pyplot as plt
# ... visualization code ...
```
```

## Key Functions

### `determine_analysis_type(query, df)`
Analyzes the user query to determine the type of analysis needed.

**Returns**: 'summary', 'trend', 'comparison', 'distribution', or 'correlation'

### `determine_visualization_type(analysis_type, query, df)`
Determines appropriate visualization based on analysis type and user preferences.

**Returns**: 'line chart', 'bar chart', 'histogram', 'scatter plot', 'box plot', 'pie chart', or None

### `validate_dataframe(df)`
Performs comprehensive data quality checks.

**Returns**: Dict with 'passed', 'checks', 'warnings', 'errors', and 'data_types'

### `validate_execution_result(result)`
Validates the result of code execution.

**Returns**: Dict with 'passed', 'checks', 'warnings', 'errors'

### `generate_visualization_code(viz_type, df, query)`
Generates matplotlib/seaborn code for the specified visualization type.

**Returns**: Python code string or None

## Integration with Existing System

The `analytics_v3.py` can be integrated into the existing workflow system:

```python
# In workflows.py
from analytics_v3 import run_analytics_v3 as analytics_v3_tool

@tool
def analytics_v3_tool(query: str) -> str:
    """Use enhanced analytics V3 for analysis with planning and validation"""
    result = run_analytics_v3(
        file_path="sale_invoices.xlsx",
        user_query=query
    )
    return result['final_output']

# Add to your workflow
tools = [analytics_v3_tool]
```

## Comparison with Analytics V2

| Feature | Analytics V2 | Analytics V3 |
|---------|---------------|--------------|
| Planning | ❌ No explicit planning | ✅ Automatic analysis type detection |
| Validation | ⚠️ Basic error handling | ✅ Comprehensive data & result validation |
| Visualization | ❌ None | ✅ Query-aware visualization code generation |
| Post-Processing | ⚠️ Simple LLM formatting | ✅ Structured markdown with validation info |
| Analysis Types | Generic | ✅ 5 specialized types (trend, comparison, etc.) |

## Error Handling

The agent handles errors at multiple levels:

1. **Data Loading**: File format errors, missing files
2. **Validation**: Data quality issues, schema problems
3. **Code Generation**: LLM failures, invalid prompts
4. **Execution**: Python runtime errors, pandas exceptions
5. **Formatting**: Output generation failures

All errors are captured in the state and returned in the final output.

## Performance Considerations

- **Caching**: PostgreSQL connection pooling for database operations
- **Memory**: DataFrames are copied before execution to avoid side effects
- **Safety**: Code execution in isolated environment with captured output
- **Logging**: Comprehensive logging at each step for debugging

## Future Enhancements

Potential improvements for Analytics V4:

1. **Multi-DataFrame Support**: Enable joins and operations across multiple files
2. **Advanced Validation**: Add statistical significance tests, outlier detection
3. **Interactive Plots**: Generate actual plot images (base64 encoded)
4. **Caching**: Cache analysis plans and generated code
5. **Retry Logic**: Automatic retry with fallback strategies on failures
6. **Natural Language Explanations**: Add AI-generated insights and recommendations

## Troubleshooting

### Issue: "Execution result is None"
**Cause**: Generated code doesn't assign to 'result' variable
**Solution**: Check the system prompt instructions are being followed

### Issue: "Missing values found"
**Cause**: Data quality issues
**Solution**: Add data cleaning in the prompt or manually clean data

### Issue: "Unexpected result type"
**Cause**: LLM generated code returning unexpected types
**Solution**: Refine analysis type detection or system prompt

### Issue: Visualization code fails
**Cause**: matplotlib/seaborn not installed
**Solution**: Install packages: `pip install matplotlib seaborn`

## Dependencies

```
langgraph
langchain-core
langchain
pandas
numpy
matplotlib
seaborn
psycopg2
python-dotenv
```

## License

This implementation is part of the AI Analytics project and follows the same license terms.