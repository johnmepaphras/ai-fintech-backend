import json
import os
import pandas as pd
import structlog
from typing import Dict, Any, List, Optional
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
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


class AnalysisInsight(BaseModel):
    """Single analytical insight with optional visualization"""
    title: str = Field(description="Insight title")
    description: str = Field(description="Detailed explanation")
    metric_value: Optional[str] = Field(default=None, description="Key metric if applicable")
    chart_type: Optional[str] = Field(default=None, description="Chart type: bar, line, pie, scatter, area")
    chart_data: Optional[List[Dict[str, Any]]] = Field(default=None, description="Data for Recharts")


class StreamingMultiAnalysisWorkflow(Workflow):
    """
    Streaming workflow that combines multi-table analysis with progressive updates.
    Streams both text insights and chart data at each step.
    """
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.analyst = Agent(
            model=model,
            description="Expert Data Scientist specialized in multi-table relational analysis and visualization.",
            instructions=[
                "You have access to a dictionary 'dfs' where keys are filenames and values are DataFrames.",
                "To join data, use pd.merge(dfs['file1'], dfs['file2'], on='common_column').",
                "Always verify column existence before joining.",
                "Store the final analysis result in 'final_output'.",
                "If visualization is needed, also create 'chart_data' as a list of dictionaries."
            ]
        )
        
        self.insight_generator = Agent(
            model=model,
            output_schema=AnalysisInsight,
            description="Business analyst who creates insights with visualizations.",
            instructions=[
                "Generate clear, actionable insights from data analysis results.",
                "Include chart_type and chart_data when visualization would add value.",
                "Ensure chart_data is a list of dicts compatible with Recharts library.",
                "Common chart types: bar, line, pie, area, scatter"
            ]
        )

    def _format_event(self, event_type: str, data: Any) -> str:
        """Format data as Server-Sent Event"""
        return f"data: {json.dumps({'type': event_type, 'content': data})}\n\n"

    def _get_detailed_schema(self, dfs: Dict[str, pd.DataFrame]) -> str:
        """Generate schema context for all dataframes"""
        context = "Available Dataframes:\n"
        for name, df in dfs.items():
            context += f"- {name}: Columns: {df.columns.tolist()} | Rows: {len(df)}\n"
            # Add sample values for better context
            context += f"  Sample: {df.head(2).to_dict(orient='records')}\n"
        return context

    async def run_stream(self, user_query: str, folder_path: str):
        """
        Main streaming workflow that progressively sends updates.
        
        Yields SSE events for:
        - status: Progress updates
        - insight: Analytical insights with optional charts
        - error: Error messages
        - complete: Final completion signal
        """
        try:
            # ============================================================
            # STEP 1: LOAD DATA
            # ============================================================
            yield self._format_event("status", {
                "step": 1,
                "message": "📂 Loading datasets from folder...",
                "progress": 10
            })
            
            dfs = {}
            files_loaded = []
            for file in os.listdir(folder_path):
                if file.endswith((".csv", ".xlsx")):
                    path = os.path.join(folder_path, file)
                    dfs[file] = pd.read_csv(path) if file.endswith(".csv") else pd.read_excel(path)
                    files_loaded.append(file)
            
            logger.info("workflow_step", step=1, files=files_loaded)
            
            yield self._format_event("status", {
                "step": 1,
                "message": f"✅ Loaded {len(dfs)} file(s): {', '.join(files_loaded)}",
                "progress": 20
            })

            # ============================================================
            # STEP 2: SCHEMA DISCOVERY
            # ============================================================
            yield self._format_event("status", {
                "step": 2,
                "message": "🔍 Analyzing data structure and relationships...",
                "progress": 30
            })
            
            schema_context = self._get_detailed_schema(dfs)
            logger.info("workflow_step", step=2, message="Schema prepared")
            
            # Stream schema insight
            schema_summary = {
                "title": "Data Structure Overview",
                "description": f"Found {len(dfs)} datasets with the following structure: " + 
                              ", ".join([f"{name} ({len(df)} rows)" for name, df in dfs.items()]),
                "metric_value": f"{sum(len(df) for df in dfs.values())} total rows"
            }
            yield self._format_event("insight", schema_summary)

            # ============================================================
            # STEP 3-5: CODE GENERATION WITH VALIDATION LOOP
            # ============================================================
            max_retries = 3
            last_error = ""
            raw_data = None
            generated_code = None
            
            for attempt in range(max_retries):
                yield self._format_event("status", {
                    "step": 3,
                    "message": f"🤖 AI generating analysis code (attempt {attempt + 1}/{max_retries})...",
                    "progress": 40 + (attempt * 10)
                })
                
                # Build prompt with context and error feedback
                prompt = f"""
                User Query: {user_query}
                {schema_context}
                {f"Previous Error: {last_error}\nPlease fix the error and try again." if last_error else ""}
                
                Task: Write Python code to load, merge, and analyze these files to answer the query.
                Requirements:
                1. Assign the final resulting DataFrame or Series to 'final_output'
                2. If creating a visualization, also create 'chart_data' as a list of dicts
                3. Ensure all column names are valid before merging
                4. Handle missing values appropriately
                """
                
                response = self.analyst.run(prompt)
                generated_code = response.content.replace("```python", "").replace("```", "").strip()
                
                logger.info("workflow_step", step=3, attempt=attempt+1, code_length=len(generated_code))

                # STEP 4: SECURE EXECUTION
                try:
                    yield self._format_event("status", {
                        "step": 4,
                        "message": "⚙️ Executing data analysis...",
                        "progress": 60
                    })
                    
                    exec_context = {"pd": pd, "dfs": dfs}
                    exec(generated_code, exec_context)
                    
                    if "final_output" not in exec_context:
                        raise ValueError("Variable 'final_output' was not defined in the code.")
                    
                    raw_data = exec_context["final_output"]
                    chart_data = exec_context.get("chart_data", None)
                    
                    logger.info("workflow_step", step=4, message="Code execution successful")
                    
                    yield self._format_event("status", {
                        "step": 4,
                        "message": "✅ Analysis executed successfully!",
                        "progress": 70
                    })
                    break
                    
                except Exception as e:
                    last_error = str(e)
                    logger.error("workflow_step", step=5, error=last_error, attempt=attempt+1)
                    
                    yield self._format_event("status", {
                        "step": 5,
                        "message": f"⚠️ Attempt {attempt + 1} failed: {last_error[:100]}...",
                        "progress": 50 + (attempt * 10)
                    })
                    
                    if attempt == max_retries - 1:
                        yield self._format_event("error", {
                            "message": f"Workflow failed after {max_retries} attempts.",
                            "last_error": last_error,
                            "code": generated_code
                        })
                        return

            # ============================================================
            # STEP 6: GENERATE PRIMARY INSIGHT WITH VISUALIZATION
            # ============================================================
            yield self._format_event("status", {
                "step": 6,
                "message": "📊 Generating insights and visualizations...",
                "progress": 80
            })
            
            # Convert raw_data to string representation for analysis
            if isinstance(raw_data, pd.DataFrame):
                data_str = raw_data.head(20).to_string()
                data_summary = f"DataFrame with {len(raw_data)} rows and {len(raw_data.columns)} columns"
            elif isinstance(raw_data, pd.Series):
                data_str = raw_data.head(20).to_string()
                data_summary = f"Series with {len(raw_data)} values"
            else:
                data_str = str(raw_data)
                data_summary = f"Result: {type(raw_data).__name__}"
            
            insight_prompt = f"""
            User Query: {user_query}
            Analysis Result: {data_str}
            Summary: {data_summary}
            
            Create a business insight with an appropriate visualization.
            If the data is numeric and can be charted, include chart_type and chart_data.
            Chart data should be a list of dicts suitable for Recharts (e.g., [{{"name": "A", "value": 10}}]).
            """
            
            primary_insight = self.insight_generator.run(insight_prompt).content
            logger.info("workflow_step", step=6, insight_generated=True)
            
            yield self._format_event("insight", {
                "title": primary_insight.title,
                "description": primary_insight.description,
                "metric_value": primary_insight.metric_value,
                "chart_type": primary_insight.chart_type,
                "chart_data": primary_insight.chart_data
            })

            # ============================================================
            # STEP 7: GENERATE ADDITIONAL INSIGHTS
            # ============================================================
            yield self._format_event("status", {
                "step": 7,
                "message": "💡 Extracting additional insights...",
                "progress": 90
            })
            
            # Generate 2-3 additional insights based on the data
            additional_insights_prompt = f"""
            Based on this analysis result:
            {data_str}
            
            Generate a secondary insight that provides additional context or a different perspective.
            This could be a trend, comparison, or notable pattern in the data.
            Include visualization if helpful.
            """
            
            secondary_insight = self.insight_generator.run(additional_insights_prompt).content
            
            yield self._format_event("insight", {
                "title": secondary_insight.title,
                "description": secondary_insight.description,
                "metric_value": secondary_insight.metric_value,
                "chart_type": secondary_insight.chart_type,
                "chart_data": secondary_insight.chart_data
            })

            # ============================================================
            # STEP 8: COMPLETION
            # ============================================================
            yield self._format_event("status", {
                "step": 8,
                "message": "✅ Analysis complete!",
                "progress": 100
            })
            
            yield self._format_event("complete", {
                "total_insights": 3,
                "files_analyzed": len(dfs),
                "code_generated": generated_code[:500] + "..." if len(generated_code) > 500 else generated_code
            })
            
            logger.info("workflow_complete", success=True)

        except Exception as e:
            logger.error("workflow_failed", error=str(e))
            yield self._format_event("error", {
                "message": "Fatal error in workflow",
                "error": str(e)
            })


# ============================================================
# API ENDPOINTS
# ============================================================

@app.get("/")
def health():
    return {"status": "healthy", "service": "streaming-analytics"}


@app.get("/analyze")
async def analyze_stream(query: str, folder: str = "./data"):
    """
    Streaming analysis endpoint.
    
    Query params:
    - query: User's analytical question
    - folder: Path to data folder (default: ./data)
    
    Returns SSE stream with events:
    - status: Progress updates
    - insight: Analytical insights with charts
    - error: Error messages
    - complete: Final summary
    """
    workflow = StreamingMultiAnalysisWorkflow()
    return StreamingResponse(
        workflow.run_stream(query, folder),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Disable nginx buffering
        }
    )


@app.post("/analyze-batch")
async def analyze_batch(queries: List[str], folder: str = "./data"):
    """
    Batch analysis endpoint for multiple queries.
    Returns array of streaming URLs.
    """
    return {
        "queries": queries,
        "stream_urls": [f"/analyze?query={q}&folder={folder}" for q in queries]
    }


# ============================================================
# STANDALONE TESTING
# ============================================================
"""
if __name__ == "__main__":
    import asyncio
    from app.test_cases.ia import po_query_2
    
    async def test_workflow():
        # Test the streaming workflow locally
        workflow = StreamingMultiAnalysisWorkflow()
        query = po_query_2
        folder = "./data"
        
        print(f"🚀 Starting Streaming Workflow for: '{query}'\n")
        print("=" * 60)
        
        async for event in workflow.run_stream(query, folder):
            # Parse and display the SSE event
            if event.startswith("data: "):
                event_data = json.loads(event[6:])
                event_type = event_data.get("type")
                content = event_data.get("content")
                
                if event_type == "status":
                    print(f"\n[{content['step']}] {content['message']}")
                elif event_type == "insight":
                    print(f"\n📊 INSIGHT: {content['title']}")
                    print(f"   {content['description']}")
                    if content.get('metric_value'):
                        print(f"   📈 Metric: {content['metric_value']}")
                    if content.get('chart_type'):
                        print(f"   📉 Chart: {content['chart_type']}")
                        print(f"   Data points: {len(content.get('chart_data', []))}")
                elif event_type == "error":
                    print(f"\n❌ ERROR: {content['message']}")
                elif event_type == "complete":
                    print(f"\n✅ COMPLETE: {content['total_insights']} insights generated")
                    print("=" * 60)
    
    asyncio.run(test_workflow())
"""
