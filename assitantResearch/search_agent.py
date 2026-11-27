import os
from google.adk.agents import Agent
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool


def _load_search_prompt() -> str:
    prompt_path = os.path.join(os.path.dirname(__file__), "search-prompt.txt")
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()


search_agent = Agent(
    name="search_agent",
    model="gemini-3.8-flash",
    description="Searches the web using Google Search to find accurate, up-to-date information.",
    instruction=_load_search_prompt(),
    tools=[google_search],
)

search_agent_tool = AgentTool(agent=search_agent)