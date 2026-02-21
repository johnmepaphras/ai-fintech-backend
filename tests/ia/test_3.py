from fastapi import FastAPI

from agno.agent import Agent
from agno.tools.pandas import PandasTools
from agno.models.openai import OpenAIChat
# ---------------------------------------------------------------------------
# Create Agent
# ---------------------------------------------------------------------------
from app.config import settings
from app.logger import logger


app = FastAPI()

@app.get("/")
def health():
    return {"Hello": "World"}

import os
import pandas as pd
import structlog
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field
from agno.workflow import Workflow
from agno.agent import Agent
from agno.models.openai import OpenAIChat

# Use the structured logger we set up earlier
logger = structlog.get_logger()

model = OpenAIChat(
    id=settings.openrouter.model,
    temperature=settings.openrouter.temp,
    base_url=settings.openrouter.base_url,
    api_key=settings.openrouter.api_key
)


class MultiAnalysisResult(BaseModel):
    summary: str = Field(description="Business summary of the joined data analysis")
    insights: List[str] = Field(description="List of specific cross-table insights")
    data_preview: str = Field(description="Markdown string of the resulting dataframe head")
    data_points: Dict[str, Any] = Field(description="Key metrics extracted")

class ProductionDataWorkflow(Workflow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.analyst = Agent(
            model=model,
            description="Expert Data Scientist specialized in multi-table relational joins.",
            instructions=[
                "You have access to a dictionary 'dfs' where keys are filenames and values are DataFrames.",
                "To join data, use pd.merge(dfs['file1'], dfs['file2'], on='common_column').",
                "Always verify column existence before joining.",
                "Store the final combined result in a variable named 'final_output'."
            ]
        )

    def _get_detailed_schema(self, dfs: Dict[str, pd.DataFrame]) -> str:
        """Generates a detailed prompt context including columns and sample values."""
        context = "Available Dataframes:\n"
        for name, df in dfs.items():
            context += f"- {name}: Columns: {df.columns.tolist()} | Rows: {len(df)}\n"
        return context

    def run(self, user_query: str, folder_path: str) -> MultiAnalysisResult:
        # Step 1: Bulk Load
        logger.info("workflow_step", step=1, message="Loading all datasets")
        dfs = {}
        for file in os.listdir(folder_path):
            if file.endswith((".csv", ".xlsx")):
                path = os.path.join(folder_path, file)
                dfs[file] = pd.read_csv(path) if file.endswith(".csv") else pd.read_excel(path)

        # Step 2: Relation Discovery
        schema_context = self._get_detailed_schema(dfs)
        logger.info("workflow_step", step=2, message="Schema context prepared")

        # Step 3-5: Code Generation Loop with Multi-Table Context
        max_retries = 3
        last_error = ""
        
        for attempt in range(max_retries):
            prompt = f"""
            User Query: {user_query}
            {schema_context}
            {f"Last Error: {last_error}" if last_error else ""}
            
            Task: Write Python code to load, merge, and analyze these files to answer the query.
            Assign the final resulting DataFrame or Series to 'final_output'.
            """
            
            response = self.analyst.run(prompt)
            code = response.content.replace("```python", "").replace("```", "").strip()

            print(code)

            # Step 4: Secure Execution
            try:
                exec_context = {"pd": pd, "dfs": dfs}
                exec(code, exec_context)
                
                if "final_output" in exec_context:
                    raw_data = exec_context["final_output"]
                    logger.info("workflow_step", step=4, message="Multi-table code successful")
                    break
                else:
                    raise ValueError("Variable 'final_output' was not defined in the code.")
            except Exception as e:
                last_error = str(e)
                logger.error("workflow_step", step=5, error=last_error, attempt=attempt+1)
                if attempt == max_retries - 1:
                    raise RuntimeError(f"Workflow failed after {max_retries} attempts.")

        # Step 6-7: Format for Business
        formatter = Agent(
            model=model,
            output_schema=MultiAnalysisResult,
            instructions="Explain the relationship between the datasets and the final answer."
        )
        return formatter.run(f"Query: {user_query}\nResult Data: {raw_data}").content


from app.test_cases.ia import po_query_1, po_query_2, acr_query_1, acr_query_2, acr_query_3, sale_query_1

query = po_query_2

data_dir = "./data"

analysis_flow = ProductionDataWorkflow()

try:
    print(f"🚀 Starting Workflow for query: '{query}'")
    
    # Execute the workflow
    # The .run() method handles steps 1-7 (Load, Gen, Validate, Exec, Format)
    result = analysis_flow.run(user_query=query, folder_path=data_dir)

    # Output the formatted business result
    print("\n--- ANALYSIS COMPLETE ---")
    print(f"Summary: {result.summary}")
    print(f"Key Metrics: {result.data_points}")
    print(f"Key Metrics: {result.data_preview}")
    print(f"Key Metrics: {result.insights}")
    print(f"Recommended Actions: {result.next_steps}")
except Exception as e:
        print(f"❌ Workflow failed: {e}")