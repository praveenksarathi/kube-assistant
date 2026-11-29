"""Application exception hierarchy."""


class KubeAssistantError(Exception):
    """Base class for all application exceptions."""
    pass


class ConfigurationError(KubeAssistantError):
    """Invalid or missing configuration."""
    pass


class OllamaUnavailableError(KubeAssistantError):
    """Ollama service is not reachable."""
    pass


class QdrantUnavailableError(KubeAssistantError):
    """Qdrant service is not reachable."""
    pass


class KubernetesError(KubeAssistantError):
    """Kubernetes API error."""
    pass


class KubernetesUnreachableError(KubernetesError):
    """Kubernetes cluster is not reachable."""
    pass


class NamespaceNotPermittedError(KubeAssistantError):
    """Requested namespace is not in the permitted list."""
    pass


class ApprovalError(KubeAssistantError):
    """Approval validation failed."""
    pass


class ApprovalTokenExpiredError(ApprovalError):
    """Approval token has expired."""
    pass


class ApprovalTokenInvalidError(ApprovalError):
    """Approval token is invalid or does not match."""
    pass


class ManifestValidationError(KubeAssistantError):
    """Manifest failed validation."""
    pass


class SensitiveContentError(KubeAssistantError):
    """Document contains sensitive content and cannot be ingested."""
    pass


class WorkspaceNotFoundError(KubeAssistantError):
    """Workspace not found."""
    pass


class ConversationNotFoundError(KubeAssistantError):
    """Conversation not found."""
    pass


class DeploymentNotFoundError(KubeAssistantError):
    """Deployment record not found."""
    pass
