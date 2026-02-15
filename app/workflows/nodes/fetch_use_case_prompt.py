"""Fetch Use Case Prompt Node - Fetch client-specific system prompts"""

from typing import Optional

from app.services.use_case_service import get_use_case_service
from app.core.logging import get_logger

logger = get_logger(__name__)


def fetch_use_case_prompt(
    client_id: str,
    use_case_name: str = "general",
) -> tuple[str, Optional[str]]:
    """
    Fetch the system prompt for a client-specific use case.

    Args:
        client_id: Client identifier
        use_case_name: Name of the use case (default: "general")

    Returns:
        Tuple of (system_prompt, use_case_id)
    """
    use_case_service = get_use_case_service()
    return use_case_service.get_use_case_prompt(client_id, use_case_name)


def create_use_case_node(state: dict) -> dict:
    """
    LangGraph node to fetch client-specific system prompt.

    Args:
        state: Graph state containing client_id, use_case_name, etc.

    Returns:
        Updated state with system_prompt and use_case_id
    """
    client_id = state.get("client_id")
    use_case_name = state.get("use_case_name", "general")

    if not client_id:
        logger.warning("No client_id provided to create_use_case_node")
        state["error"] = "No client_id provided"
        return state

    # Fetch the system prompt
    system_prompt, use_case_id = fetch_use_case_prompt(client_id, use_case_name)

    state["system_prompt"] = system_prompt
    state["use_case_id"] = use_case_id
    state["use_case_name"] = use_case_name

    logger.info(f"Loaded use case '{use_case_name}' for client '{client_id}'")

    return state
