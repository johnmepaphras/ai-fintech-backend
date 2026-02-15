"""Dynamic Analytics Tool - Runtime DataFrame Analytics with Caching"""

import re
from typing import Dict, Optional, Any

import pandas as pd
from langchain_core.tools import tool

from app.llms import get_llm
from app.services.pandas_cache_service import get_pandas_cache_service
from app.analytics.df_query_system import DataFrameQuerySystem
from app.core.logging import get_logger

logger = get_logger(__name__)

llm = get_llm()


class DynamicAnalyticsEngine:
    """Runtime analytics engine that works with dynamically loaded DataFrames."""

    def __init__(
        self,
        dataframes: Dict[str, pd.DataFrame],
        client_id: str,
        use_case_id: Optional[str] = None,
    ):
        """
        Initialize the dynamic analytics engine.

        Args:
            dataframes: Dictionary of DataFrames to analyze
            client_id: Client identifier for caching
            use_case_id: Optional use case identifier
        """
        self.dataframes = dataframes
        self.client_id = client_id
        self.use_case_id = use_case_id
        self.query_system = DataFrameQuerySystem(llm=llm)

        # Add all DataFrames to the query system
        for name, df in dataframes.items():
            self.query_system.add_dataframe(name=name, df=df)

    def _extract_pandas_code(self, llm_response: str) -> Optional[str]:
        """
        Extract executable pandas code from LLM response.

        Args:
            llm_response: LLM response containing code

        Returns:
            Extracted code or None
        """
        # Try to find code in markdown blocks
        code_match = re.search(r"```python\n(.*?)\n```", llm_response, re.DOTALL)
        if code_match:
            return code_match.group(1)

        # Try to find code without language spec
        code_match = re.search(r"```\n(.*?)\n```", llm_response, re.DOTALL)
        if code_match:
            return code_match.group(1)

        # If no code block, assume the whole response is code
        return llm_response.strip() if llm_response.strip() else None

    def _execute_pandas_code(self, code: str, df: pd.DataFrame) -> Any:
        """
        Safely execute pandas code.

        Args:
            code: Pandas code to execute
            df: The DataFrame to operate on

        Returns:
            Execution result
        """
        try:
            # Create a local namespace with common imports and the DataFrame
            local_ns = {
                "pd": pd,
                "df": df,
                "result": None,
            }

            # Execute the code
            exec(code, {"__builtins__": __builtins__}, local_ns)

            return local_ns.get(
                "result", "Code executed successfully but no result variable found"
            )

        except Exception as e:
            logger.error(f"Error executing pandas code: {e}")
            return f"Error executing code: {str(e)}"

    def process_query(self, query: str) -> str:
        """
        Process a user query with caching support.

        Args:
            query: User's analytical query

        Returns:
            Query result
        """
        cache_service = get_pandas_cache_service()

        # Check cache first
        cached_code = cache_service.get_cached_code(
            query=query,
            client_id=self.client_id,
            use_case_id=self.use_case_id,
        )

        if cached_code:
            logger.info(f"Using cached code for query: {query[:50]}...")

            # Try to determine which DataFrame to use
            if self.dataframes:
                df_name = list(self.dataframes.keys())[0]
                df = self.dataframes[df_name]

                result = self._execute_pandas_code(cached_code, df)
                return f"[From Cache]\n\n{result}"

        # Use the DataFrameQuerySystem for new queries
        try:
            result = self.query_system.process_user_query(query)

            # Extract and cache the generated code
            # Note: The query_system uses an agent, so we can't easily extract the code
            # For proper caching, we'd need to modify the agent or use a different approach

            return result

        except Exception as e:
            logger.error(f"Error processing query: {e}")
            return f"Error processing query: {str(e)}"


# Global instance storage
_analytics_engines: Dict[str, DynamicAnalyticsEngine] = {}


def get_analytics_engine(
    session_id: str,
    dataframes: Dict[str, pd.DataFrame],
    client_id: str,
    use_case_id: Optional[str] = None,
) -> DynamicAnalyticsEngine:
    """
    Get or create an analytics engine for a session.

    Args:
        session_id: Session identifier
        dataframes: DataFrames to analyze
        client_id: Client identifier
        use_case_id: Optional use case identifier

    Returns:
        DynamicAnalyticsEngine instance
    """
    engine = DynamicAnalyticsEngine(
        dataframes=dataframes,
        client_id=client_id,
        use_case_id=use_case_id,
    )
    return engine


@tool
def dynamic_analytics_tool(
    query: str,
    session_id: str,
    client_id: str,
    use_case_id: str = None,
    dataframes_json: str = None,
) -> str:
    """
    Use this tool to answer financial analytics questions with runtime-loaded data.
    Supports caching of pandas code for improved performance.

    Args:
        query: The analytical question to answer
        session_id: The current session ID
        client_id: The client ID for caching and use case lookup
        use_case_id: Optional use case ID for specific prompts
        dataframes_json: JSON string of DataFrames (optional, for direct data passing)

    Returns:
        Analysis results with insights
    """
    from app.workflows.nodes.load_blob_files import load_files_from_blob

    logger.info(f"Processing analytics query: {query[:50]}...")

    try:
        # Load files from blob storage if not provided directly
        dataframes = {}

        if dataframes_json:
            # Parse JSON DataFrames if provided
            import json

            dfs_dict = json.loads(dataframes_json)
            for name, df_data in dfs_dict.items():
                dataframes[name] = pd.DataFrame(df_data)
        else:
            # Load from blob storage
            dataframes = load_files_from_blob(session_id=session_id)

        if not dataframes:
            return "No data available for analysis. Please upload files to the session first."

        # Create analytics engine
        engine = get_analytics_engine(
            session_id=session_id,
            dataframes=dataframes,
            client_id=client_id,
            use_case_id=use_case_id,
        )

        # Process the query
        result = engine.process_query(query)

        return result

    except Exception as e:
        logger.error(f"Error in dynamic analytics tool: {e}")
        return f"Error processing analytics query: {str(e)}"


@tool
def list_available_files_tool(session_id: str) -> str:
    """
    List all available files for a session that can be used for analysis.

    Args:
        session_id: The current session ID

    Returns:
        List of available files with metadata
    """
    from app.workflows.nodes.load_blob_files import (
        list_session_files,
        create_file_selection_prompt,
    )

    try:
        files = list_session_files(session_id)

        if not files:
            return "No files available in this session. Please upload files to get started."

        return create_file_selection_prompt(files)

    except Exception as e:
        logger.error(f"Error listing files: {e}")
        return f"Error listing files: {str(e)}"
