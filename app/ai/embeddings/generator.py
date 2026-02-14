"""
Embeddings Generator
"""

from typing import List, Optional

from app.ai.providers.openai import get_openai_provider
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmbeddingsGenerator:
    """Generate embeddings for text."""

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or "text-embedding-3-small"
        self._embeddings = None

    @property
    def embeddings(self):
        """Lazy load embeddings model."""
        if self._embeddings is None:
            self._embeddings = get_openai_provider().get_embeddings(self.model_name)
        return self._embeddings

    def embed_text(self, text: str) -> List[float]:
        """Generate embedding for a single text."""
        return self.embeddings.embed_query(text)

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        return self.embeddings.embed_documents(texts)


embeddings_generator = EmbeddingsGenerator()
