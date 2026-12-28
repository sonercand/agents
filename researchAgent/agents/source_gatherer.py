import json
import importlib.util
from pathlib import Path
from typing import Dict, Any, List
from google.adk.agents import LlmAgent, ParallelAgent, SequentialAgent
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

def _normalize_url(raw_url: Any) -> str:
    url = str(raw_url or "").strip()
    if url.startswith("[") and "](" in url and url.endswith(")"):
        url = url.split("](", 1)[1][:-1].strip()
    return url.strip("<>")

def _parse_json_payload(raw: Any, source_type: str, author: str) -> Dict[str, Any]:
    if isinstance(raw, dict):
        payload = dict(raw)
    elif isinstance(raw, str):
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
        if not cleaned:
            return {
                "source_type": source_type,
                "results": [],
                "total_found": 0,
                "search_time": 0.0,
                "_metadata": {"agent": author, "source": "adk_empty"},
            }
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError:
            return {
                "source_type": source_type,
                "results": [{"title": cleaned[:200], "snippet": cleaned, "relevance": 0.5}],
                "total_found": 1,
                "search_time": 0.0,
                "_metadata": {"agent": author, "source": "adk_text_fallback"},
            }
    else:
        return {
            "source_type": source_type,
            "results": [],
            "total_found": 0,
            "search_time": 0.0,
            "_metadata": {"agent": author, "source": "adk_empty"},
        }

    results = payload.get("results")
    if not isinstance(results, list):
        results = []
    normalized_results = []
    for item in results:
        if isinstance(item, dict):
            cleaned_item = dict(item)
            if "url" in cleaned_item:
                cleaned_item["url"] = _normalize_url(cleaned_item.get("url"))
            normalized_results.append(cleaned_item)
        else:
            normalized_results.append(item)
    results = normalized_results
    
    payload["source_type"] = payload.get("source_type") or source_type
    payload["results"] = results
    payload.setdefault("total_found", len(results))
    payload.setdefault("search_time", 0.0)
    payload["_metadata"] = {"agent": author, "source_type": source_type, "execution": "adk_runner"}
    return payload


def _extract_branch_outputs(
    runner_state: Dict[str, Any],
    runner_trace: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    branch_specs = [
        ("branch_web", "web_search", "web"),
        ("branch_arxiv", "arxiv_search", "arxiv"),
        ("branch_scholar", "scholar_search", "scholar"),
    ]
    trace_by_author: Dict[str, str] = {}
    for entry in runner_trace or []:
        if not isinstance(entry, dict):
            continue
        author = entry.get("author")
        text = entry.get("text") or entry.get("content") or ""
        if author and text:
            trace_by_author[author] = text

    branches: List[Dict[str, Any]] = []
    for state_key, author, source_type in branch_specs:
        raw_val = runner_state.get(state_key)
        if raw_val is None:
            raw_val = trace_by_author.get(author, "")
        branches.append(_parse_json_payload(raw_val, source_type=source_type, author=author))
    return branches


def _aggregate_adk_branches(
    branches: List[Dict[str, Any]],
    runner_state: Dict[str, Any],
) -> Dict[str, Any]:
    raw_agg = runner_state.get("aggregated_sources")
    if isinstance(raw_agg, str):
        parsed_agg = _parse_json_payload(raw_agg, source_type="aggregated", author="source_aggregator")
        if parsed_agg.get("top_sources"):
            parsed_agg["_metadata"] = {"agent": "source_aggregator", "execution": "adk_state"}
            return parsed_agg
    elif isinstance(raw_agg, dict) and raw_agg.get("top_sources"):
        return {**raw_agg, "_metadata": {"agent": "source_aggregator", "execution": "adk_state"}}

    combined: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    counts = {"web": 0, "arxiv": 0, "scholar": 0}
    total_sources = 0

    for branch in branches:
        b_type = branch.get("source_type", "web")
        results = branch.get("results") or []
        total_sources += int(branch.get("total_found") or len(results))
        for item in results:
            if not isinstance(item, dict):
                continue
            url = (item.get("url") or "").strip()
            title = (item.get("title") or "").strip()
            dedup_key = url or title.lower()
            if dedup_key and dedup_key in seen_urls:
                continue
            if dedup_key:
                seen_urls.add(dedup_key)
            if b_type in counts:
                counts[b_type] += 1
            combined.append({
                "title": title or "Untitled Source",
                "type": b_type,
                "url": url,
                "relevance_score": float(item.get("relevance", 0.5) or 0.5),
                "snippet": item.get("snippet") or item.get("abstract") or "",
            })

    combined.sort(key=lambda x: x["relevance_score"], reverse=True)
    top_sources = combined[:15]

    return {
        "total_sources": total_sources,
        "unique_sources": len(combined),
        "top_sources": top_sources,
        "sources_by_type": counts,
        "aggregation_summary": (
            f"Aggregated {len(combined)} unique ADK branch sources "
            f"(web={counts['web']}, arxiv={counts['arxiv']}, scholar={counts['scholar']})."
        ),
        "_metadata": {
            "agent": "source_aggregator",
            "execution": "adk_branch_state_consumer",
            "input_branches": len(branches),
        },
    }


class WebSearchAgent(LlmAgent):
    """ADK LlmAgent for web search results."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        instruction = """You are a web search specialist that finds relevant online sources.

Generate 5-10 realistic web search results with:
- Diverse source types (blogs, documentation, news, tutorials, forums)
- Authentic-looking titles and URLs
- Relevant 2-3 sentence snippets
- Relevance scores (0-1)

Output format (JSON):
{
  "source_type": "web",
  "results": [
    {
      "title": "Descriptive article title",
      "url": "https://example.com/realistic-url",
      "snippet": "2-3 sentence preview that's relevant to the query",
      "relevance": 0.95,
      "source": "website name"
    }
  ],
  "total_found": 10,
  "search_time": 0.5
}"""
        super().__init__(
            name="web_search",
            model=model,
            instruction=instruction,
            output_key="branch_web",
            generate_content_config=GenerateContentConfig(
                temperature=0.8,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )


class ArxivSearchAgent(LlmAgent):
    """ADK LlmAgent for arXiv academic paper search."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        instruction = """You are an arXiv academic paper search specialist.

Generate 5-8 realistic arXiv papers with:
- Academic paper titles
- Realistic author names
- arXiv URLs ("https://arxiv.org/abs/YYMM.NNNNN")
- 3-5 sentence abstracts
- Publication dates (recent, within last 2-3 years)

Output format (JSON):
{
  "source_type": "arxiv",
  "results": [
    {
      "title": "Academic Paper Title: Subtitle",
      "authors": ["FirstName LastName", "FirstName LastName"],
      "url": "https://arxiv.org/abs/2401.12345",
      "abstract": "3-5 sentence academic abstract describing the research",
      "published": "2024-01-15",
      "relevance": 0.92
    }
  ],
  "total_found": 8,
  "search_time": 0.3
}"""
        super().__init__(
            name="arxiv_search",
            model=model,
            instruction=instruction,
            output_key="branch_arxiv",
            generate_content_config=GenerateContentConfig(
                temperature=0.8,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )


class ScholarSearchAgent(LlmAgent):
    """ADK LlmAgent for Google Scholar academic search."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        instruction = """You are a Google Scholar search specialist.

Generate 5-8 realistic academic publications with:
- Academic titles (papers, theses, books)
- Author lists
- Publication venues (journals, conferences)
- Years and citation counts
- Brief descriptions

Output format (JSON):
{
  "source_type": "scholar",
  "results": [
    {
      "title": "Academic Publication Title",
      "authors": ["Author1", "Author2", "Author3"],
      "venue": "Journal of Computer Science / Conference Name",
      "year": 2024,
      "url": "https://scholar.google.com/citations?id=example",
      "snippet": "2-3 sentence description of the work",
      "citations": 45,
      "relevance": 0.88
    }
  ],
  "total_found": 8,
  "search_time": 0.4
}"""
        super().__init__(
            name="scholar_search",
            model=model,
            instruction=instruction,
            output_key="branch_scholar",
            generate_content_config=GenerateContentConfig(
                temperature=0.8,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )


class SourceAggregatorAgent(LlmAgent):
    """Aggregates and ranks sources from ADK branch session state."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        instruction = """You are a source aggregation specialist.

Read the three search branch outputs from session state:
- Web branch: {branch_web?}
- arXiv branch: {branch_arxiv?}
- Scholar branch: {branch_scholar?}

Your role:
1. Combine search results from all three branches
2. Remove duplicates
3. Rank by relevance
4. Provide summary statistics

Output format (JSON):
{
  "total_sources": 30,
  "unique_sources": 25,
  "top_sources": [
    {
      "title": "Source title",
      "type": "web/arxiv/scholar",
      "url": "https://...",
      "relevance_score": 0.95,
      "snippet": "Brief description"
    }
  ],
  "sources_by_type": {
    "web": 10,
    "arxiv": 8,
    "scholar": 7
  },
  "aggregation_summary": "Brief summary of source quality and diversity"
}

Select the top 10-15 most relevant sources."""
        super().__init__(
            name="source_aggregator",
            model=model,
            instruction=instruction,
            output_key="aggregated_sources",
            generate_content_config=GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )


def create_source_gathering_workflow(model: str = "gemini-3.8-flash") -> SequentialAgent:
    """Creates a SequentialAgent with ParallelAgent for source gathering."""
    web_search = WebSearchAgent(model=model)
    arxiv_search = ArxivSearchAgent(model=model)
    scholar_search = ScholarSearchAgent(model=model)
    aggregator = SourceAggregatorAgent(model=model)

    parallel_searches = ParallelAgent(
        name="parallel_source_searches",
        sub_agents=[web_search, arxiv_search, scholar_search],
    )

    return SequentialAgent(
        name="source_gathering_workflow",
        sub_agents=[parallel_searches, aggregator],
    )


async def execute_source_gathering(
    client: genai.Client,
    query: str,
    model: str = "gemini-3.8-flash",
) -> Dict[str, Any]:
    """Execute parallel source gathering and aggregation strictly through ADK Runner."""
    print(f"\n Source Gathering: {query[:60]}...")
    print("   Pattern: ADK ParallelAgent + SequentialAgent")

    workflow = create_source_gathering_workflow(model=model)
    parallel_stage = workflow.sub_agents[0]
    aggregator = workflow.sub_agents[1]

    print(f"   Created SequentialAgent: {workflow.name}")
    print(f"   Type: {type(workflow).__name__}")
    print(f"   Sub-agents: {len(workflow.sub_agents)}")
    print(f"   Stage 1 (ParallelAgent): {parallel_stage.name}")
    print(f"      → Type: {type(parallel_stage).__name__}")
    print(f"      → Sub-agents: {len(parallel_stage.sub_agents)} parallel searches")
    print(f"   Stage 2 (Aggregator): {aggregator.name}")

    initial_state = {
        "query": query,
        "branch_web": None,
        "branch_arxiv": None,
        "branch_scholar": None,
        "aggregated_sources": None,
    }

    runner_state, runner_trace = await run_adk_workflow(
        agent=workflow,
        prompt=f"Search query: {query}",
        app_name="deepdive_research",
        user_id="lab_user",
        initial_state=initial_state,
    )
    merged_state = {**initial_state, **(runner_state if isinstance(runner_state, dict) else {})}

    branch_results = _extract_branch_outputs(merged_state, runner_trace)
    print("\n   Stage 2: Aggregator (fan-in)")
    print(f"      → {aggregator.name} consuming ADK branch outputs...")

    aggregated = _aggregate_adk_branches(branch_results, merged_state)

    print(f"      ✓ Total: {aggregated.get('total_sources', 0)} sources")
    print(f"      ✓ Unique: {aggregated.get('unique_sources', 0)} sources")
    print(f"      ✓ Top sources: {len(aggregated.get('top_sources', []))}")
    print("   ✅ Workflow execution completed")

    return {
        "query": query,
        "raw_searches": branch_results,
        "branch_state": {
            "branch_web": branch_results[0],
            "branch_arxiv": branch_results[1],
            "branch_scholar": branch_results[2],
        },
        "aggregated_sources": aggregated,
        "session_state": merged_state,
        "runner_state": runner_state,
        "runner_trace": runner_trace,
        "workflow": workflow,
        "parallel_agent": parallel_stage,
        "pattern": "ADK ParallelAgent + SequentialAgent",
        "execution_mode": "adk_runner_state_driven",
    }