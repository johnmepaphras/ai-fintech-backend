"""
Prompt Manager
"""

from typing import Dict, Optional
from langchain_core.prompts import ChatPromptTemplate


class PromptManager:
    """Manage prompt templates."""

    def __init__(self):
        self._templates: Dict[str, ChatPromptTemplate] = {}

    def register(self, name: str, template: ChatPromptTemplate) -> None:
        """Register a prompt template."""
        self._templates[name] = template

    def get(self, name: str) -> Optional[ChatPromptTemplate]:
        """Get a prompt template by name."""
        return self._templates.get(name)

    def list_templates(self) -> list[str]:
        """List all registered templates."""
        return list(self._templates.keys())


prompt_manager = PromptManager()
