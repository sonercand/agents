import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from agents.orchestrator import execute_research_workflow, generate_research_report


def _json_response(payload: dict) -> SimpleNamespace:
    return SimpleNamespace(text=json.dumps(payload))


@pytest.mark.asyncio
async def test_execute_research_workflow_7_stages_and_adk_state_handoffs():
    query = "How do ADK ParallelAgent and LoopAgent coordinate state handoffs?"
    model = "gemini-3.8-flash"

    fake_client = MagicMock()
    # Stage 1 runs DomainClassifierAgent.classify twice (initial + repeatability check),
    # then Stages 4, 5, 6 each make one client.models.generate_content call.
    fake_client.models.generate_content.side_effect = [
        _json_response({
            "domain": "computer_science",
            "confidence": 0.96,
            "complexity": "high",
            "reasoning": "Multi-agent orchestration architecture",
            "recommended_sources": ["web", "arxiv", "scholar"],
            "keywords": ["adk", "parallel_agent", "loop_agent"],
        }),
        _json_response({
            "domain": "computer_science",
            "confidence": 0.95,
            "complexity": "high",
            "reasoning": "Multi-agent orchestration architecture",
            "recommended_sources": ["web", "arxiv", "scholar"],
            "keywords": ["adk", "parallel_agent", "loop_agent"],
        }),
        _json_response({
            "verified_claims": ["ParallelAgent fans out branch state keys"],
            "questionable_claims": [],
            "credibility_score": 0.91,
            "verification_notes": "Aligned with ADK state and trace.",
            "sources_checked": ["https://arxiv.org/abs/2401.12345"],
            "recommendations": ["Include trace latency metrics"],
        }),
        _json_response({
            "synthesis": "ADK handoffs rely on output_key bindings persisted in session state.",
            "key_insights": ["State-driven fan-in avoids thread races"],
            "themes": ["Deterministic State", "Iterative Refinement"],
            "recommendations": ["Assert runner_trace non-empty in CI"],
            "coherence_score": 0.93,
            "executive_summary": "State-driven ADK agents pass evidence cleanly across all 7 stages.",
        }),
        _json_response({
            "citations": [
                {
                    "source_title": "ADK State Patterns",
                    "citation_apa": "Doe, J. (2025). ADK State Patterns.",
                    "citation_mla": "Doe, J. ADK State Patterns. 2025.",
                    "citation_number": 1,
                }
            ],
            "bibliography": "Doe, J. (2025). ADK State Patterns.",
            "total_citations": 1,
            "citation_style": "APA",
        }),
    ]

    source_runner_state = {
        "query": query,
        "branch_web": json.dumps({
            "source_type": "web",
            "results": [{"title": "ADK Docs", "url": "https://example.com/adk", "relevance": 0.9}],
            "total_found": 1,
        }),
        "branch_arxiv": json.dumps({
            "source_type": "arxiv",
            "results": [{"title": "Agent Loops", "url": "https://arxiv.org/abs/2401.12345", "relevance": 0.92}],
            "total_found": 1,
        }),
        "branch_scholar": json.dumps({
            "source_type": "scholar",
            "results": [{"title": "Multi-Agent Systems", "url": "https://scholar.example.com/1", "relevance": 0.88}],
            "total_found": 1,
        }),
        "aggregated_sources": {
            "total_sources": 3,
            "unique_sources": 3,
            "top_sources": [
                {
                    "title": "Agent Loops",
                    "type": "arxiv",
                    "url": "https://arxiv.org/abs/2401.12345",
                    "relevance_score": 0.92,
                    "snippet": "Iterative refinement study.",
                }
            ],
            "sources_by_type": {"web": 1, "arxiv": 1, "scholar": 1},
            "aggregation_summary": "3 unique sources aggregated.",
        },
    }
    source_runner_trace = [
        {"author": "web_search", "text": source_runner_state["branch_web"]},
        {"author": "arxiv_search", "text": source_runner_state["branch_arxiv"]},
        {"author": "scholar_search", "text": source_runner_state["branch_scholar"]},
    ]

    research_runner_state = {
        "query": query,
        "cycle": 2,
        "draft": json.dumps({
            "answer": "Refined answer grounded in ADK state.",
            "key_points": ["output_key writes to session state"],
            "sources_mentioned": ["https://arxiv.org/abs/2401.12345"],
            "confidence": "high",
            "iteration_notes": "Incorporated critic feedback.",
        }),
        "critique": json.dumps({
            "quality": "excellent",
            "quality_score": 0.92,
            "feedback": "Strong grounding.",
            "strengths": ["Clear state flow"],
            "weaknesses": [],
            "should_stop": True,
            "reasoning": "Meets threshold.",
        }),
    }
    research_runner_trace = [
        {"author": "researcher", "text": research_runner_state["draft"]},
        {"author": "critic", "text": research_runner_state["critique"]},
    ]

    async def fake_run_adk_workflow(agent, prompt, app_name, user_id, initial_state):
        agent_name = getattr(agent, "name", "")
        if agent_name == "source_gathering_workflow":
            return source_runner_state, source_runner_trace
        if agent_name == "research_refinement_loop":
            return research_runner_state, research_runner_trace
        raise AssertionError(f"Unexpected ADK workflow agent: {agent_name}")

    with (
        patch("agents.source_gatherer.run_adk_workflow", new=AsyncMock(side_effect=fake_run_adk_workflow)),
        patch("agents.researcher.run_adk_workflow", new=AsyncMock(side_effect=fake_run_adk_workflow)),
    ):
        results = await execute_research_workflow(
            client=fake_client,
            query=query,
            max_iterations=2,
            model=model,
        )

    # 1. Stage completeness gate
    expected_stages = [
        "stage_1_classification",
        "stage_2_sources",
        "stage_3_research",
        "stage_4_fact_check",
        "stage_5_synthesis",
        "stage_6_citations",
        "stage_7_performance",
    ]
    assert results["total_stages"] == 7
    assert results["completed_stages"] == expected_stages
    for stage_key in expected_stages:
        assert results[stage_key] is not None

    # 2. Stage 2 ADK state handoffs
    stage_2 = results["stage_2_sources"]
    assert stage_2["runner_trace"]
    for key in ("branch_web", "branch_arxiv", "branch_scholar", "aggregated_sources"):
        assert stage_2["session_state"].get(key)
    assert stage_2["aggregated_sources"]["unique_sources"] == 3

    # 3. Stage 3 ADK LoopAgent state handoffs
    stage_3 = results["stage_3_research"]
    assert stage_3["runner_trace"]
    assert stage_3["session_state"].get("draft")
    assert stage_3["session_state"].get("critique")
    assert stage_3["final_answer"]["confidence"] == "high"
    assert stage_3["quality_score"] == pytest.approx(0.92)
    assert stage_3["evidence"]["source_count"] == 1

    # 4. Orchestrator evidence handoff & report rendering
    assert results["stage_evidence"]["source_branch_state"]
    assert results["stage_evidence"]["research_evidence"]["latest_critique"]["quality_score"] == pytest.approx(0.92)

    # Verify refinement evidence was actually sent into FactCheckAgent and SynthesisAgent
    prompts = [
        call.kwargs["contents"]
        for call in fake_client.models.generate_content.call_args_list
    ]
    fact_check_prompt = prompts[2]
    synthesis_prompt = prompts[3]
    assert "Refinement evidence:" in fact_check_prompt
    assert "Refinement evidence:" in synthesis_prompt

    report = generate_research_report(results)
    assert f"# Research Report: {query}" in report
    assert "Sources Consulted:** 3" in report
    assert "Doe, J. (2025). ADK State Patterns." in report