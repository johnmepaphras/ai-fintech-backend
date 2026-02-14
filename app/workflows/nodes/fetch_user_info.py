"""
Fetch user info from request body to graph config
"""

from langchain_core.runnables import ensure_config
from langchain_core.tools import tool

from app.states import State
from app.utils.error_handler import check_value


@tool
def fetch_user_thread_information() -> dict:
    """Fetch the thread_id.

    Returns:
        A message response.
    """
    config = ensure_config()  # Fetch from the context
    configuration = config.get("configurable", {})

    thread_id = configuration.get("thread_id", "")
    user_id = configuration.get("user_id", "")

    check_value(thread_id)
    check_value(user_id)
    return {"thread_id": thread_id}


def user_info(state: State):
    """
    # DUMMY PLACE HOLDER
    """
    return {"user_id": fetch_user_thread_information.invoke({})}
