"""
Intent Classifier node.

Classifies the user request into one of 13 intents and extracts
key entities (namespace, image, replicas, app name).

Uses a structured JSON prompt to the LLM. Falls back to keyword
matching if JSON parsing fails.
"""

import json
import re
from typing import Any

from app.agents.state import WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.client import get_ollama_client

logger = get_logger(__name__)

INTENTS = [
    "general_question",
    "app_analysis",
    "deployment_planning",
    "manifest_generation",
    "manifest_validation",
    "deployment_execution",
    "app_scaling",
    "app_update",
    "resource_inspection",
    "troubleshooting",
    "rollback",
    "documentation_query",
    "general_conversation",
]

# Keyword fallback mappings
_KEYWORD_MAP = [
    (["deploy", "deployment", "create deployment"], "deployment_execution"),
    (["scale", "replicas", "replica"], "app_scaling"),
    (["rollback", "roll back", "previous version"], "rollback"),
    (["troubleshoot", "crashloopbackoff", "error", "failing", "failed", "crash",
      "imagepullbackoff", "oomkilled", "pending", "why is"], "troubleshooting"),
    (["logs", "log", "pod logs"], "resource_inspection"),
    (["manifest", "yaml", "generate manifest"], "manifest_generation"),
    (["validate", "validation", "check manifest"], "manifest_validation"),
    (["analyse", "analyze", "application", "dockerfile"], "app_analysis"),
    (["helm", "kustomize", "ingress", "service", "configmap",
      "what is", "how do", "explain", "difference between"], "general_question"),
    (["show", "list", "get", "describe", "pods", "services", "deployments"], "resource_inspection"),
    (["documentation", "docs", "reference"], "documentation_query"),
]

_CLASSIFY_PROMPT = """\
Classify the following user request into exactly one intent from this list:
{intents}

Also extract any entities present:
- namespace: Kubernetes namespace name (string or null)
- image: container image name (string or null)
- app_name: application or deployment name (string or null)
- replicas: number of replicas (integer or null)

Respond with valid JSON only, no explanation:
{{
  "intent": "<intent_name>",
  "confidence": <0.0-1.0>,
  "entities": {{
    "namespace": null,
    "image": null,
    "app_name": null,
    "replicas": null
  }}
}}

User request: {request}
"""


def _keyword_fallback(request: str) -> str:
    """Simple keyword matching when LLM classification fails."""
    lower = request.lower()
    for keywords, intent in _KEYWORD_MAP:
        if any(kw in lower for kw in keywords):
            return intent
    return "general_question"


def _extract_entities_from_text(request: str) -> dict:
    """
    Extract key entities from the request text as a fallback
    when the LLM doesn't return structured JSON.
    """
    import re
    entities = {}

    # Extract image name (pattern: word:word or word/word:word)
    image_match = re.search(r'\b([\w./\-]+:[\w.\-]+)\b', request)
    if image_match:
        entities["image"] = image_match.group(1)

    # Extract port number
    port_match = re.search(r'\bport\s+(\d+)\b|\bon\s+(\d+)\b', request, re.IGNORECASE)
    if port_match:
        entities["port"] = int(port_match.group(1) or port_match.group(2))

    # Extract namespace
    ns_match = re.search(r'\b(?:to|in|into)\s+(?:the\s+)?(\w+)\s+namespace\b', request, re.IGNORECASE)
    if ns_match:
        entities["namespace"] = ns_match.group(1)

    # Extract app name (called/named X)
    name_match = re.search(r'\bcalled\s+([\w\-]+)\b|\bnamed\s+([\w\-]+)\b', request, re.IGNORECASE)
    if name_match:
        entities["app_name"] = name_match.group(1) or name_match.group(2)

    # Extract replicas
    replicas_match = re.search(r'\b(\d+)\s+replicas?\b', request, re.IGNORECASE)
    if replicas_match:
        entities["replicas"] = int(replicas_match.group(1))

    return entities


def _extract_json(text: str) -> dict | None:
    """Extract JSON object from LLM response text."""
    # Try direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Try extracting JSON block from surrounding text
    match = re.search(r'\{[^{}]*"intent"[^{}]*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return None


async def intent_classifier_node(state: WorkflowState) -> dict:
    """
    Classify user intent and extract entities.
    Returns updated intent, intent_confidence, intent_entities, node_history.
    """
    request = state["user_request"]
    settings = get_settings()
    client = get_ollama_client()

    prompt = _CLASSIFY_PROMPT.format(
        intents="\n".join(f"- {i}" for i in INTENTS),
        request=request,
    )

    intent = "general_question"
    confidence = 0.5
    entities: dict[str, Any] = {}

    try:
        # Collect full response (not streaming — classification needs the full JSON)
        full_response = ""
        async for token in client.generate(
            model=settings.llm_model,
            prompt=prompt,
            options={"num_ctx": 1024, "temperature": 0.1},
            format="json",
        ):
            full_response += token

        parsed = _extract_json(full_response)
        if parsed and parsed.get("intent") in INTENTS:
            intent = parsed["intent"]
            confidence = float(parsed.get("confidence", 0.7))
            entities = parsed.get("entities", {}) or {}
        else:
            logger.warning(
                "intent_classifier_parse_failed",
                response=full_response[:200],
            )
            intent = _keyword_fallback(request)
            confidence = 0.5
            entities = _extract_entities_from_text(request)

    except Exception as e:
        logger.warning("intent_classifier_llm_failed", error=str(e))
        intent = _keyword_fallback(request)
        confidence = 0.4
        entities = _extract_entities_from_text(request)

    # Clean entities — remove None values
    clean_entities = {k: v for k, v in entities.items() if v is not None}

    # Always augment with regex extraction in case LLM missed anything
    regex_entities = _extract_entities_from_text(request)
    for k, v in regex_entities.items():
        if k not in clean_entities:
            clean_entities[k] = v

    logger.info(
        "intent_classified",
        intent=intent,
        confidence=confidence,
        entities=clean_entities,
    )

    return {
        "intent": intent,
        "intent_confidence": confidence,
        "intent_entities": clean_entities,
        "node_history": ["intent_classifier"],
    }
