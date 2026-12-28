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
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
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

    trace: list[dict[str, Any]] = []
    merged_state: dict[str, Any] = dict(initial_state or {})
    t0 = time.monotonic()
    message = types.Content(role="user", parts=[types.Part(text=prompt)])

    async for event in runner.run_async(
        user_id=user_id,
        session_id=session.id,
        new_message=message,
    ):
        elapsed = time.monotonic() - t0
        author = getattr(event, "author", "runner")
        is_final_fn = getattr(event, "is_final_response", None)
        try:
            is_final = bool(is_final_fn()) if callable(is_final_fn) else False
        except Exception:
            is_final = False
        actions = getattr(event, "actions", None)
        delta = getattr(actions, "state_delta", None) if actions else None
        keys = list(delta.keys()) if isinstance(delta, dict) else []
        if isinstance(delta, dict) and delta:
            merged_state.update(delta)

        content = getattr(event, "content", None)
        parts = getattr(content, "parts", None) if content else None
        event_text = "".join(
            getattr(part, "text", "") for part in (parts or []) if getattr(part, "text", None)
        )

        line = f"[t+{elapsed:6.2f}s] author={author} final={is_final} state_keys={keys}"
        trace.append({
            "elapsed": elapsed,
            "author": author,
            "final": is_final,
            "state_keys": keys,
            "text": event_text,
            "content":event_text,
            "line": line,
        })
        print(f"   TRACE {line}")

    refreshed = await session_service.get_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session.id,
    )
    final_state = dict(refreshed.state) if (refreshed and refreshed.state) else {}
    return {**merged_state, **final_state}, trace