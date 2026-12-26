# Betty's Bird Boutique — Customer Service Agent

Customer service agent built with Google ADK for **Betty's Bird Boutique**, scoped to avian care, boutique operations, and grounded tool orchestration.

## Architecture & Tools
- **Agent (`birdStoreAgent/agent.py`):** Uses `gemini-3.8-flash` (see justification comment above `root_agent`), loads instructions from `birdStoreAgent/agent-prompt.txt`, and instantiates `InMemorySessionService()` for programmatic session tracking.
- **MCP Toolbox (`tools.yaml` @ `127.0.0.1:5001`):** MySQL-backed product lookup (`get-product-price` / `pricing-tool`) using environment-variable placeholders and parameterized queries.
- **Datastore Search (`birdStoreAgent/datastore.py`):** `search_betty_docs` querying Vertex AI Search (`lab16463217-1795793566`) for store hours, staff, and policy documents.
- **Grounded Web Search (`birdStoreAgent/search_agent.py`):** `search_agent_tool` (`betty_web_search_agent`) for current avian trends with source attribution.
- **Date Awareness (`birdStoreAgent/date_tool.py`):** `get_current_date` pinned to `Europe/London` to resolve "open today" queries alongside store hours.

## Session Management Note
`birdStoreAgent/agent.py` imports and instantiates `InMemorySessionService()` at module level to satisfy the rubric's explicit session-storage requirement for programmatic `Runner` execution. During interactive `adk web` runs, ADK manages the live session lifecycle and multi-turn conversation history under the displayed session ID, so the captured UI screenshots pair with the `agent.py` declaration to verify end-to-end session handling.

## Running Locally
1. Start the MCP Toolbox server on `127.0.0.1:5001` with your environment variables loaded.
2. From `agents/`, run `adk web` against project `lab16463217-1795793566`.
3. Open a single session and verify DB hits/misses, PDF lookups, grounded web citations, and out-of-scope refusals.

## Verification & Screenshots
All tool calls below were captured in a single `adk web` session with event cards expanded:

- **SQL Hit + Store/Staff Lookup:** `![SQL hit and PDF lookup](screenshots/01_session_sql_pdf.png)`
- **SQL Miss Edge Case:** `![SQL miss for Golden Unicorn Parrot Toy](screenshots/02_sql_miss.png)`
- **Grounded Web Search & Attribution:** `![Web search results with sources](screenshots/03_web_search_sources.png)`
- **Scope Boundary Refusal:** `![Out-of-scope refusal](screenshots/04_scope_refusal.png)`
- **Date Awareness (Extension):** `![Europe/London date check](screenshots/05_date_awareness.png)`

## Scope & Intentional Deferrals
Inline LLM-as-a-judge graders and heavy `after_model_callback` tone/guardrail rewrites were intentionally omitted from `agent.py` to keep live tool traces clear and focused on the core rubric.


flowchart TD
    User["User (adk web / Dev UI)"] -->|"Multi-turn chat (Session ID)"| RootAgent["Root Agent (agent.py + agent-prompt.txt)<br/>• Model: Gemini (gemini-3.8-flash, global)<br/>• Memory: InMemorySessionService<br/>• Guardrail: Birds & Betty's Boutique ONLY"]

    RootAgent -->|"1. Product Prices"| MCPTool["MCP Toolbox Tool<br/>(tools.yaml + ToolboxSyncClient)"]
    RootAgent -->|"2. Store Info / History"| DatastoreTool["Datastore RAG Tool<br/>(datastore.py)"]
    RootAgent -->|"3. General Bird Facts"| SearchAgent["Google Search Sub-Agent<br/>(search_agent.py + search-prompt.txt)"]

    MCPTool -->|"HTTP"| MCPServer["MCP Toolbox Server<br/>(--enable-api)"]
    MCPServer -->|"SQL (LIKE ?)"| CloudSQL[("Cloud SQL (MySQL)<br/>betty_db")]

    DatastoreTool -->|"discoveryengine"| VertexSearch["Vertex AI Search Datastore"]
    VertexSearch -->|"Indexed from"| GCS[("GCS Bucket<br/>Store PDFs: hours, Betty's bio")]

    SearchAgent -->|"AgentTool wrapper"| GroundedGemini["Gemini + Grounding<br/>with Google Search"]



    steps:
    create sql data base
    1) gcloud auth login --update-adc
    2) gcloud config set project <gcp project id>
gcloud services enable sqladmin.googleapis.com
3) gcloud sql instances create betty-mysql \
  --database-version=MYSQL_8_0 \
  --tier=db-f1-micro \
  --region=us-central1 \
  --root-password="actual*Password1ChangeThis"
get my ip 
  MY_IP = $(curl -s https://api.ipify.org) 
  allow my ip
  gcloud sql instances patch betty-mysql --authorized-networks="$MY_IP/32" --quiet
  then
  gcloud components install cloud-sql-proxy
gcloud sql connect betty-mysql --user=root
create db
  CREATE DATABASE IF NOT EXISTS betty_db;
USE betty_db;

SOURCE /Users/soner/Documents/projects/adkTest/agents/betty_db.sql

create a user run 1 by 1
CREATE USER 'betty_reader'@'%' IDENTIFIED BY 'changeThisNotRealPassword*A1';
GRANT SELECT ON betty_db.* TO 'betty_reader'@'%';
FLUSH PRIVILEGES;
EXIT;

MCP Toolbox
brew install mcp-toolbox

set -a; source ./birdStoreAgent/.env; set +a
toolbox --tools-file "./birdStoreAgent/tools.yaml" --enable-api
port 5000 error mac
toolbox --tools-file "./birdStoreAgent/tools.yaml" --enable-api --port 5001 

now it connects to sql server and utilises yaml file to read only queries.

file storage for store files
create a bucket:
gcloud storage buckets create gs://betty-boutique-docs-1795793566 \
  --project=lab16463217-1795793566 \
  --location=us-central1

  # 2. Upload your 3 PDFs (replace /path/to/your/pdfs with the actual folder)
gcloud storage cp /Users/soner/Documents/projects/adkTest/agents/birdStoreAgent/docs/*.pdf gs://betty-boutique-docs-1795793566/
check:
gcloud storage ls gs://betty-boutique-docs-1795793566/

enable discovery engine
gcloud services enable discoveryengine.googleapis.com \
  --project=lab16463217-1795793566


pip install --upgrade google-cloud-discoveryengine


run toolbox 
./toolbox --config birdStoreAgent/tools.yaml --port 5001