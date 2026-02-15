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
from typing import Dict, Any, Optional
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

class AnalysisResult(BaseModel):
    """Schema for structured output to ensure business rules are met"""
    summary: str = Field(description="Executive summary of the findings")
    data_points: Dict[str, Any] = Field(description="Key metrics extracted")
    next_steps: Optional[str] = Field(description="Recommended actions")

class ProductionDataWorkflow(Workflow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Specialized Agent with System Prompts for Security
        self.analyst = Agent(
            model=model,
            description="Senior Data Analyst generating secure Pandas code.",
            instructions=[
                "You only have access to a dictionary of dataframes called 'dfs'.",
                "Produce only standard pandas operations. No 'os', 'sys', or 'subprocess' calls.",
                "Assign the final result to a variable named 'final_output'.",
                "If the query requires a chart, describe the data needed for it instead of plotting."
            ]
        )

    def load_data(self, folder_path: str) -> Dict[str, pd.DataFrame]:
        logger.info("workflow_step", step=1, message=f"Scanning {folder_path}")
        dfs = {}
        if not os.path.exists(folder_path):
            raise ValueError(f"Directory {folder_path} does not exist.")
            
        for file in os.listdir(folder_path):
            if file.endswith((".xlsx", ".csv")):
                path = os.path.join(folder_path, file)
                # Production tip: Use 'nrows' to sample data for LLM context without loading GBs
                dfs[file] = pd.read_excel(path) if file.endswith(".xlsx") else pd.read_csv(path)
        return dfs

    def run(self, user_query: str, folder_path: str) -> AnalysisResult:
        # --- 1. Load ---
        dfs = self.load_data(folder_path)
        
        # --- 2. Context Prep ---
        # Provide the LLM with column names/types so it doesn't guess
        schema_context = {name: df.columns.tolist() for name, df in dfs.items()}
        logger.info("workflow_step", step=2, message="Schemas extracted", files=list(schema_context.keys()))

        # --- 3-5. Iterative Generation & Validation ---
        max_retries = 3
        error_context = ""
        
        for attempt in range(max_retries):
            logger.info("workflow_step", step=3, message=f"Generating code (Attempt {attempt+1})")
            
            prompt = f"""
            User Query: {user_query}
            Available Dataframes and Columns: {schema_context}
            {f"Previous Error: {error_context}" if error_context else ""}
            Generate the python code to solve this.
            """
            
            code_response = self.analyst.run(prompt)
            clean_code = code_response.content.replace("```python", "").replace("```", "").strip()
            print(clean_code)

            # --- 4. Validation (Sandbox Execution) ---
            try:
                # Restricted global/local scope for security
                exec_globals = {"pd": pd, "dfs": dfs}
                exec_locals = {}
                
                # Execute the code
                exec(clean_code, exec_globals, exec_locals)
                
                if "final_output" in exec_locals:
                    logger.info("workflow_step", step=4, message="Validation passed")
                    raw_result = exec_locals["final_output"]
                    break
                else:
                    raise ValueError("Code executed but 'final_output' variable was not defined.")
            
            except Exception as e:
                error_context = str(e)
                logger.error("workflow_step", step=5, error=error_context, attempt=attempt+1)
                if attempt == max_retries - 1:
                    raise RuntimeError("Failed to generate valid analysis code.")

        # --- 6-7. Business Formatting ---
        logger.info("workflow_step", step=7, message="Finalizing response")
        
        formatter = Agent(
            model=model,
            output_schema=AnalysisResult, # Forces structured JSON output
            instructions="Format the data for a non-technical stakeholder following business rules."
        )
        
        final_response = formatter.run(f"Query: {user_query}\nData Result: {raw_result}")
        return final_response.content

analysis_flow = ProductionDataWorkflow()

# POs
# =============================
query = """
Background:

A Purchase Order (PO) is created by the Purchase Team for the procurement of materials or services. Once the vendor is finalized and commercial terms, including pricing, are agreed upon, the Purchase Order is prepared, reviewed, and approved by the Purchase Team. Upon approval, the PO is released to the selected vendor.

The Purchase Order contains key details such as item description, quantity, rate, total amount, delivery date, delivery terms, and other relevant commercial conditions.

Observation:

As part of this review process, the rate mentioned in the released Purchase Order is compared with the prevailing market price of the respective item. If the market price is found to be significantly lower than the Purchase Order rate, the variance is highlighted and reported as an observation.

Give full details to the user with citations from the data.

"""

query = """
"As part of this working, we verify the quantity of items ordered in the Purchase Order against the quantity of items actually received. If all items have not been received, the status of the Purchase Order remains Open in the system.

Further, we review whether any Purchase Order remains open and a subsequent Purchase Order for the same item has been raised at a higher price without complete receipt of items from the earlier Purchase Order. Such instances are highlighted as observations."
"""


# ACR
# =============================
query = """
"Background

The lease signing process consists of three documentation stages:

Term Sheet – Prepared during the deal discussion phase and approved internally by the Lessor.

EOI (Expression of Interest) – Issued to formally communicate the agreed commercial terms to the Lessee.

Lease Deed – Executed once the deal is finalized and ready for signing.

Upon signing of the EOI, the Finance Team creates a lease master in the ERP system for the purpose of invoice generation. At this stage, the lease status in the master is recorded as LOI/EOI. Once the Lease Deed is executed, the status in the lease master is updated to “Lease Deed.”

Observation:

As part of this working, we review the lease status reflected in the lease master. If the Lease Commencement Date (LCD) has passed while the status continues to remain LOI/EOI, it indicates that either the Lease Deed has not been executed or the lease status has not been updated by the Finance Team.

Further, as per legal requirements, Lease Deeds are required to be registered with the relevant authority within 120 days of execution. Accordingly, if more than 120 days have elapsed from the LCD and the lease status remains LOI/EOI, it indicates potential non-compliance with lease registration requirements, which is highlighted as an observation."

"""

data_dir = "./data"

try:
    print(f"🚀 Starting Workflow for query: '{query}'")
    
    # Execute the workflow
    # The .run() method handles steps 1-7 (Load, Gen, Validate, Exec, Format)
    result = analysis_flow.run(user_query=query, folder_path=data_dir)

    # Output the formatted business result
    print("\n--- ANALYSIS COMPLETE ---")
    print(f"Summary: {result.summary}")
    print(f"Key Metrics: {result.data_points}")
    print(f"Recommended Actions: {result.next_steps}")
except Exception as e:
        print(f"❌ Workflow failed: {e}")
