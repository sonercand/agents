import os
from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.tools.preload_memory_tool import preload_memory_tool
from .search_agent import search_agent_tool


def _load_agent_prompt() -> str:
    prompt_path = os.path.join(os.path.dirname(__file__), "agent-prompt.txt")
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()


async def auto_save_session_to_memory_callback(callback_context: CallbackContext):
    """Automatically saves the current session to the Memory Bank after each turn."""
    memory_service = callback_context._invocation_context.memory_service
    session = callback_context._invocation_context.session

    if memory_service and session:
        print("save session to memory")
        await memory_service.add_session_to_memory(session)


tools = [
    search_agent_tool,
    preload_memory_tool,
]

root_agent = Agent(
    name="research_assistant",
    model="gemini-3.8-flash",
    description="A research assistant that searches the web and remembers findings across sessions.",
    instruction=_load_agent_prompt(),
    tools=tools,
    after_agent_callback=auto_save_session_to_memory_callback,
)