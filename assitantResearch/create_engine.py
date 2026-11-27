import os
import vertexai

project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "lab16463217-1795793566")
location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")

client = vertexai.Client(project=project_id, location=location)
agent_engine = client.agent_engines.create()

resource_name = agent_engine.api_resource.name
engine_id = resource_name.split("/")[-1]

print(f"Full Resource Name: {resource_name}")
print(f"Agent Engine ID:    {engine_id}")