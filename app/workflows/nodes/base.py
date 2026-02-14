"""
Base Node Class
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, Optional


class BaseNode(ABC):
    """Abstract base class for workflow nodes."""

    def __init__(self, name: str, config: Optional[Dict[str, Any]] = None):
        self.name = name
        self.config = config or {}

    @abstractmethod
    def execute(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the node logic."""
        pass

    def validate(self) -> bool:
        """Validate node configuration."""
        return True

    def get_config(self, key: str, default: Any = None) -> Any:
        """Get configuration value."""
        return self.config.get(key, default)


class NodeType(str, Enum):
    """Node types."""

    LLM = "llm"
    DATA = "data"
    ANALYTICS = "analytics"
    CONDITIONAL = "conditional"
    INTEGRATION = "integration"
    TOOL = "tool"
