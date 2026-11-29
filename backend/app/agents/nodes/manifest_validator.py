"""
Manifest Validator node.

Runs kubeconform schema validation and structural checks.
If validation fails and retry count is below the limit, routes back
to the manifest generator. Otherwise sets an error.
"""

import yaml

from app.agents.state import WorkflowState
from app.core.config import get_settings
from app.core.logging import get_logger
from app.kubernetes.validator import validate_manifests

logger = get_logger(__name__)


async def manifest_validator_node(state: WorkflowState) -> dict:
    """
    Validate generated manifests.
    Returns updated validation_results and validation_retry_count.
    """
    settings = get_settings()
    manifests = state.get("generated_manifests", [])

    if not manifests:
        return {
            "validation_results": {
                "passed": False,
                "errors": ["No manifests to validate"],
                "warnings": [],
                "suggestions": [],
            },
            "node_history": ["manifest_validator"],
        }

    # Combine all manifests into one YAML string
    combined_yaml = "\n---\n".join(m["yaml_content"] for m in manifests)

    result = await validate_manifests(combined_yaml)
    result_dict = result.to_dict()

    logger.info(
        "manifest_validation_result",
        passed=result.passed,
        errors=len(result.errors),
        warnings=len(result.warnings),
    )

    return {
        "validation_results": result_dict,
        "validation_retry_count": state.get("validation_retry_count", 0) + 1,
        "node_history": ["manifest_validator"],
    }
