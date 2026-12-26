import os
from pathlib import Path
from dotenv import load_dotenv
from google.adk.agents import Agent
from toolbox_core import ToolboxSyncClient
from .search_agent import search_agent_tool
from .datastore import search_betty_docs
from google.adk.sessions import InMemorySessionService
from .date_tool import get_current_date

session_service = InMemorySessionService()

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH, override=False)


def _load_pricing_tool():
  toolbox_url = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001").rstrip("/")
  client = ToolboxSyncClient(toolbox_url)

  # Support both single-tool and toolset APIs depending on toolbox-core version.
  if hasattr(client, "load_tool"):
    return client.load_tool("get-product-price")
  if hasattr(client, "load_toolset"):
    return client.load_toolset("get-product-price")
  raise AttributeError(
      "ToolboxSyncClient has neither load_tool nor load_toolset; check your "
      "toolbox-core version."
  )


pricing_tool = _load_pricing_tool()
PROMPT_PATH = Path(__file__).parent / "agent-prompt.txt"
AGENT_INSTRUCTION = PROMPT_PATH.read_text(encoding="utf-8")

# Selected Gemini Flash for low-latency multi-tool orchestration across
# Cloud SQL pricing (MCP Toolbox), Vertex AI Search PDF retrieval, and
# delegated Google Search grounding within customer-service SLAs.
root_agent = Agent(
    name="betty_bird_boutique_agent",
    model="gemini-3.8-flash",
    description=(
        "Assistant for Betty's Bird Boutique that retrieves live product "
        "pricing from Cloud SQL and searches indexed store PDFs."
    ),
    instruction=AGENT_INSTRUCTION,
    tools=[pricing_tool, search_betty_docs,search_agent_tool,get_current_date],
)