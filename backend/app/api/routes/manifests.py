"""
Manifest generation and validation endpoints.

POST /api/v1/manifests/validate  — validate YAML manifests
POST /api/v1/manifests/generate  — generate manifests for an application
"""

from fastapi import APIRouter

from app.core.logging import get_logger
from app.kubernetes.validator import validate_manifests
from app.schemas.manifests import (
    ManifestGenerateRequest,
    ManifestGenerateResponse,
    ManifestResource,
    ManifestValidateRequest,
    ManifestValidateResponse,
    ValidationResultResponse,
)

router = APIRouter(prefix="/manifests", tags=["Manifests"])
logger = get_logger(__name__)


@router.post("/validate", response_model=ManifestValidateResponse)
async def validate(request: ManifestValidateRequest) -> ManifestValidateResponse:
    """
    Validate Kubernetes YAML manifests.

    Runs kubeconform schema validation and structural checks.
    Returns errors, warnings, and suggestions.
    Does not apply any changes to the cluster.
    """
    result = await validate_manifests(request.yaml_content)
    return ManifestValidateResponse(
        validation=ValidationResultResponse(**result.to_dict())
    )


@router.post("/generate", response_model=ManifestGenerateResponse)
async def generate(request: ManifestGenerateRequest) -> ManifestGenerateResponse:
    """
    Generate Kubernetes manifests for an application.

    Uses the LangGraph agent workflow internally.
    Returns manifests and their validation results.
    Does not deploy anything — approval required for deployment.
    """
    from app.agents.state import make_initial_state, AppContext, ClusterContext
    from app.agents.nodes.manifest_generator import manifest_generator_node
    from app.agents.nodes.manifest_validator import manifest_validator_node
    from app.rag.retrieval.retriever import retrieve
    import uuid

    # Build state
    state = make_initial_state(
        conversation_id=str(uuid.uuid4()),
        workflow_id=str(uuid.uuid4()),
        user_request=f"Generate Kubernetes manifests for {request.app_name}",
    )

    state["intent"] = "manifest_generation"
    state["intent_entities"] = {
        "app_name": request.app_name,
        "image": request.image,
        "namespace": request.namespace,
        "replicas": request.replicas,
    }
    state["application_context"] = AppContext(
        workspace_id=None,
        workspace_path=None,
        app_type=request.app_type,
        detected_port=request.port,
        detected_health_path=request.health_path,
        dockerfile_present=False,
        env_var_names=request.env_var_names,
        assumptions=[],
        unknowns=[],
    )
    state["cluster_context"] = ClusterContext(
        kubeconfig_path="",
        context_name="",
        cluster_name="",
        server_version=None,
        namespace=request.namespace,
    )

    # Retrieve relevant docs
    try:
        docs = await retrieve(
            query=f"kubernetes deployment {request.app_type or ''} best practices",
            top_k=5,
        )
        from app.agents.state import RetrievedDocument
        state["retrieved_documents"] = [
            RetrievedDocument(
                document_id=d.document_id,
                source_path=d.source_path,
                source_url=d.source_url,
                document_name=d.document_name,
                doc_type=d.doc_type,
                section=d.section,
                version=d.version,
                content=d.content,
                rrf_score=d.rrf_score,
            )
            for d in docs
        ]
    except Exception:
        pass

    # Generate
    gen_result = await manifest_generator_node(state)
    state = {**state, **gen_result}

    if state.get("error_details"):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=500,
            detail=state["error_details"].get("message", "Manifest generation failed"),
        )

    # Validate
    val_result = await manifest_validator_node(state)
    state = {**state, **val_result}

    manifests = state.get("generated_manifests", [])
    validation = state.get("validation_results", {})
    combined_hash = state.get("combined_manifest_hash", "")

    return ManifestGenerateResponse(
        manifests=[ManifestResource(**m) for m in manifests],
        combined_hash=combined_hash,
        validation=ValidationResultResponse(
            passed=validation.get("passed", False),
            kubeconform_passed=validation.get("kubeconform_passed", True),
            policy_passed=validation.get("policy_passed", True),
            errors=validation.get("errors", []),
            warnings=validation.get("warnings", []),
            suggestions=validation.get("suggestions", []),
        ),
    )
