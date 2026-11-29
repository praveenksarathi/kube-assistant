"""
Manifest Generator node.

Generates Kubernetes YAML manifests from the application context
and deployment plan. Uses the LLM grounded with:
- Detected application properties (type, port, health path)
- Retrieved documentation on best practices
- Security defaults (non-root, resource limits, probes)

Retries up to MAX_MANIFEST_RETRY times if YAML parsing fails.
"""

import hashlib
import json
import re
from typing import Optional

import yaml

from app.agents.state import WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger
from app.llm.client import get_ollama_client
from app.llm.prompts import format_retrieved_documents

logger = get_logger(__name__)

_MANIFEST_SYSTEM_PROMPT = """You are a Kubernetes manifest generator.
Generate production-ready Kubernetes YAML manifests based on the application details provided.

REQUIREMENTS:
- Generate valid YAML only. No explanations, no markdown code fences, just YAML.
- Separate multiple resources with ---
- Always include: Deployment and Service as minimum
- Security defaults (apply unless explicitly told otherwise):
  * On containers[].securityContext ONLY: runAsNonRoot, allowPrivilegeEscalation, readOnlyRootFilesystem, capabilities
  * On spec.securityContext (pod-level) use ONLY: runAsNonRoot, runAsUser, fsGroup, seccompProfile
  * NEVER put allowPrivilegeEscalation or readOnlyRootFilesystem at pod-level securityContext
  * Set CPU and memory requests and limits on every container
- Probes MUST use httpGet format when health path is provided:
    readinessProbe:
      httpGet:
        path: /health
        port: 8000
      initialDelaySeconds: 5
      periodSeconds: 10
    livenessProbe:
      httpGet:
        path: /health
        port: 8000
      initialDelaySeconds: 15
      periodSeconds: 20
- Use imagePullPolicy: IfNotPresent for local development
- Use app labels consistently between Deployment selector and Service selector
- Never hardcode credentials in env vars — use secretKeyRef references only
- Use rolling update strategy with maxSurge: 1, maxUnavailable: 0

CORRECT pod-level securityContext example:
  securityContext:
    runAsNonRoot: true
    runAsUser: 1000
    fsGroup: 2000

CORRECT container-level securityContext example:
  securityContext:
    allowPrivilegeEscalation: false
    readOnlyRootFilesystem: true
    runAsNonRoot: true
    capabilities:
      drop:
      - ALL

LABELS to apply:
  app: <app-name>
  app.kubernetes.io/name: <app-name>
  app.kubernetes.io/managed-by: kube-assistant
"""


def _extract_yaml_content(text: str) -> str:
    """Extract YAML content from LLM response, stripping markdown fences."""
    # Remove markdown code fences
    text = re.sub(r"```ya?ml\s*", "", text)
    text = re.sub(r"```\s*", "", text)
    # Strip leading/trailing whitespace
    return text.strip()


def _compute_manifest_hash(manifests: list[dict]) -> str:
    """Compute a stable hash of all manifests combined."""
    content = json.dumps(
        [m.get("yaml_content", "") for m in sorted(manifests, key=lambda x: x.get("resource_name", ""))],
        sort_keys=True,
    )
    return hashlib.sha256(content.encode()).hexdigest()


def _build_generation_prompt(state: WorkflowState) -> str:
    """Build the manifest generation prompt from workflow state."""
    app_ctx = state.get("application_context", {}) or {}
    cluster_ctx = state.get("cluster_context", {}) or {}
    entities = state.get("intent_entities", {}) or {}
    docs = state.get("retrieved_documents", [])

    # Application properties
    app_type = app_ctx.get("app_type", "unknown")
    port = app_ctx.get("detected_port") or entities.get("port", 8000)
    health_path = app_ctx.get("detected_health_path", "")
    env_vars = app_ctx.get("env_var_names", [])
    assumptions = app_ctx.get("assumptions", [])

    # Deployment target
    namespace = cluster_ctx.get("namespace", "dev")
    app_name = entities.get("app_name") or "my-app"
    image = entities.get("image") or "my-app:latest"
    replicas = entities.get("replicas", 1)

    # Retrieved docs
    doc_context = format_retrieved_documents([dict(d) for d in docs]) if docs else ""

    prompt = f"""Generate Kubernetes manifests for the following application:

Application Details:
- Type: {app_type}
- Name: {app_name}
- Container Image: {image}
- Listening Port: {port}
- Health Endpoint: {health_path or 'not detected'}
- Environment Variables needed: {', '.join(env_vars) if env_vars else 'none detected'}
- Replicas: {replicas}

Deployment Target:
- Namespace: {namespace}

Detected assumptions:
{chr(10).join(f'- {a}' for a in assumptions) if assumptions else '- none'}

"""

    if doc_context:
        prompt += f"\nRelevant Kubernetes documentation:\n{doc_context}\n"

    prompt += "\nGenerate the Deployment and Service manifests now:"
    return prompt


async def manifest_generator_node(state: WorkflowState) -> dict:
    """
    Generate Kubernetes manifests from application context.
    Returns updated generated_manifests and combined_manifest_hash.
    """
    settings = get_settings()
    client = get_ollama_client()
    max_retry = settings.max_manifest_retry

    for attempt in range(max_retry + 1):
        prompt = _build_generation_prompt(state)

        full_response = ""
        try:
            async for token in client.chat(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": _MANIFEST_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                stream=True,
                options={"num_ctx": settings.llm_context_length, "temperature": 0.1},
            ):
                full_response += token
        except Exception as e:
            logger.error("manifest_generation_llm_failed", attempt=attempt, error=str(e))
            if attempt < max_retry:
                continue
            return {
                "error_details": {"message": f"LLM failed to generate manifests: {e}"},
                "node_history": ["manifest_generator"],
            }

        # Extract and parse YAML
        yaml_content = _extract_yaml_content(full_response)
        manifests = []

        try:
            docs = list(yaml.safe_load_all(yaml_content))
            docs = [d for d in docs if d is not None]

            if not docs:
                raise ValueError("No YAML documents found in response")

            for doc in docs:
                kind = doc.get("kind", "Unknown")
                name = doc.get("metadata", {}).get("name", "unknown")
                namespace = doc.get("metadata", {}).get("namespace", "")
                manifest_yaml = yaml.dump(doc, default_flow_style=False)

                manifests.append({
                    "resource_kind": kind,
                    "resource_name": name,
                    "namespace": namespace,
                    "yaml_content": manifest_yaml,
                    "content_hash": hashlib.sha256(manifest_yaml.encode()).hexdigest(),
                })

            combined_hash = _compute_manifest_hash(manifests)

            logger.info(
                "manifest_generation_complete",
                attempt=attempt,
                manifest_count=len(manifests),
                kinds=[m["resource_kind"] for m in manifests],
            )

            return {
                "generated_manifests": manifests,
                "combined_manifest_hash": combined_hash,
                "validation_retry_count": 0,
                "node_history": ["manifest_generator"],
            }

        except (yaml.YAMLError, ValueError) as e:
            logger.warning(
                "manifest_yaml_parse_failed",
                attempt=attempt,
                error=str(e),
                response_preview=full_response[:200],
            )
            if attempt >= max_retry:
                return {
                    "error_details": {
                        "message": f"Generated manifest is not valid YAML after {max_retry + 1} attempts: {e}",
                        "hint": "Try providing more specific application details.",
                    },
                    "node_history": ["manifest_generator"],
                }
            # Retry
            continue

    return {
        "error_details": {"message": "Manifest generation failed after all retries"},
        "node_history": ["manifest_generator"],
    }
