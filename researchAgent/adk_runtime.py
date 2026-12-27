import json
import time
from typing import Any
from google.adk.agents import BaseAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
import os

os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
if "GOOGLE_CLOUD_PROJECT" not in os.environ and "PROJECT_ID" in os.environ:
    os.environ["GOOGLE_CLOUD_PROJECT"] = os.environ["PROJECT_ID"]
if "GOOGLE_CLOUD_LOCATION" not in os.environ and "LOCATION" in os.environ:
    os.environ["GOOGLE_CLOUD_LOCATION"] = os.environ["LOCATION"]

async def run_adk_workflow(
    agent: BaseAgent,
    prompt: str,
    app_name: str = "deepdive_research",
    user_id: str = "lab_user",
    initial_state: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    session_service = InMemorySessionService()
    session = await session_service.create_session(
        app_name=app_name,
        user_id=user_id,
        state=initial_state or {},
    )
    runner = Runner(
        agent=agent,
        app_name=app_name,
        session_service=session_service,
    )

    trace: list[str] = []
    t0 = time.monotonic()
    message = types.Content(role="user", parts=[types.Part(text=prompt)])

    async for event in runner.run_async(
        user_id=user_id,
        session_id=session.id,
        new_message=message,
    ):
        elapsed = time.monotonic() - t0
        author = getattr(event, "author", "runner")
        actions = getattr(event, "actions", None)
        delta = getattr(actions, "state_delta", None) if actions else None
        keys = list(delta.keys()) if isinstance(delta, dict) else []
        line = f"[t+{elapsed:6.2f}s] author={author} final={event.is_final_response()} state_keys={keys}"
        trace.append(line)
        print(f"   TRACE {line}")

    refreshed = await session_service.get_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session.id,
    )
    return dict(refreshed.state), trace