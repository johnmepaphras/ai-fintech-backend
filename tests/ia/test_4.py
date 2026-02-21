import json
import os
import pandas as pd
import structlog
from typing import Dict, Any
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from agno.workflow import Workflow
from agno.agent import Agent
from agno.models.openai import OpenAIChat

from app.config import settings
from app.logger import logger


# Setup Logger
logger = structlog.get_logger()

app = FastAPI()

# Enable CORS for frontend testing
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

model = OpenAIChat(
    id=settings.openrouter.model,
    temperature=settings.openrouter.temp,
    base_url=settings.openrouter.base_url,
    api_key=settings.openrouter.api_key
)

class StreamingDataWorkflow(Workflow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.analyst = Agent(
            model=model,
            description="Data Analyst. Assign final list of dicts to 'final_output' for charting.",
            instructions=["Generate a list of dictionaries for 'final_output' so it can be used in Recharts."]
        )

    async def run_stream(self, user_query: str, folder_path: str):
        try:
            # Step 1: Load Data
            yield self._format_event("status", "📂 Loading files...")
            dfs = {}
            for file in os.listdir(folder_path):
                if file.endswith(".csv"):
                    dfs[file] = pd.read_csv(os.path.join(folder_path, file))
            
            # Step 2: Analysis & Code Gen
            yield self._format_event("status", "🤖 AI generating analysis...")
            schema = {name: df.columns.tolist() for name, df in dfs.items()}
            
            prompt = f"Query: {user_query}. Data: {schema}. Create a list of dicts called 'final_output' for a bar chart."
            response = self.analyst.run(prompt)
            code = response.content.replace("```python", "").replace("```", "").strip()

            # Step 3: Execute & Validate
            yield self._format_event("status", "⚙️ Executing Python logic...")
            exec_globals = {"pd": pd, "dfs": dfs}
            exec(code, exec_globals)
            
            data_result = exec_globals.get("final_output", [])

            # Step 4: Stream Data to Frontend
            yield self._format_event("data", data_result)
            yield self._format_event("status", "✅ Analysis complete!")

        except Exception as e:
            yield self._format_event("error", str(e))

    def _format_event(self, event_type: str, data: Any):
        return f"data: {json.dumps({'type': event_type, 'content': data})}\n\n"

@app.get("/analyze")
async def analyze(query: str):
    workflow = StreamingDataWorkflow()
    # Ensure './data' folder exists with some CSVs
    return StreamingResponse(workflow.run_stream(query, "./data"), media_type="text/event-stream")
