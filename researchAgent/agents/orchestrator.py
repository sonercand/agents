import time
from typing import Dict, Any
from google import genai
from agents.researcher import execute_research_loop
from agents.source_gatherer import execute_source_gathering
from agents.other_agents import (
    DomainClassifierAgent,
    FactCheckAgent,
    SynthesisAgent,
    CitationAgent,
)
from agents.evaluator import PerformanceEvaluator


def _extract_aggregated_sources(sources: Dict[str, Any]) -> Dict[str, Any]:
    """Return the authoritative aggregated source dictionary from stage 2."""
    if not isinstance(sources, dict):
        return {}
    agg = sources.get("aggregated_sources")
    if isinstance(agg, dict) and agg:
        return agg
    return {
        "total_sources": 0,
        "unique_sources": 0,
        "top_sources": [],
        "sources_by_type": {"web": 0, "arxiv": 0, "scholar": 0},
        "aggregation_summary": "",
    }


async def execute_research_workflow(
    client: genai.Client,
    query: str,
    max_iterations: int = 3,
    model: str = "gemini-3.8-flash",
) -> Dict[str, Any]:
    """
    Execute the complete 7-stage DeepDive research workflow using ADK state outputs.

    Stages:
    1. Domain Classification
    2. Parallel Source Gathering & Aggregation (ADK ParallelAgent + SequentialAgent)
    3. Iterative Research Refinement (ADK LoopAgent + output_key state)
    4. Fact Checking (LlmAgent)
    5. Synthesis (LlmAgent)
    6. Citation Generation (LlmAgent)
    7. Performance Evaluation
    """
    print("\n" + "=" * 80)
    print("AI RESEARCH ASSISTANT - EXECUTION")
    print("=" * 80)
    print(f"\n Research Query: {query}")
    print("   Pattern: SequentialAgent")
    print("   Execution: ADK Runner state-driven workflow")
    print(f"   Model: {model}")

    start_time = time.time()

    workflow_results: Dict[str, Any] = {
        "query": query,
        "model": model,
        "pattern": "SequentialAgent",
        "execution_mode": "adk_runner_state_driven",
    }

    # ========================================================================
    # STAGE 1: Domain Classification
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 1: Domain Classification")
    print("-" * 80)
    domain_classifier = DomainClassifierAgent(model=model)
    classification = domain_classifier.classify(client=client, query=query)
    repeat_classification = domain_classifier.classify(client=client, query=query)
    initial_domain = classification.get("domain", "unknown")
    initial_confidence = float(classification.get("confidence", 0.0) or 0.0)
    repeated_domain = repeat_classification.get("domain", "unknown")
    repeated_confidence = float(repeat_classification.get("confidence", 0.0) or 0.0)

    router_consistent = (
        initial_domain == repeated_domain
        and classification.get("complexity") == repeat_classification.get("complexity")
    )

    print(f"   ✓ Domain: {initial_domain}")
    print(f"   ✓ Confidence: {initial_confidence:.2f}")
    print(f"   ✓ Complexity: {classification.get('complexity', 'unknown')}")
    print(f"   ✓ Recommended sources: {', '.join(classification.get('recommended_sources', []))}")
    print(
        f"   ✓ Repeatability Check: domain={repeated_domain}, "
        f"confidence={initial_confidence:.2f} -> {repeated_confidence:.2f}, "
        f"consistent={router_consistent}"
    )

    classification["_repeatability"] = {
        "initial_domain": initial_domain,
        "initial_confidence": initial_confidence,
        "repeated_domain": repeated_domain,
        "repeated_confidence": repeated_confidence,
        "repeated_complexity": repeat_classification.get("complexity"),
        "consistent": router_consistent,
    }
    workflow_results["stage_1_classification"] = classification

    # ========================================================================
    # STAGE 2: Source Gathering (ADK ParallelAgent + SequentialAgent)
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 2: Source Gathering")
    print("-" * 80)

    sources = await execute_source_gathering(client=client, query=query, model=model)
    aggregated_sources = _extract_aggregated_sources(sources)
    workflow_results["stage_2_sources"] = sources

    # ========================================================================
    # STAGE 3: Research Refinement (ADK LoopAgent + state)
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 3: Research Refinement")
    print("-" * 80)

    research = await execute_research_loop(
        client=client,
        query=query,
        max_iterations=max_iterations,
        model=model,
        gathered_sources=aggregated_sources,
    )
    final_answer = research.get("final_answer") or {}
    refinement_evidence = research.get("evidence") or {}
    workflow_results["stage_3_research"] = research

    # ========================================================================
    # STAGE 4: Fact Checking (LlmAgent)
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 4: Fact Checking (LlmAgent)")
    print("-" * 80)

    fact_checker = FactCheckAgent(model=model)
    fact_check = fact_checker.check(
        client=client,
        answer=final_answer,
        sources=aggregated_sources,
        evidence=refinement_evidence,
    )

    print(f"   ✓ Credibility Score: {fact_check.get('credibility_score', 0):.2f}")
    print(f"   ✓ Verified Claims: {len(fact_check.get('verified_claims', []))}")
    print(f"   ✓ Questionable Claims: {len(fact_check.get('questionable_claims', []))}")

    workflow_results["stage_4_fact_check"] = fact_check

    # ========================================================================
    # STAGE 5: Synthesis (LlmAgent)
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 5: Synthesis (LlmAgent)")
    print("-" * 80)

    synthesizer = SynthesisAgent(model=model)
    synthesis = synthesizer.synthesize(
        client=client,
        query=query,
        answer=final_answer,
        fact_check=fact_check,
        sources=aggregated_sources,
        evidence=refinement_evidence,
    )

    print("   ✓ Synthesis completed")
    print(f"   ✓ Key Insights: {len(synthesis.get('key_insights', []))}")
    print(f"   ✓ Themes: {len(synthesis.get('themes', []))}")
    print(f"   ✓ Coherence Score: {synthesis.get('coherence_score', 0):.2f}")

    workflow_results["stage_5_synthesis"] = synthesis

    # ========================================================================
    # STAGE 6: Citation Generation (LlmAgent)
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 6: Citation Generation (LlmAgent)")
    print("-" * 80)

    citation_formatter = CitationAgent(model=model)
    citations = citation_formatter.format_citations(
        client=client,
        sources=aggregated_sources,
    )

    print("   ✓ Citations formatted")
    print(f"   ✓ Total Citations: {citations.get('total_citations', 0)}")
    print(f"   ✓ Style: {citations.get('citation_style', 'APA')}")

    workflow_results["stage_6_citations"] = citations

    # ========================================================================
    # WORKFLOW SUMMARY (STAGES 1-6)
    # ========================================================================
    print("\n" + "=" * 80)
    print("STAGES 1-6 COMPLETED")
    print("=" * 80)
    print("\n. Stages 1-6 completed; Stage 7 performance evaluation follows")
    print("\n. Results Summary:")
    print(f"   • Query: {query}")
    print(f"   • Domain: {classification.get('domain', 'unknown')}")
    print(f"   • Sources Found: {aggregated_sources.get('total_sources', 0)}")
    print(f"   • Research Iterations: {research.get('iterations_run', 0)}")
    print(f"   • Credibility Score: {fact_check.get('credibility_score', 0):.2f}")
    print(f"   • Citations: {citations.get('total_citations', 0)}")

    # ========================================================================
    # STAGE 7: Performance Evaluation
    # ========================================================================
    print("\n" + "-" * 80)
    print("STAGE 7: Performance Evaluation")
    print("-" * 80)

    execution_time = time.time() - start_time
    evaluator = PerformanceEvaluator()
    quality_score = (
        research.get("quality_score")
        or research.get("final_quality_score")
        or fact_check.get("credibility_score")
        or 0.0
    )
    evaluator.evaluate_query_result(
        result={
            "quality_score": quality_score,
            "sources_found": aggregated_sources.get("total_sources", 0),
            "iterations": research.get("iterations_run", 1),
            "fact_checks": len(fact_check.get("verified_claims", [])),
            "citations_count": citations.get("total_citations", 0),
        },
        processing_time=execution_time,
    )
    performance_summary = evaluator.analyze_performance()

    if execution_time and evaluator and performance_summary:
        print(f"   ✓ Execution Time: {execution_time:.2f}s")
        print(f"   ✓ Performance Score: {performance_summary['performance_score']:.2f}")
        print(f"   ✓ Health Status: {performance_summary['health_status']}")
        print(f"   ✓ Queries Processed: {evaluator.metrics.queries_processed}")

        if performance_summary.get("bottlenecks"):
            print("   ⚠️  Bottlenecks Identified:")
            for bottleneck in performance_summary["bottlenecks"]:
                print(f"      • {bottleneck}")

        workflow_results["stage_7_performance"] = {
            "execution_time": execution_time,
            "performance_summary": performance_summary,
            "evaluator": evaluator,
        }
    else:
        print("   ⚠️  Performance evaluation not implemented")
        workflow_results["stage_7_performance"] = None

    completed_stages = sorted(
        key for key, value in workflow_results.items()
        if key.startswith("stage_") and value is not None
    )
    total_stages = len(completed_stages)
    workflow_results["total_stages"] = total_stages
    workflow_results["completed_stages"] = completed_stages
    workflow_results["stage_evidence"] = {
        "source_branch_state": sources.get("branch_state", {}),
        "research_evidence": refinement_evidence,
        "iteration_history": research.get("iteration_history", []),
    }

    print(f"   ✓ Total Stages Completed: {total_stages}")
    if total_stages == 7:
        print("\n" + "=" * 80)
        print("WORKFLOW COMPLETED - ALL 7 STAGES EXECUTED SUCCESSFULLY")
        print("=" * 80)

    return workflow_results


def generate_research_report(workflow_results: Dict[str, Any]) -> str:
    """Generate formatted research report from ADK-backed workflow results."""
    query = workflow_results["query"]
    classification = workflow_results["stage_1_classification"]
    sources = workflow_results["stage_2_sources"]
    aggregated_sources = _extract_aggregated_sources(sources)
    research = workflow_results["stage_3_research"]
    final_answer = research.get("final_answer") or {}
    fact_check = workflow_results["stage_4_fact_check"]
    synthesis = workflow_results["stage_5_synthesis"]
    citations = workflow_results["stage_6_citations"]

    report = f"""
# Research Report: {query}

## Executive Summary
{synthesis.get('executive_summary', 'No summary available')}

**Domain:** {classification.get('domain', 'Unknown')}
**Credibility Score:** {fact_check.get('credibility_score', 0):.2f}/1.00
**Sources Consulted:** {aggregated_sources.get('total_sources', 0)}
**Research Iterations:** {research.get('iterations_run', 0)}

---

## Research Findings

{synthesis.get('synthesis', final_answer.get('answer', 'No findings available'))}

---

## Key Insights

{chr(10).join(f"{i+1}. {insight}" for i, insight in enumerate(synthesis.get('key_insights', [])))}

---

## Major Themes

{chr(10).join(f"- {theme}" for theme in synthesis.get('themes', []))}

---

## Recommendations

{chr(10).join(f"{i+1}. {rec}" for i, rec in enumerate(synthesis.get('recommendations', [])))}

---

## Quality Assessment

**Research Quality Score:** {final_answer.get('confidence', 'unknown')}
**Credibility Score:** {fact_check.get('credibility_score', 0):.2f}/1.00
**Coherence Score:** {synthesis.get('coherence_score', 0):.2f}/1.00

### Verified Claims
{chr(10).join(f"✓ {claim}" for claim in fact_check.get('verified_claims', [])[:5])}

### Areas for Further Investigation
{chr(10).join(f"⚠️  {claim}" for claim in fact_check.get('questionable_claims', [])[:3])}

---

## Sources

**Total Sources:** {aggregated_sources.get('total_sources', 0)}
**Unique Sources:** {aggregated_sources.get('unique_sources', 0)}

### Source Distribution
- Web: {aggregated_sources.get('sources_by_type', {}).get('web', 0)}
- ArXiv: {aggregated_sources.get('sources_by_type', {}).get('arxiv', 0)}
- Google Scholar: {aggregated_sources.get('sources_by_type', {}).get('scholar', 0)}

---

## Bibliography

{citations.get('bibliography', 'No bibliography available')}

---

## Methodology

This research report was generated using an ADK-based multi-agent system with the following workflow:

1. **Domain Classification**
2. **Parallel Source Gathering** (ADK ParallelAgent + SequentialAgent)
3. **Iterative Research Refinement** (ADK LoopAgent + session state)
4. **Fact Checking** (LlmAgent validation)
5. **Synthesis** (LlmAgent integration)
6. **Citation Formatting** (LlmAgent academic standards)
7. **Performance Evaluation**

**Model:** {workflow_results['model']}

---

*Report generated by AI Research Assistant*
"""

    return report