from langchain_core.runnables import Runnable, RunnableConfig
from langchain_core.messages import HumanMessage
from states import State

class Assistant:
    def __init__(self, runnable: Runnable):
        self.runnable = runnable

    def __call__(self, state: State, config: RunnableConfig):
        while True:

            result = self.runnable.invoke(state)

            # user_id = config.get("user_id", None)
            # thread_id = config.get("thread_id", None)
            # state = {**state, "user_id": user_id, "thread_id": thread_id}

            # If the LLM happens to return an empty response, we will re-prompt it
            # for an actual response.
            if not result.tool_calls and (
                not result.content
                or isinstance(result.content, list)
                and not result.content[0].get("text")
            ):
                messages = state["messages"] + \
                    [("user", "Respond with a real output.")]
                state = {**state, "messages": messages}
                messages = state["messages"] + \
                    [("user", "Respond with a real output.")]
                state = {**state, "messages": messages}
            else:
                break
        return {"messages": result}
