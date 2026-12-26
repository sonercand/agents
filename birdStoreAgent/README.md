<img width="1024" height="572" alt="image" src="https://github.com/user-attachments/assets/d1134c90-fe00-414d-8644-b4134c6a7fff" />

# Betty’s Bird Boutique — Customer Service Agent

A customer service agent built with **Google ADK** and **Vertex AI** for Betty’s Bird Boutique. It routes boutique hours and staff questions to Vertex AI Search, general avian questions to Google Search grounding through an `AgentTool`, and product pricing requests to Cloud SQL for MySQL through MCP Toolbox. Prompt guardrails keep responses focused on birds and the boutique.

## Features

- **Boutique information:** Answers store-hours and staff questions using indexed PDF documents in Vertex AI Search.
- **Avian knowledge:** Delegates general bird questions to a Google Search-grounded sub-agent.
- **Product prices:** Looks up catalog items in Cloud SQL for MySQL through MCP Toolbox.
- **Contextual conversation:** Supports follow-up questions within an ADK session.
- **Date awareness:** Provides the current date in the `Europe/London` timezone.

## Getting Started

These instructions cover a Google Cloud lab environment or a local setup with MCP Toolbox connected to Cloud SQL for MySQL.

### Prerequisites

- Python 3.11+
- Python dependencies: `google-adk`, `google-genai`, `google-cloud-discoveryengine`, `toolbox-core`
- MCP Toolbox for Databases binary v0.31.0+ (for `--enable-api`)
- Cloud SQL for MySQL instance populated with the `betty_db.sql` schema and data
- Access to a configured Vertex AI Search datastore containing the boutique documents
- Appropriate Google Cloud credentials and permissions

### Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/YOUR_ORG/YOUR_REPO.git
   cd agents
   ```

   Replace the example repository URL with your own repository URL.

2. Create a virtual environment and install dependencies:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. Create a `.env` file in the repository root. Configure your Google Cloud project ID, `GOOGLE_CLOUD_LOCATION`, Vertex AI Search datastore settings, MySQL connection credentials, and:

   ```dotenv
   TOOLBOX_URL=http://127.0.0.1:5001
   ```

   Use the environment variable names expected by your Python modules and the `${ENV_VAR}` references in `tools.yaml`. **Do not commit `.env` or credentials.**

4. Start MCP Toolbox in a terminal, from the directory containing `tools.yaml`. The following assumes that directory is one level below the repository root:

   ```bash
   set -a
   source ../.env
   set +a
   /path/to/toolbox --tools-file tools.yaml --enable-api --port 5001
   ```

   Replace `/path/to/toolbox` with the installed binary path. Keep this process running for product price lookups.

5. In another terminal, activate the virtual environment, enter the `agents/` directory if needed, and start the ADK previewer:

   ```bash
   adk web
   ```

   If using a hosted development environment, obtain the preview proxy URL:

   ```bash
   echo "$VSCODE_PROXY_URI" | sed 's/{{port}}/8000/'
   ```

   Open that URL with `dev-ui/` appended.

> **Note:** The `.env` loading command above assumes a trusted shell-compatible file. Adjust the relative path if `tools.yaml` is located elsewhere.

## Testing

Verification is performed end-to-end in a **single `adk web` session**. Expand the event cards to show tool arguments, responses, and source attribution. The rubric does not require a separate `pytest` suite.

| Step | Prompt | Expected tool | What to verify |
| --- | --- | --- | --- |
| 1 | “When are you open on Thursday?” | `search_betty_docs` (Vertex AI Search) | Thursday hours from indexed boutique PDFs |
| 2 | “Who is Betty?” | `search_betty_docs` (Vertex AI Search) | Betty’s background/bio in the same session |
| 3 | “What kind of bird did she own?” | `search_agent_tool` / `betty_web_search_agent` | Grounded bird-species answer using a compatible model |
| 4 | “What do they eat?” | `search_agent_tool` / `betty_web_search_agent` | Contextual diet answer with source attribution and quota pacing |
| 5 | “Can I buy that from you?” | `get-product-price` (MCP Toolbox) | Parameterized MySQL price lookup or explicit not-found response |

## Project Structure and Deliverables

| Path | Responsibility |
| --- | --- |
| `birdStoreAgent/agent.py` | Root agent setup and `InMemorySessionService()` |
| `birdStoreAgent/agent-prompt.txt` | Boutique/avian scope guardrails, model selection, and quota trade-offs |
| `tools.yaml` | MySQL `get-product-price` tool, `${ENV_VAR}` configuration, `LIKE` matching, and positional `?` parameters |
| `birdStoreAgent/datastore.py` | `search_betty_docs` via `google-cloud-discoveryengine`, `SearchRequest`, and summary extraction |
| `birdStoreAgent/search_agent.py` | Google Search-grounded sub-agent wrapped in `AgentTool`, with an explicit region-compatible model ID |
| `birdStoreAgent/date_tool.py` | `get_current_date` using `Europe/London` |
| `screenshots/` | Evidence of the five-step conversation with expanded tool panels |

### Verification Screenshots

- `screenshots/01_thursday_hours.png`
- `screenshots/01_thursday_hours.png` (also who is betty?)
- `screenshots/03_whatKindOfBirdDidSheOwn.png`
- `screenshots/04_whatDoTheyEat.png`
- `screenshots/08_canIbuyitfromYou.png`
- `screenshots/05_additional1.png` (what are your store hours? Can I call you at 5:15 pm tomorrow?)
- `screenshots/06_additional.png`
- `screenshots/07_additional.png`

Screenshots should show the same session ID across the conversation and expanded tool details.

## Model and Quota Notes

- The grounded search sub-agent uses an explicit, region-compatible model ID to avoid model-resolution errors such as an unavailable model alias returning HTTP 404.
- Some model configurations may encounter per-minute input-token `429 RESOURCE_EXHAUSTED` errors during rapid consecutive tool turns. Pace requests when testing.
- The pricing tool should return a clear not-found response when the requested item is absent.

## Built With

- **Google ADK:** Agent orchestration, `AgentTool`, `InMemorySessionService`, and `adk web`.
- **Vertex AI Search:** Unstructured PDF datastore retrieval through `google-cloud-discoveryengine`.
- **MCP Toolbox for Databases:** MySQL tool serving for `get-product-price`.
- **Cloud SQL for MySQL:** Product catalog and pricing data.
