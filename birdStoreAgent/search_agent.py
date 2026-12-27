from pathlib import Path

from google.adk.agents import Agent
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool

# Load search agent instructions from the dedicated prompt file.
PROMPT_PATH = Path(__file__).parent / "search-prompt.txt"
SEARCH_INSTRUCTION = PROMPT_PATH.read_text(encoding="utf-8")
# Selected for the search sub-agent because Flash-tier Vertex AI Gemini models
# pair low time-to-first-token latency with reliable tool/grounding orchestration,
# keeping multi-turn customer service responses snappy when delegating web lookups.
# Grounding with Google Search handles external or current bird-care facts with
# source attribution while keeping the root agent's own tool declarations isolated.
SEARCH_MODEL =  "gemini-3.8-flash"
search_agent = Agent(
    name="betty_web_search_agent",
    model=SEARCH_MODEL,
    description=(
        "Searches the public web using Google Search grounding for current "
        "bird care trends, avian news, and external information not stored in "
        "Betty's Bird Boutique documents or inventory database."
    ),
    instruction=SEARCH_INSTRUCTION,
    tools=[google_search],
)

search_agent_tool = AgentTool(agent=search_agent)