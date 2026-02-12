"""
Slikk Finance workflows
"""
import os
import asyncio
import logging
import uvicorn
import time
from dotenv import load_dotenv
os.environ["PYDANTIC_VERSION"] = "2"

# Fastapi
from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from langserve import add_routes
from langchain_core.runnables import chain

# local imports
from llms import get_llm
from workflows import get_internal_audit_agent

from validators.request_validator import validate_request, load_config
from validators.response_validator import load_response

# setup

load_dotenv(override=True)
logger = logging.getLogger(__name__)




llm = get_llm()

"""
messages = [
    ( "system", "You are a helpful assistant.",),
    ("human", "tell me a joke about speech therapists"),
]

res = llm.invoke(messages)
print(res)
"""

# Collate all workflows
# ===================================================================
graph_ia = get_internal_audit_agent()

graphs = {
    "internal_audit" : graph_ia
}



# API Setup
# =================================================================
app = FastAPI(
    title="Slikk FinAI Server",
    version="1.0",
    description="Slikk AI workflows",
)
router = APIRouter(prefix="/workflows")

# Set all CORS enabled origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    """
    error handling
    """
    print(exc)
    if exc.status_code == 400:
        return JSONResponse(
            status_code=exc.status_code,
            content={"message": "Bad Request: Please check your input."},
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"message": exc.detail},
    )

@app.get("/")
async def redirect_root_to_docs():
    """
    redirect
    """
    return RedirectResponse("/docs")

@app.get("/")
async def read_root():
    """
    redirect
    """
    return {"message": "Polling Service is running"}

# AI Logic
# =================================================================



@chain
def custom_chain(request_body):
    """
    API for presignup
    """
    try:
        logger.warning("------------START-----------------")
        logger.warning("Current time %s", time.time())
        input_body = validate_request(request_body)

        config, persona = load_config(input_body)
        
        reponse_body = load_response(input_body, None)
        messages = input_body['msg']

        logger.warning("Query: %s", messages)

        # with get_openai_callback() as cb:
        try:
            t3 = time.time()

            graph = graphs.get(persona)
            logger.warning('Persona: %s', persona)

            if graph:
                logger.warning(messages)
                events = graph.invoke({"messages": ("user", messages)}, config)
                logger.warning('events= %s', events)
            else:
                # Optional: handle unknown persona
                persona = 'internal_audit'
                graph = graphs.get(persona)
                logger.error('Unknown persona: %s', persona)
                logger.warning("Switch to default persona: %s", persona)
                events = graph.invoke({"messages": ("user", messages)}, config)
                logger.warning('events= %s', events)
            t4 = time.time()
            logger.warning("Time for graph exec: %s", t4-t3)
        except Exception as err:
            # err_json = error_parser(err)
            # if(err_json['error']['code']=='content_filter'):
            #     detected_content_filter, ai_message_filtered = content_filter_hanlding(err_json['error']['innererror']['content_filter_result'])
            #     print(ai_message_filtered)
            #     reponse_body['response'] = ai_message_filtered
            logging.error("Error (1): %s", err)
            return reponse_body
        
        try:
            llm_response = events.get('messages')[-1]
            logger.warning('here')
            logger.warning(llm_response)
            ai_message = llm_response.content
            cb = llm_response.usage_metadata
            
            content_filter_results = llm_response.response_metadata['prompt_filter_results'][0]['content_filter_results']
            # detected_content_filter, ai_message_filtered = content_filter_hanlding(content_filter_results)

            # if(not detected_content_filter):
            #     reponse_body['response'] = ai_message
            # else:
            #     reponse_body['response'] = ai_message_filtered
            
            reponse_body['response'] = ai_message
            reponse_body['total_tokens'] = 0 #cb['total_tokens']
            reponse_body['total_cost'] = 0 #cb.total_cost
            reponse_body['prompt_tokens'] = 0 #cb['prompt_tokens']
            reponse_body['completion_tokens'] = 0 #cb['completion_tokens']

            t5 = time.time()

            logger.warning("Time for call back: %s", t5-t4)
            logger.warning("Current time %s", time.time())
            logger.warning("------------END-----------------")
            return reponse_body
        except Exception as err:
            logging.error("Error (2): %s", err)
            return reponse_body
    except Exception as err:
        logging.error("Error (3): %s", err)
        return reponse_body


add_routes(app, custom_chain, path='/chat')



# Start service
# =================================================================
@app.on_event("startup")
async def startup_event():
    """
    Start polling service
    """
    logger.warning("Polling started.")


if __name__ == "__main__":
    logger.warning('-----------App Running----------------')
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv('PORT', '8000')))
