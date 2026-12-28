import json
import importlib.util
from pathlib import Path
from typing import Dict, Any, List
from google.adk.agents import LlmAgent, LoopAgent
from google import genai
from google.genai.types import GenerateContentConfig

try:
    from adk_runtime import run_adk_workflow
except ImportError:
    try:
        from researchAgent.adk_runtime import run_adk_workflow
    except ImportError:
        _runtime_path = Path(__file__).resolve().parent.parent / "adk_runtime.py"
        _spec = importlib.util.spec_from_file_location("adk_runtime", _runtime_path)
        _mod = importlib.util.module_from_spec(_spec)
        assert _spec and _spec.loader
        _spec.loader.exec_module(_mod)
        run_adk_workflow = _mod.run_adk_workflow


def _parse_state_payload(raw: Any, fallback_key: str) -> Dict[str, Any]:
    """Normalize an ADK session-state or trace output into a dictionary."""
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
        if not cleaned:
            return {}
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {fallback_key: parsed}
        except json.JSONDecodeError:
            return {fallback_key: cleaned}
    return {}


class ResearcherAgent(LlmAgent):
    """Generator agent: Drafts and refines research answers via ADK session state."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        instruction = """You are a research assistant that answers questions accurately and thoroughly.

Session state context (if present):
- Current draft: {draft?}
- Latest critic feedback: {critique?}

Your role:
1. Answer the research question clearly and comprehensively
2. If critic feedback is present, improve the previous draft addressing all weaknesses
3. Cite reasoning and provide evidence grounded in the gathered sources
4. Include 3-5 key points with supporting details
5. Mention relevant sources or areas of research

Output format (JSON):
{
  "answer": "Your comprehensive answer here with evidence and reasoning",
  "key_points": ["point1 with evidence", "point2 with evidence", "point3 with evidence"],
  "sources_mentioned": ["source1", "source2", "source3"],
  "confidence": "high/medium/low",
  "iteration_notes": "What you improved this iteration (if applicable)"
}"""

        super().__init__(
            name="researcher",
            model=model,
            instruction=instruction,
            output_key="draft",
            generate_content_config=GenerateContentConfig(
                temperature=0.7,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )


class ResearchCriticAgent(LlmAgent):
    """Validator agent: Evaluates draft quality via ADK session state."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        instruction = """You are a research quality critic that evaluates answers.

Session state context:
- Draft under review: {draft?}
- Previous critique: {critique?}

Your role:
1. Evaluate the draft for accuracy, completeness, and clarity
2. Assign a quality level: excellent, good, needs_improvement, or poor
3. Provide specific, actionable feedback for improvement
4. Decide if the answer is good enough to stop, or needs another iteration
5. Calculate a quality score (0-1) based on your assessment

Quality criteria:
- Excellent (0.90-1.00): Thorough, accurate, well-structured, comprehensive evidence
- Good (0.80-0.89): Accurate and complete, all key points covered
- Needs Improvement (0.50-0.79): Missing key points, needs more evidence or clarity
- Poor (0.00-0.49): Incomplete, unclear, or potentially inaccurate

Output format (JSON):
{
  "quality": "excellent/good/needs_improvement/poor",
  "quality_score": 0.85,
  "feedback": "Specific feedback for improvement",
  "strengths": ["strength1", "strength2"],
  "weaknesses": ["weakness1", "weakness2"],
  "should_stop": true/false,
  "reasoning": "Why to stop or continue"
}

Set should_stop=true ONLY if quality_score >= 0.80.
Otherwise set should_stop=false to trigger another iteration."""

        super().__init__(
            name="critic",
            model=model,
            instruction=instruction,
            output_key="critique",
            generate_content_config=GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )


def create_research_loop_agent(
    model: str = "gemini-3.8-flash",
    max_iterations: int = 3,
) -> LoopAgent:
    """Create an ADK LoopAgent for iterative research refinement."""
    researcher = ResearcherAgent(model=model)
    critic = ResearchCriticAgent(model=model)

    return LoopAgent(
        name="research_refinement_loop",
        sub_agents=[researcher, critic],
        max_iterations=max_iterations,
    )


async def execute_research_loop(
    client: genai.Client,
    query: str,
    max_iterations: int = 3,
    model: str = "gemini-3.8-flash",
    gathered_sources: Dict[str, Any] = None,
    min_cycles: int = 2,
) -> Dict[str, Any]:
    """Execute iterative research refinement strictly via ADK LoopAgent + Runner state/trace."""
    print(f"\n Research Loop: {query[:60]}...")
    print(f"   Max Iterations: {max_iterations}")

    loop_agent = create_research_loop_agent(model=model, max_iterations=max_iterations)

    print(f"   Created LoopAgent: {loop_agent.name}")
    print(f"   Type: {type(loop_agent).__name__}")
    print(f"   Sub-agents: {len(loop_agent.sub_agents)} (researcher + critic)")

    top_sources: List[Any] = []
    if isinstance(gathered_sources, dict):
        top_sources = (
            gathered_sources.get("top_sources")
            or (gathered_sources.get("aggregated_sources") or {}).get("top_sources")
            or []
        )
    sources_summary = json.dumps(top_sources[:8], indent=2) if top_sources else "[]"

    session_state: Dict[str, Any] = {
        "query": query,
        "has_gathered_sources": bool(top_sources),
        "gathered_sources_summary": sources_summary,
        "draft": None,
        "critique": None,
        "cycle": 0,
    }

    runner_state, runner_trace = await run_adk_workflow(
        agent=loop_agent,
        prompt=(
            f"Research question: {query}\n"
            f"Gathered sources count: {len(top_sources)}\n"
            f"Gathered sources summary:\n{sources_summary}"
        ),
        app_name="deepdive_research",
        user_id="lab_user",
        initial_state=session_state,
    )
    merged_state: Dict[str, Any] = {
        **session_state,
        **(runner_state if isinstance(runner_state, dict) else {}),
    }

    draft_events: List[Dict[str, Any]] = []
    critic_events: List[Dict[str, Any]] = []
    for entry in (runner_trace or []):
        if not isinstance(entry, dict):
            continue
        author = entry.get("author")
        raw_text = entry.get("text") or entry.get("content") or ""
        parsed = _parse_state_payload(raw_text, fallback_key="answer" if author == "researcher" else "feedback")
        if author == "researcher" and parsed:
            draft_events.append(parsed)
        elif author == "critic" and parsed:
            critic_events.append(parsed)

    state_draft = _parse_state_payload(merged_state.get("draft"), fallback_key="answer")
    state_critique = _parse_state_payload(merged_state.get("critique"), fallback_key="feedback")

    iteration_history: List[Dict[str, Any]] = list(merged_state.get("iteration_history") or [])
    feedback_history: List[Dict[str, Any]] = list(merged_state.get("feedback_history") or [])

    if not iteration_history:
        cycles = max(len(draft_events), len(critic_events))
        for idx in range(cycles):
            draft = draft_events[idx] if idx < len(draft_events) else {}
            critique = critic_events[idx] if idx < len(critic_events) else {}
            score = float(critique.get("quality_score", critique.get("score", 0.0)) or 0.0)
            feedback = critique.get("feedback", "")
            iteration_history.append({
                "iteration": idx + 1,
                "answer": draft,
                "evaluation": critique,
                "quality_score": score,
                "should_stop": bool(critique.get("should_stop", False)),
            })
            if feedback:
                feedback_history.append({
                    "iteration": idx + 1,
                    "score": score,
                    "feedback": feedback,
                })

    scored_cycles = sum(
        1
        for item in iteration_history
        if (
            isinstance(item.get("evaluation"), dict)
            and any(k in item["evaluation"] for k in ("quality_score", "score", "overall_score"))
        )
        or item.get("quality_score") is not None
    )

    for item in iteration_history:
        print(
            f"      Cycle {item['iteration']}: quality_score={item['quality_score']:.2f}, "
            f"should_stop={item['should_stop']}"
        )

    final_answer: Dict[str, Any] = (
        state_draft
        or _parse_state_payload(merged_state.get("current_draft"), fallback_key="answer")
        or (draft_events[-1] if draft_events else {})
        or (iteration_history[-1].get("answer", {}) if iteration_history else {})
    )

    iterations_run = int(
        merged_state.get("cycle")
        or merged_state.get("current_iteration")
        or len(iteration_history)
    )

    latest_critique_score = state_critique.get("quality_score")
    quality_score = float(
        latest_critique_score
        if latest_critique_score is not None
        else (
            merged_state.get("latest_score")
            if merged_state.get("latest_score") is not None
            else (iteration_history[-1]["quality_score"] if iteration_history else 0.0)
        )
    )

    if not final_answer:
        print("\n   Max iterations reached - No draft captured from ADK session/trace")

    evidence: Dict[str, Any] = {
        "source_count": len(top_sources),
        "draft_events_count": len(draft_events),
        "critic_events_count": len(critic_events),
        "latest_critique": state_critique or (critic_events[-1] if critic_events else {}),
        "state_keys_present": sorted(merged_state.keys()),
    }

    print(f"   LoopAgent execution completed ({iterations_run} iterations)")

    return {
        "query": query,
        "final_answer": final_answer,
        "quality_score": quality_score,
        "final_quality_score": quality_score,
        "iterations_run": iterations_run,
        "scored_cycles": scored_cycles,
        "iteration_history": iteration_history,
        "feedback_history": feedback_history,
        "evidence": evidence,
        "session_state": merged_state,
        "runner_state": runner_state,
        "runner_trace": runner_trace,
        "loop_agent": loop_agent,
        "pattern": "ADK LoopAgent",
        "execution_mode": "adk_runner_state_driven",
    }