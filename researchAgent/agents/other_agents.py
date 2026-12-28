import json
from typing import Dict, Any, List, Optional
from google.adk.agents import LlmAgent
from google import genai
from google.genai.types import GenerateContentConfig


def _parse_json_response(raw_text: str) -> Dict[str, Any]:
    """Parse JSON output from Gemini, tolerating optional markdown code fences."""
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    parsed = json.loads(cleaned)
    return parsed if isinstance(parsed, dict) else {}


def _extract_top_sources(sources: Optional[Dict[str, Any]]) -> List[Any]:
    """Support both unwrapped aggregated_sources dicts and stage_2_sources wrappers."""
    if not isinstance(sources, dict):
        return []
    if isinstance(sources.get("top_sources"), list):
        return sources["top_sources"]
    nested = sources.get("aggregated_sources")
    if isinstance(nested, dict) and isinstance(nested.get("top_sources"), list):
        return nested["top_sources"]
    return []


class DomainClassifierAgent(LlmAgent):
    """Classifies research queries into domains."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        """Initialize domain classifier.

        Args:
            model: Gemini model name
        """
        instruction = """You are a research query classification specialist.

Your role:
1. Classify research queries into appropriate domains
2. Provide confidence scores for classification
3. Analyze query complexity
4. Recommend appropriate sources

Supported domains:
- computer_science
- biology
- physics
- chemistry
- medicine
- mathematics
- engineering
- social_science
- general

Output format (JSON):
{
  "domain": "computer_science",
  "confidence": 0.95,
  "complexity": "medium/high/low",
  "reasoning": "Brief explanation of classification",
  "recommended_sources": ["web", "arxiv", "scholar"],
  "keywords": ["key1", "key2", "key3"]
}"""

        super().__init__(
            name="domain_classifier",
            model=model,
            instruction=instruction,
            generate_content_config=GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )

    def classify(self, client: genai.Client, query: str) -> Dict[str, Any]:
        """Classify research query using direct genai.Client call."""
        prompt = f"{self.instruction}\n\nuser: Classify this research query: {query}"

        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self.generate_content_config,
        )

        try:
            result = _parse_json_response(response.text)
            result["_metadata"] = {
                "agent": self.name,
                "execution": "direct_genai_client",
            }
            return result
        except (json.JSONDecodeError, TypeError):
            return {
                "domain": "general",
                "confidence": 0.5,
                "complexity": "medium",
                "reasoning": "Classification failed",
                "recommended_sources": ["web", "arxiv", "scholar"],
                "keywords": [],
                "_metadata": {"agent": self.name, "error": "json_parse_error"},
            }


class FactCheckAgent(LlmAgent):
    """Validates research claims for accuracy (ADK LlmAgent)."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        """Initialize fact checker.

        Args:
            model: Gemini model name
        """
        instruction = """You are a research fact-checking specialist.

Your role:
1. Verify claims against your knowledge and provided evidence
2. Identify potentially inaccurate or unsupported statements
3. Assess overall credibility
4. Provide verification notes

Output format (JSON):
{
  "verified_claims": ["List of verified statements"],
  "questionable_claims": ["List of claims needing verification"],
  "credibility_score": 0.85,
  "verification_notes": "Brief notes on verification process",
  "sources_checked": ["List of knowledge sources validated against"],
  "recommendations": ["Suggestions for strengthening claims"]
}"""

        super().__init__(
            name="fact_checker",
            model=model,
            instruction=instruction,
            generate_content_config=GenerateContentConfig(
                temperature=0.3,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )

    def check(
        self,
        client: genai.Client,
        answer: Dict[str, Any],
        sources: Optional[Dict[str, Any]] = None,
        evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Fact-check research answer using ADK-backed sources and refinement evidence."""
        answer_dict = answer if isinstance(answer, dict) else {}
        top_sources = _extract_top_sources(sources)

        prompt = f"""{self.instruction}

user: Please fact-check this research answer:

Answer: {answer_dict.get('answer', 'No answer provided')}
Key Points: {json.dumps(answer_dict.get('key_points', []))}
"""
        if top_sources:
            prompt += f"\nTop sources: {json.dumps(top_sources[:5], indent=2)}"
        if isinstance(evidence, dict) and evidence:
            prompt += f"\nRefinement evidence: {json.dumps(evidence, indent=2)}"

        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self.generate_content_config,
        )

        try:
            result = _parse_json_response(response.text)
            result["_metadata"] = {
                "agent": self.name,
                "execution": "direct_genai_client",
            }
            return result
        except (json.JSONDecodeError, TypeError):
            return {
                "verified_claims": [],
                "questionable_claims": [],
                "credibility_score": 0.5,
                "verification_notes": "Fact-checking failed",
                "sources_checked": [],
                "recommendations": [],
                "_metadata": {"agent": self.name, "error": "json_parse_error"},
            }


class SynthesisAgent(LlmAgent):
    """Synthesizes research findings into coherent narrative (ADK LlmAgent)."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        """Initialize synthesis agent.

        Args:
            model: Gemini model name
        """
        instruction = """You are a research synthesis specialist.

Your role:
1. Combine findings from multiple sources
2. Create coherent narrative structure
3. Identify key themes and insights
4. Maintain academic tone
5. Provide actionable recommendations

Output format (JSON):
{
  "synthesis": "Comprehensive narrative combining all findings (3-5 paragraphs)",
  "key_insights": ["Main insight 1", "Main insight 2", "Main insight 3"],
  "themes": ["Major theme 1", "Major theme 2"],
  "recommendations": ["Actionable recommendation 1", "Actionable recommendation 2"],
  "coherence_score": 0.9,
  "executive_summary": "1-2 sentence summary"
}"""

        super().__init__(
            name="synthesizer",
            model=model,
            instruction=instruction,
            generate_content_config=GenerateContentConfig(
                temperature=0.7,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )

    def synthesize(
        self,
        client: genai.Client,
        query: str,
        answer: Dict[str, Any],
        fact_check: Dict[str, Any],
        sources: Optional[Dict[str, Any]] = None,
        evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Synthesize research findings using ADK-backed sources and refinement evidence."""
        answer_dict = answer if isinstance(answer, dict) else {}
        fact_dict = fact_check if isinstance(fact_check, dict) else {}
        top_sources = _extract_top_sources(sources)

        prompt = f"""{self.instruction}

user: Synthesize these research findings:

Question: {query}

Answer: {answer_dict.get('answer', 'No answer')}

Key Points: {json.dumps(answer_dict.get('key_points', []))}

Credibility: {fact_dict.get('credibility_score', 0.5)}

Top Sources: {len(top_sources)} sources available"""

        if isinstance(evidence, dict) and evidence:
            prompt += f"\nRefinement evidence: {json.dumps(evidence, indent=2)}"

        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self.generate_content_config,
        )

        try:
            result = _parse_json_response(response.text)
            result["_metadata"] = {
                "agent": self.name,
                "execution": "direct_genai_client",
            }
            return result
        except (json.JSONDecodeError, TypeError):
            return {
                "synthesis": answer_dict.get("answer", "Synthesis failed"),
                "key_insights": answer_dict.get("key_points", []),
                "themes": [],
                "recommendations": [],
                "coherence_score": 0.5,
                "executive_summary": "Synthesis failed",
                "_metadata": {"agent": self.name, "error": "json_parse_error"},
            }


class CitationAgent(LlmAgent):
    """Generates properly formatted citations (ADK LlmAgent)."""

    def __init__(self, model: str = "gemini-3.8-flash"):
        """Initialize citation agent.

        Args:
            model: Gemini model name
        """
        instruction = """You are an academic citation specialist.

Your role:
1. Format citations in standard academic styles
2. Generate bibliography
3. Ensure proper attribution

Output format (JSON):
{
  "citations": [
    {
      "source_title": "Source title",
      "citation_apa": "APA formatted citation",
      "citation_mla": "MLA formatted citation",
      "citation_number": 1
    }
  ],
  "bibliography": "Complete bibliography in APA format",
  "total_citations": 10,
  "citation_style": "APA"
}"""

        super().__init__(
            name="citation_formatter",
            model=model,
            instruction=instruction,
            generate_content_config=GenerateContentConfig(
                temperature=0.1,
                max_output_tokens=8192,
                response_mime_type="application/json",
            ),
        )

    def format_citations(
        self,
        client: genai.Client,
        sources: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Format citations for ADK-backed sources."""
        top_sources = _extract_top_sources(sources)

        prompt = f"""{self.instruction}

user: Generate citations for these sources:

{json.dumps(top_sources[:10], indent=2)}"""

        response = client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=self.generate_content_config,
        )

        try:
            result = _parse_json_response(response.text)
            result["_metadata"] = {
                "agent": self.name,
                "execution": "direct_genai_client",
            }
            return result
        except (json.JSONDecodeError, TypeError):
            return {
                "citations": [],
                "bibliography": "",
                "total_citations": 0,
                "citation_style": "APA",
                "_metadata": {"agent": self.name, "error": "json_parse_error"},
            }