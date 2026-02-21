import os
import uuid
import time
import json
from datetime import datetime
from pydantic import BaseModel, Field, validator
from typing import Dict, Any, List, Optional, AsyncGenerator
import pandas as pd
import structlog

from agno.workflow import Workflow
from agno.agent import Agent
from agno.models.azure import AzureOpenAI
from agno.tools.sql import SQLTools


from app.config import settings
logger = structlog.get_logger()

# Initialize OpenAI model with error handling
try:
    # model = OpenAIChat(
        # id=settings.openrouter.model,
        # temperature=settings.openrouter.temp,
        # base_url=settings.openrouter.base_url,
        # api_key=settings.openrouter.api_key
    # )
    model = AzureOpenAI(
        id=settings.azure_openai.deployment,
        api_key=settings.azure_openai.api_key,
        azure_endpoint=settings.azure_openai.endpoint,
    )
    logger.info("model_initialized", model_id=settings.azure_openai.deployment)
except Exception as e:
    logger.error("model_initialization_failed", error=str(e))
    # Allow app to start but operations will fail gracefully
    model = None

# driver : mysqldb
mysql_db_url = "mysql+mysqldb://root:ird43DsT0GKBqCXWroaODHzVUx5ACcc3AP4S3ZkrlKb6S5gEcBr7JiDuJV15v7BT@4.213.225.179:3306/default?allowPublicKeyRetrieval=true&useSSL=false"


class RetailStreamingWorkflow(Workflow):
    """SQL based analytics engine for retail applications"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.correlation_id = str(uuid.uuid4())
        self.start_time = time.time()

        self.sql_agent = Agent(tools=[SQLTools(db_url=mysql_db_url)])

    async def run_stream(
        self,
        query: str
    ):
        """
        Streaming workflow for retail 
        """
        try:
            yield self.agent.print_response("List the tables in the database. Tell me about contents of one of the tables", markdown=True)
        except Exception as e:
            logger.error(
                "getting tables failed",
                correlation_id=self.correlation_id,
                error=str(e)
            )

