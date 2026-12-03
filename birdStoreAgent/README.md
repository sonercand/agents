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