# Research Assistant with Long-Term Memory

An AI Research Assistant built from scratch using **Google ADK** and **Vertex AI Agent Engine Memory Bank**. It combines live Google Search grounding with persistent cross-session memory.

## Project Structure

```text
research-assistant-project/
├── .gitignore
├── README.md
├── requirements.txt
├── create_engine.py
└── assistantResearch/
    ├── __init__.py
    ├── agent.py
    ├── agent-prompt.txt
    ├── search_agent.py
    └── search-prompt.txt


## setup
gcloud config set project <porject_id>
gcloud auth application-default login
gcloud auth application-default set-quota-project <project-id>

export GOOGLE_GENAI_USE_VERTEXAI=TRUE
export GOOGLE_CLOUD_PROJECT=<project-id>
export GOOGLE_CLOUD_LOCATION=us-central1



python create_engine.py
