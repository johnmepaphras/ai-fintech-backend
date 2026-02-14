"""
OpenAI/Azure OpenAI Provider
"""

from typing import Any, List, Optional

from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings

from app.ai.providers.base import BaseAIProvider
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class OpenAIProvider(BaseAIProvider):
    """Azure OpenAI provider implementation."""

    MODELS_CATALOG = {
        "gpt-4.omini": {
            "deployment": "slikk-gpt4omini",
            "model": "azure_openai:gpt-4.omini",
        },
        "gpt-4o": {
            "deployment": "slikk-gpt4o",
            "model": "azure_openai:gpt-4.o",
        },
        "gpt-5-mini": {
            "deployment": "gpt-5-mini",
            "model": "azure_openai:gpt-5-mini",
        },
    }

    def __init__(
        self,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        api_version: Optional[str] = None,
    ):
        self.endpoint = endpoint or settings.AZURE_OPENAI_ENDPOINT
        self.api_key = api_key or settings.AZURE_OPENAI_API_KEY
        self.api_version = api_version or settings.AZURE_OPENAI_API_VERSION

    def get_chat_model(
        self,
        model_name: str = "gpt-4.omini",
        temperature: float = 0.0,
        **kwargs: Any,
    ) -> AzureChatOpenAI:
        """Get Azure OpenAI chat model."""
        if model_name not in self.MODELS_CATALOG:
            raise ValueError(f"Model {model_name} not found in catalog")

        model_config = self.MODELS_CATALOG[model_name]
        deployment = kwargs.pop("deployment", model_config["deployment"])

        logger.info(f"Loading Azure OpenAI model: {model_name}")

        return AzureChatOpenAI(
            temperature=temperature,
            azure_endpoint=self.endpoint,
            api_key=self.api_key,
            api_version=self.api_version,
            model=deployment,
            timeout=kwargs.get("timeout", 30),
            max_retries=kwargs.get("max_retries", 1),
            **kwargs,
        )

    async def generate(self, messages: List[Any], **kwargs: Any) -> Any:
        """Generate a response (delegate to chat model)."""
        model = kwargs.pop("model", "gpt-4.omini")
        llm = self.get_chat_model(model, **kwargs)
        return await llm.agenerate([messages])

    def get_embeddings(
        self, model_name: str = "text-embedding-3-small"
    ) -> AzureOpenAIEmbeddings:
        """Get Azure OpenAI embeddings model."""
        return AzureOpenAIEmbeddings(
            api_key=settings.AZURE_EMBEDDINGS_OPENAI_API_KEY,
            azure_endpoint=settings.AZURE_EMBEDDINGS_OPENAI_ENDPOINT,
            model=settings.AZURE_EMBEDDINGS_DEPLOYMENT_NAME,
            api_version=self.api_version,
        )


_openai_provider: Optional[OpenAIProvider] = None


def get_openai_provider() -> OpenAIProvider:
    """Get singleton OpenAI provider instance."""
    global _openai_provider
    if _openai_provider is None:
        _openai_provider = OpenAIProvider()
    return _openai_provider


def get_llm(
    model: str = "gpt-4.omini",
    temperature: float = 0.0,
    **kwargs: Any,
) -> AzureChatOpenAI:
    """Convenience function to get LLM instance."""
    return get_openai_provider().get_chat_model(model, temperature, **kwargs)
