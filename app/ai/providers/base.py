"""
Base AI Provider Interface
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult


class BaseAIProvider(ABC):
    """Abstract base class for AI providers."""

    @abstractmethod
    def get_chat_model(
        self,
        model_name: str,
        temperature: float = 0.0,
        **kwargs: Any,
    ) -> BaseChatModel:
        """Get a chat model instance."""
        pass

    @abstractmethod
    async def generate(
        self,
        messages: List[BaseMessage],
        **kwargs: Any,
    ) -> ChatResult:
        """Generate a response from messages."""
        pass

    @abstractmethod
    def get_embeddings(self, model_name: str = "text-embedding-3-small"):
        """Get embeddings model."""
        pass


class AIProviderFactory:
    """Factory for creating AI providers."""

    _providers: Dict[str, BaseAIProvider] = {}

    @classmethod
    def register(cls, name: str, provider: BaseAIProvider) -> None:
        """Register an AI provider."""
        cls._providers[name] = provider

    @classmethod
    def get(cls, name: str) -> Optional[BaseAIProvider]:
        """Get an AI provider by name."""
        return cls._providers.get(name)

    @classmethod
    def list_providers(cls) -> List[str]:
        """List all registered providers."""
        return list(cls._providers.keys())
