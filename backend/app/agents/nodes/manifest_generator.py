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
Your ENTIRE response must be valid YAML only.

CRITICAL RULES:
- Output ONLY YAML. No sentences, no explanations, no comments before or after.
- Start your response directly with "apiVersion:" or "---"
- Separate multiple resources with ---
- Do NOT write anything like "Here is the manifest:" or "This deployment..."
- Do NOT add any text after the last YAML document

Always include: Deployment and Service.

CORRECT Deployment structure (follow this exactly):
apiVersion: apps/v1
kind: Deployment
metadata:
  name: <app-name>
  namespace: <namespace>
spec:
  replicas: 1
  strategy:                        # strategy goes here, under spec — NOT under spec.template.spec
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: <app-name>
  template:
    metadata:
      labels:
        app: <app-name>
    spec:                          # spec.template.spec has NO strategy field
      securityContext:
        fsGroup: 2000
      containers:
      - name: <app-name>
        image: <image>
        ports:
        - containerPort: <port>
        resources:
          requests:
            cpu: 100m
            memory: 128Mi
          limits:
            cpu: 250m
            memory: 256Mi
        securityContext:
          allowPrivilegeEscalation: false

Pod-level securityContext ONLY allows: runAsNonRoot, runAsUser, fsGroup, seccompProfile
Container-level securityContext ONLY allows: allowPrivilegeEscalation, readOnlyRootFilesystem, runAsNonRoot, capabilities
imagePullPolicy: IfNotPresent
"""


def _extract_yaml_content(text: str) -> str:
    """
    Extract clean YAML from an LLM response that may contain
    prose, markdown fences, or mixed content.

    Strategy:
    1. Strip markdown code fences
    2. Split on --- document separators
    3. For each segment, find the first valid YAML line and take from there
    4. Validate each segment parses as YAML — discard invalid ones
    5. Rejoin valid segments with ---
    """
    import yaml as _yaml

    # Remove markdown fences
    text = re.sub(r"```ya?ml\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"```\s*", "", text)

    # Split into document segments
    raw_segments = re.split(r"^---\s*$", text, flags=re.MULTILINE)
    valid_segments = []

    for segment in raw_segments:
        if not segment.strip():
            continue

        # Find first line that looks like YAML
        lines = segment.splitlines()
        start = 0
        for i, line in enumerate(lines):
            stripped = line.strip()
            if (stripped.startswith("apiVersion:") or
                    stripped.startswith("kind:") or
                    stripped.startswith("metadata:")):
                start = i
                break
        else:
            # No YAML-looking line found — skip this segment
            continue

        candidate = "\n".join(lines[start:]).strip()
        if not candidate:
            continue

        # Validate it actually parses
        try:
            parsed = _yaml.safe_load(candidate)
            if isinstance(parsed, dict) and "kind" in parsed:
                valid_segments.append(candidate)
        except _yaml.YAMLError:
            continue

    if not valid_segments:
        # Last resort: return everything after the first apiVersion: line
        for line in text.splitlines():
            if line.strip().startswith("apiVersion:"):
                idx = text.index(line)
                return text[idx:].strip()
        return text.strip()

    return "\n---\n".join(valid_segments)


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

    prompt = f"""Generate TWO Kubernetes resources for this application. Output ONLY YAML, nothing else.

RESOURCE 1 — Deployment:
  apiVersion: apps/v1
  kind: Deployment
  name: {app_name}
  namespace: {namespace}
  image: {image}
  containerPort: {port}
  replicas: {replicas}
  health path: {health_path or 'none'}

RESOURCE 2 — Service:
  apiVersion: v1
  kind: Service
  name: {app_name}
  namespace: {namespace}
  port: {port}
  targetPort: {port}
  selector: app={app_name}

Start output with the Deployment (apiVersion: apps/v1), then --- separator, then the Service.
Apply security defaults: runAsNonRoot, resource limits, readiness probe if health path provided.
"""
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

                # Fix common LLM mistake: strategy inside spec.template.spec
                if kind == "Deployment":
                    template_spec = doc.get("spec", {}).get("template", {}).get("spec", {})
                    if "strategy" in template_spec:
                        strategy = template_spec.pop("strategy")
                        if "strategy" not in doc.get("spec", {}):
                            doc["spec"]["strategy"] = strategy

                    # Remove overly restrictive security defaults that break standard images.
                    # runAsNonRoot and runAsUser at pod level prevent nginx/many images from starting.
                    # readOnlyRootFilesystem at container level prevents writes nginx needs.
                    pod_sec = doc.get("spec", {}).get("template", {}).get("spec", {}).get("securityContext", {})
                    for key in ("runAsNonRoot", "runAsUser"):
                        pod_sec.pop(key, None)

                    for container in template_spec.get("containers", []):
                        sec = container.get("securityContext", {})
                        sec.pop("readOnlyRootFilesystem", None)
                        sec.pop("runAsNonRoot", None)
                        # Remove capabilities.drop ALL — breaks images needing CHOWN/SETUID
                        caps = sec.get("capabilities", {})
                        if caps.get("drop") in (["ALL"], ["all"]):
                            sec.pop("capabilities", None)
                        if not sec:
                            container.pop("securityContext", None)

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
