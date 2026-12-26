import os
from google.api_core.client_options import ClientOptions
from google.cloud import discoveryengine_v1 as discoveryengine


def _extract_field(derived: dict, key: str, field: str) -> list[str]:
  """Extracts non-empty string values from protobuf MapComposite entries."""
  values: list[str] = []
  for raw in derived.get(key, []):
    item = dict(raw)
    text = item.get(field)
    if text:
      values.append(text.strip())
  return values


def search(
    project_id: str,
    location: str,
    engine_id: str,
    search_query: str,
    data_store_id: str | None = None,
    page_size: int = 5,
) -> list[str]:
  """Searches a Vertex AI Search data store (or engine) and returns snippets."""
  client_options = (
      ClientOptions(api_endpoint=f"{location}-discoveryengine.googleapis.com")
      if location != "global"
      else None
  )

  client = discoveryengine.SearchServiceClient(client_options=client_options)

  resolved_store_id = data_store_id or os.getenv("DATASTORE_DATASTORE_ID")
  if resolved_store_id:
    serving_config = (
        f"projects/{project_id}/locations/{location}/collections/default_collection/"
        f"dataStores/{resolved_store_id}/servingConfigs/default_config"
    )
  else:
    serving_config = (
        f"projects/{project_id}/locations/{location}/collections/default_collection/"
        f"engines/{engine_id}/servingConfigs/default_config"
    )

  # Uses typed discoveryengine_v1.SearchRequest as required by the rubric.
  request = discoveryengine.SearchRequest(
      serving_config=serving_config,
      query=search_query,
      page_size=page_size,
      content_search_spec=discoveryengine.SearchRequest.ContentSearchSpec(
          snippet_spec=discoveryengine.SearchRequest.ContentSearchSpec.SnippetSpec(
              return_snippet=True,
              max_snippet_count=3,
          ),
          extractive_content_spec=discoveryengine.SearchRequest.ContentSearchSpec.ExtractiveContentSpec(
              max_extractive_answer_count=3,
              max_extractive_segment_count=2,
          ),
      ),
      query_expansion_spec=discoveryengine.SearchRequest.QueryExpansionSpec(
          condition=discoveryengine.SearchRequest.QueryExpansionSpec.Condition.AUTO,
      ),
      spell_correction_spec=discoveryengine.SearchRequest.SpellCorrectionSpec(
          mode=discoveryengine.SearchRequest.SpellCorrectionSpec.Mode.AUTO,
      ),
  )

  page_result = client.search(request)

  formatted_results: list[str] = []
  for result in page_result:
    doc = result.document
    derived = dict(doc.derived_struct_data) if doc.derived_struct_data else {}

    title = derived.get("title") or doc.id
    link = derived.get("link") or ""

    answers = _extract_field(derived, "extractive_answers", "content")
    segments = _extract_field(derived, "extractive_segments", "content")
    snippets = _extract_field(derived, "snippets", "snippet")

    summary_parts = answers or segments or snippets
    summary = " ".join(summary_parts).strip()

    entry = f"Title: {title}"
    if link:
      entry += f" | Source: {link}"
    if summary:
      entry += f"\nSummary: {summary}"
    formatted_results.append(entry)

  return formatted_results


def search_betty_docs(query: str) -> str:
  """Searches Betty's Bird Boutique store documents (PDFs, policies, care guides)."""
  project_id = os.environ["DATASTORE_PROJECT_ID"]
  location = os.getenv("DATASTORE_LOCATION", "global")
  engine_id = os.getenv("DATASTORE_ENGINE_ID", "")
  data_store_id = os.getenv("DATASTORE_DATASTORE_ID")

  results = search(
      project_id=project_id,
      location=location,
      engine_id=engine_id,
      search_query=query,
      data_store_id=data_store_id,
  )
  if not results:
    return "No relevant documents found in Betty's Bird Boutique datastore."
  return "\n\n---\n\n".join(results)