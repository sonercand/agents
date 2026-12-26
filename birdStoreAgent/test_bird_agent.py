import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from toolbox_core import ToolboxSyncClient

from birdStoreAgent.agent import root_agent
from birdStoreAgent.datastore import search_betty_docs

PACKAGE_DIR = Path(__file__).resolve().parent
ENV_FILE = PACKAGE_DIR / ".env"
load_dotenv(ENV_FILE, override=False)


def test_env_and_agent_wiring():
    assert ENV_FILE.exists(), f"Missing env file at {ENV_FILE}"
    assert os.getenv("TOOLBOX_URL"), "TOOLBOX_URL must be set"
    assert root_agent.name == "betty_bird_boutique_agent"
    assert len(root_agent.tools) >= 2


def test_datastore_search_returns_indexed_docs():
    output = search_betty_docs("bird care")
    assert isinstance(output, str)
    assert output.strip()
    assert "No relevant documents found" not in output


def test_datastore_unmatched_query_graceful():
    output = search_betty_docs("international return and refund policy")
    assert isinstance(output, str)
    assert output.strip()


def test_toolbox_pricing_tool_reachable():
    toolbox_url = os.environ["TOOLBOX_URL"].rstrip("/")
    client = ToolboxSyncClient(toolbox_url)
    tool = client.load_tool("get-product-price")
    assert tool is not None


def test_adk_combined_tool_routing():
    async def _run():
        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService
        from google.genai import types

        session_service = InMemorySessionService()
        runner = Runner(
            agent=root_agent,
            app_name="birdStoreAgent",
            session_service=session_service,
        )
        try:
            session = await session_service.create_session(
                app_name="birdStoreAgent",
                user_id="test_user",
            )
            prompt = (
                "Summarize bird care tips from Betty's store documents and look up "
                "pricing for the first featured bird product if available."
            )
            content = types.Content(
                role="user", parts=[types.Part.from_text(text=prompt)]
            )

            called_tools: list[str] = []
            final_chunks: list[str] = []

            async for event in runner.run_async(
                user_id="test_user",
                session_id=session.id,
                new_message=content,
            ):
                for call in event.get_function_calls() or []:
                    called_tools.append(call.name)
                if event.is_final_response() and event.content and event.content.parts:
                    for part in event.content.parts:
                        if part.text:
                            final_chunks.append(part.text)

            assert "search_betty_docs" in called_tools
            assert "".join(final_chunks).strip()
        finally:
            close_fn = getattr(runner, "close", None)
            if callable(close_fn):
                res = close_fn()
                if asyncio.iscoroutine(res):
                    await res

    asyncio.run(_run())