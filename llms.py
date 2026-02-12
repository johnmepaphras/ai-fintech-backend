import os
import logging
from langchain_openai import AzureOpenAIEmbeddings, AzureChatOpenAI
# from langchain.chat_models import init_chat_model

logger = logging.getLogger(__name__)

def get_llm(model='gpt-4.omini', temperature=0.0):
    """
    Get LLM 
    """
    logger.info(f'Loading {model}')

    models_catalog = {
        "gpt-4.omini": {
            "AZURE_OPENAI_DEPLOYMENT_NAME": "slikk-gpt4omini",
            "MODEL": "azure_openai:gpt-4.omini"
            },

        "gpt-4.o": {
            "AZURE_OPENAI_DEPLOYMENT_NAME": "slikk-gpt4o",
            "MODEL": "azure_openai:gpt-4.o"
            },

        "gpt-5-mini": {
            "AZURE_OPENAI_DEPLOYMENT_NAME": "gpt-5-mini",
            "MODEL": "azure_openai:gpt-5-mini"
            },

    }

    if model not in models_catalog:
        raise ValueError(f"Model {model} not found in catalog")

    model_env = models_catalog[model]
    os.environ['AZURE_OPENAI_DEPLOYMENT_NAME'] = model_env["AZURE_OPENAI_DEPLOYMENT_NAME"]
    os.environ['MODEL'] = model_env["MODEL"]

    # return init_chat_model(
    #     model=os.getenv('MODEL'),
    #     azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME"),
    #     temperature=temperature,
    # )

    return AzureChatOpenAI(temperature=temperature,
                azure_endpoint="https://slikk-textgen.openai.azure.com/",
                api_key="9489488c4bbd4e62b92e178a30b58abc",
                api_version="2024-02-15-preview",
                model="slikk-gpt4omini", #os.getenv("AZURE_DEPLOYMENT_NAME"),
                timeout=30,
                max_retries=1
        )

def get_embeddings():
    """
    Get embeddings model
    """
    return AzureOpenAIEmbeddings(
            api_key=os.getenv("AZURE_EMBEDDINGS_OPENAI_API_KEY"),
            azure_endpoint=os.getenv("AZURE_EMBEDDINGS_OPENAI_ENDPOINT"),
            model=os.getenv("AZURE_EMBEDDINGS_DEPLOYMENT_NAME"),
            api_version=os.getenv("OPENAI_API_VERSION")
        )
