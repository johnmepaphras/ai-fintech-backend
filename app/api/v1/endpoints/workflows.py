from fastapi import APIRouter, Request, HTTPException
from langchain_core.runnables import chain
import time

from app.llms import get_llm
from app.workflows.workflows import get_internal_audit_agent
from app.validators.request_validator import validate_request, load_config
from app.validators.response_validator import load_response
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/workflows", tags=["workflows"])

llm = get_llm()
graph_ia = get_internal_audit_agent()

graphs = {"internal_audit": graph_ia}


@chain
def custom_chain(request_body: dict) -> dict:
    """Process workflow request."""
    try:
        logger.info("Starting workflow request processing")
        start_time = time.time()

        input_body = validate_request(request_body)
        config, persona = load_config(input_body)
        response_body = load_response(input_body, None)
        messages = input_body.get("msg", "")

        logger.info("Query: %s", messages)

        try:
            graph = graphs.get(persona)
            logger.info("Persona: %s", persona)

            if not graph:
                persona = "internal_audit"
                graph = graphs.get(persona)
                logger.warning("Switched to default persona: %s", persona)

            events = graph.invoke({"messages": ("user", messages)}, config)

            try:
                llm_response = events.get("messages")[-1]
                ai_message = llm_response.content

                response_body["response"] = ai_message
                response_body["total_tokens"] = 0
                response_body["total_cost"] = 0
                response_body["prompt_tokens"] = 0
                response_body["completion_tokens"] = 0

                elapsed_time = time.time() - start_time
                logger.info("Request completed in %.2f seconds", elapsed_time)

                return response_body
            except Exception as err:
                logger.error("Error processing response: %s", err)
                return response_body
        except Exception as err:
            logger.error("Error executing graph: %s", err)
            return response_body
    except Exception as err:
        logger.error("Error validating request: %s", err)
        return {"response": f"Error processing request: {str(err)}"}


@router.post("/chat")
async def chat(request: Request):
    """Chat endpoint for workflow processing."""
    try:
        request_body = await request.json()
        return custom_chain.invoke(request_body)
    except Exception as err:
        logger.error("Error in chat endpoint: %s", err)
        raise HTTPException(status_code=500, detail=str(err))
