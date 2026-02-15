"""
Simple workflow steps for the following:

1. Load data
2. Generate pandas code
3. Execute pandas code
4. Post-process

while the steps are runnign informt he client
"""
import asyncio

from agno.agent import Agent
from agno.workflow.step import Step
from agno.workflow.steps import Steps
from agno.workflow.workflow import Workflow


from app.config import settings
from app.logger import logger
from app.models import get_client_models

# TODO: get client specific models
model = get_client_models()


# Define all steps - could be AI or non-AI
# ========================================


def load_data(
    workflow: Workflow,
    execution_input: WorkflowExecutionInput,
):  
    # implement logic to fetch user data and load it
    df = {}
    return df


