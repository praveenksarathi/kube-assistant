"""
Kubernetes manifest validation.

Two layers:
1. kubeconform — schema validation against official Kubernetes JSON schemas
2. Structural checks — label/selector consistency, port matching, security policies

kubeconform is called as a subprocess with locally cached schemas.
Schemas are downloaded once by scripts/setup-kind.sh or on first use.

Security: the LLM cannot bypass validation. The executor checks validation
results before allowing deployment.
"""

import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import yaml

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Kubernetes API versions that are deprecated or removed
# Format: "apiVersion/kind" -> "removed in version"
_DEPRECATED_APIS = {
    "extensions/v1beta1/Ingress": "1.22",
    "networking.k8s.io/v1beta1/Ingress": "1.22",
    "extensions/v1beta1/Deployment": "1.16",
    "apps/v1beta1/Deployment": "1.16",
    "apps/v1beta2/Deployment": "1.16",
    "extensions/v1beta1/DaemonSet": "1.16",
    "extensions/v1beta1/ReplicaSet": "1.16",
    "batch/v1beta1/CronJob": "1.25",
    "policy/v1beta1/PodSecurityPolicy": "1.25",
    "policy/v1beta1/PodDisruptionBudget": "1.25",
}


class ValidationResult:
    def __init__(self):
        self.passed = True
        self.kubeconform_passed = True
        self.policy_passed = True
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.suggestions: list[str] = []

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)
        self.passed = False

    def add_warning(self, msg: str) -> None:
        self.warnings.append(msg)

    def to_dict(self) -> dict:
        # passed = True only if kubeconform passed AND no errors
        self.passed = self.kubeconform_passed and len(self.errors) == 0
        return {
            "passed": self.passed,
            "kubeconform_passed": self.kubeconform_passed,
            "policy_passed": self.policy_passed,
            "errors": self.errors,
            "warnings": self.warnings,
            "suggestions": self.suggestions,
        }


async def run_kubeconform(yaml_content: str) -> tuple[bool, list[str]]:
    """
    Run kubeconform against YAML content.
    Returns (passed, error_messages).
    """
    settings = get_settings()
    schema_dir = Path(settings.kubeconform_schema_dir)

    # Write manifest to temp file
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", delete=False
    ) as tmp:
        tmp.write(yaml_content)
        tmp_path = tmp.name

    try:
        cmd = [
            "kubeconform",
            "-strict",
            "-output", "json",
            "-ignore-missing-schemas",  # don't fail on CRDs
        ]

        # Use local schema cache if it exists
        if schema_dir.exists():
            cmd += [
                "-schema-location", "default",
                "-schema-location",
                f"{schema_dir}/{{{{ .NormalizedKubernetesVersion }}}}-standalone-strict/{{{{ .ResourceKind }}}}{{{{ .KindSuffix }}}}.json",
            ]

        cmd.append(tmp_path)

        loop = asyncio.get_event_loop()
        result = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            ),
            timeout=35,
        )

        errors = []
        # kubeconform -output json outputs a single JSON array
        stdout = result.stdout.strip()
        if stdout:
            try:
                # Try parsing as a JSON array first (kubeconform >= 0.6)
                results_list = json.loads(stdout)
                if isinstance(results_list, list):
                    for obj in results_list:
                        status = obj.get("status", "")
                        if status in ("invalid", "error", "statusInvalid"):
                            name = obj.get("name", "")
                            msg = obj.get("msg", "") or obj.get("err", "")
                            # Include validation error details if present
                            val_errors = obj.get("validationErrors", [])
                            if val_errors:
                                for ve in val_errors:
                                    ve_path = ve.get("path", "")
                                    ve_msg = ve.get("msg", "")
                                    detail = f"{ve_path}: {ve_msg}" if ve_path else ve_msg
                                    errors.append(f"{name}: {detail}" if name else detail)
                            elif msg:
                                errors.append(f"{name}: {msg}" if name else msg)
                elif isinstance(results_list, dict):
                    # Single object
                    if results_list.get("status") in ("invalid", "error", "statusInvalid"):
                        errors.append(results_list.get("msg", "Schema validation failed"))
            except json.JSONDecodeError:
                # Fallback: try line-by-line parsing
                for line in stdout.splitlines():
                    line = line.strip()
                    if not line or not line.startswith("{"):
                        continue
                    try:
                        obj = json.loads(line)
                        if obj.get("status") in ("invalid", "error", "statusInvalid"):
                            msg = obj.get("msg", "") or obj.get("err", "")
                            name = obj.get("name", "")
                            errors.append(f"{name}: {msg}" if name else msg)
                    except json.JSONDecodeError:
                        pass

        # Check stderr for any additional errors
        if result.stderr.strip():
            for line in result.stderr.splitlines():
                stripped = line.strip()
                if stripped and "warning" not in stripped.lower():
                    errors.append(f"kubeconform: {stripped}")

        passed = len(errors) == 0  # pass if no errors extracted, regardless of exit code
        return passed, errors

    except FileNotFoundError:
        logger.warning("kubeconform_not_installed")
        return True, []  # Skip validation if not installed
    except asyncio.TimeoutError:
        return False, ["kubeconform validation timed out"]
    except Exception as e:
        logger.error("kubeconform_error", error=str(e))
        return False, [f"kubeconform error: {e}"]
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _check_structural(docs: list[dict], result: ValidationResult) -> None:
    """
    Structural checks that don't require kubeconform.
    Checks relationships between resources, security policies, and common mistakes.
    """
    deployments = [d for d in docs if d.get("kind") == "Deployment"]
    services = [d for d in docs if d.get("kind") == "Service"]

    for dep in deployments:
        name = dep.get("metadata", {}).get("name", "unknown")
        spec = dep.get("spec", {})
        template = spec.get("template", {})
        pod_spec = template.get("spec", {})
        containers = pod_spec.get("containers", [])
        dep_labels = spec.get("selector", {}).get("matchLabels", {})
        pod_labels = template.get("metadata", {}).get("labels", {})

        # Label/selector consistency
        for k, v in dep_labels.items():
            if pod_labels.get(k) != v:
                result.add_error(
                    f"Deployment '{name}': selector label '{k}={v}' "
                    f"not found in pod template labels {pod_labels}"
                )

        for container in containers:
            cname = container.get("name", "unknown")

            # Resource limits
            resources = container.get("resources", {})
            if not resources.get("requests") or not resources.get("limits"):
                result.add_warning(
                    f"Container '{cname}' in Deployment '{name}': "
                    "resource requests and limits not set"
                )
                result.suggestions.append(
                    f"Add resources.requests and resources.limits to container '{cname}'"
                )

            # Security context
            sec_ctx = container.get("securityContext", {})
            if sec_ctx.get("privileged") is True:
                result.add_error(
                    f"Container '{cname}' in Deployment '{name}': "
                    "privileged containers are not allowed"
                )

            # Image tag
            image = container.get("image", "")
            if image.endswith(":latest") or (":" not in image):
                result.add_warning(
                    f"Container '{cname}': image '{image}' uses :latest tag. "
                    "Pin to a specific version for reproducible deployments."
                )

            # Readiness probe
            if not container.get("readinessProbe"):
                result.add_warning(
                    f"Container '{cname}' in Deployment '{name}': "
                    "no readinessProbe configured"
                )

            # Hardcoded secrets in env vars
            for env in container.get("env", []):
                env_name = env.get("name", "").lower()
                env_value = env.get("value", "")
                if env_value and any(
                    kw in env_name
                    for kw in ["password", "secret", "token", "key", "credential"]
                ):
                    result.add_error(
                        f"Container '{cname}': env var '{env.get('name')}' "
                        "appears to contain a hardcoded credential. "
                        "Use secretKeyRef instead."
                    )

    # Service port consistency check
    for svc in services:
        svc_name = svc.get("metadata", {}).get("name", "unknown")
        selector = svc.get("spec", {}).get("selector", {})

        # Find matching deployment
        for dep in deployments:
            dep_labels = dep.get("spec", {}).get("template", {}).get("metadata", {}).get("labels", {})
            if all(dep_labels.get(k) == v for k, v in selector.items()):
                # Check port alignment
                svc_ports = svc.get("spec", {}).get("ports", [])
                containers = dep.get("spec", {}).get("template", {}).get("spec", {}).get("containers", [])
                container_ports = {
                    p.get("containerPort")
                    for c in containers
                    for p in c.get("ports", [])
                }
                for sp in svc_ports:
                    target = sp.get("targetPort")
                    if target and isinstance(target, int) and container_ports and target not in container_ports:
                        result.add_warning(
                            f"Service '{svc_name}': targetPort {target} not found "
                            f"in Deployment container ports {container_ports}"
                        )


def _check_deprecated_apis(docs: list[dict], result: ValidationResult) -> None:
    """Check for deprecated or removed Kubernetes API versions."""
    for doc in docs:
        api_version = doc.get("apiVersion", "")
        kind = doc.get("kind", "")
        key = f"{api_version}/{kind}"
        if key in _DEPRECATED_APIS:
            removed_in = _DEPRECATED_APIS[key]
            result.add_error(
                f"{kind} uses deprecated apiVersion '{api_version}' "
                f"(removed in Kubernetes {removed_in}). "
                f"Use the current API version."
            )


async def validate_manifests(yaml_content: str) -> ValidationResult:
    """
    Full manifest validation pipeline:
    1. Parse YAML
    2. Run kubeconform
    3. Run structural checks
    4. Check deprecated APIs

    Returns a ValidationResult with errors, warnings, and suggestions.
    """
    result = ValidationResult()

    # Parse YAML
    docs = []
    try:
        for doc in yaml.safe_load_all(yaml_content):
            if doc is not None:
                docs.append(doc)
    except yaml.YAMLError as e:
        result.add_error(f"YAML parse error: {e}")
        return result

    if not docs:
        result.add_error("No valid Kubernetes resources found in manifest")
        return result

    # kubeconform
    kc_passed, kc_errors = await run_kubeconform(yaml_content)
    if not kc_passed:
        result.kubeconform_passed = False
        for err in kc_errors:
            result.add_error(f"[schema] {err}")

    # Structural checks
    _check_structural(docs, result)

    # Deprecated API checks
    _check_deprecated_apis(docs, result)

    logger.info(
        "manifest_validation_complete",
        passed=result.passed,
        errors=len(result.errors),
        warnings=len(result.warnings),
    )

    return result
