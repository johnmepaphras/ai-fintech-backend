"""
Local Model Provider (Placeholder)
"""

from typing import Any, List

from app.ai.providers.base import BaseAIProvider


class LocalProvider(BaseAIProvider):
    """Local model provider - not yet implemented."""

    def get_chat_model(self, model_name: str, temperature: float = 0.0, **kwargs: Any):
        """Not implemented."""
        raise NotImplementedError("Local provider not yet implemented")

    async def generate(self, messages: List[Any], **kwargs: Any):
        """Not implemented."""
        raise NotImplementedError("Local provider not yet implemented")

    def get_embeddings(self, model_name: str = "text-embedding-3-small"):
        """Not implemented."""
        raise NotImplementedError("Local embeddings not yet implemented")
