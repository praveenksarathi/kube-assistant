"""
Application configuration loaded from environment variables.

All settings have documented defaults. No secrets or credentials are hardcoded.
The Ollama base URL is validated to prevent accidental external service calls.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the .env file location regardless of where the process is run from.
# The .env file lives at the project root (one level above backend/).
# We search upward from this file until we find a .env or reach the filesystem root.
def _find_env_file() -> str:
    """Walk up from this file's location to find the .env file."""
    current = Path(__file__).resolve().parent
    for _ in range(6):  # max 6 levels up
        candidate = current / ".env"
        if candidate.exists():
            return str(candidate)
        current = current.parent
    # Fallback: .env in cwd (original behaviour)
    return ".env"


_ENV_FILE = _find_env_file()


# Private IP ranges and localhost patterns that are acceptable Ollama endpoints.
_ALLOWED_OLLAMA_PATTERNS = [
    r"^http://localhost(:\d+)?(/.*)?$",
    r"^http://127\.\d+\.\d+\.\d+(:\d+)?(/.*)?$",
    r"^http://10\.\d+\.\d+\.\d+(:\d+)?(/.*)?$",
    r"^http://172\.(1[6-9]|2\d|3[01])\.\d+\.\d+(:\d+)?(/.*)?$",
    r"^http://192\.168\.\d+\.\d+(:\d+)?(/.*)?$",
    r"^http://host\.docker\.internal(:\d+)?(/.*)?$",
    r"^http://\[::1\](:\d+)?(/.*)?$",  # IPv6 loopback
]


def _is_allowed_ollama_url(url: str) -> bool:
    """Return True if the URL points to a local or private-network address."""
    return any(re.match(pattern, url) for pattern in _ALLOWED_OLLAMA_PATTERNS)


class OllamaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:4b-q4_K_M"
    embed_model: str = "nomic-embed-text"
    llm_context_length: int = 4096
    llm_num_parallel: int = 1
    llm_temperature: float = 0.1

    @field_validator("ollama_base_url")
    @classmethod
    def validate_ollama_url(cls, v: str) -> str:
        v = v.rstrip("/")
        if not _is_allowed_ollama_url(v):
            raise ValueError(
                f"OLLAMA_BASE_URL '{v}' does not point to a local or private-network address. "
                "This application runs fully locally. External AI service URLs are not permitted. "
                "Use http://localhost:11434 or the WSL2/Docker gateway address."
            )
        return v

    @field_validator("llm_num_parallel")
    @classmethod
    def validate_num_parallel(cls, v: int) -> int:
        if v < 1:
            raise ValueError("LLM_NUM_PARALLEL must be at least 1")
        if v > 4:
            raise ValueError(
                "LLM_NUM_PARALLEL > 4 risks VRAM exhaustion on a laptop GPU. "
                "Keep at 1 for the RTX 3070 Laptop."
            )
        return v

    @field_validator("llm_context_length")
    @classmethod
    def validate_context_length(cls, v: int) -> int:
        if v < 512:
            raise ValueError("LLM_CONTEXT_LENGTH must be at least 512 tokens")
        if v > 32768:
            raise ValueError(
                "LLM_CONTEXT_LENGTH > 32768 may exceed VRAM on a laptop GPU. "
                "Start at 4096 and increase only if the VRAM diagnostics confirm headroom."
            )
        return v


class KubernetesSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    kubeconfig_path: str = "./data/assistant-kubeconfig.yaml"
    kubernetes_context: str = "kind-kube-assistant"
    permitted_namespaces_raw: str = "dev,staging"
    kubeconform_schema_dir: str = "./data/schemas"
    deployment_verify_timeout_seconds: int = 120

    @property
    def permitted_namespaces(self) -> List[str]:
        return [ns.strip() for ns in self.permitted_namespaces_raw.split(",") if ns.strip()]

    @field_validator("deployment_verify_timeout_seconds")
    @classmethod
    def validate_timeout(cls, v: int) -> int:
        if v < 30:
            raise ValueError("DEPLOYMENT_VERIFY_TIMEOUT_SECONDS must be at least 30")
        return v

    model_config = SettingsConfigDict(
        env_prefix="",
        extra="ignore",
        populate_by_name=True,
    )


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./data/sqlite/kube_assistant.db"


class QdrantSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "kube_assistant_docs"


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"
    log_format: str = "console"
    environment: str = "development"

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v.upper() not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}")
        return v.upper()

    @field_validator("log_format")
    @classmethod
    def validate_log_format(cls, v: str) -> str:
        if v not in {"json", "console"}:
            raise ValueError("LOG_FORMAT must be 'json' or 'console'")
        return v


class SecuritySettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    approval_token_expiry_minutes: int = 30
    max_manifest_retry: int = 2

    @field_validator("approval_token_expiry_minutes")
    @classmethod
    def validate_expiry(cls, v: int) -> int:
        if v < 5:
            raise ValueError("APPROVAL_TOKEN_EXPIRY_MINUTES must be at least 5")
        return v


class RagSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    rag_top_k_final: int = 8
    rag_version_filter: bool = True


class Settings(BaseSettings):
    """
    Root settings object. All configuration for the application is here.
    Loaded from environment variables and the .env file.
    """

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Flatten all sub-settings as fields — pydantic-settings handles env var mapping.
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:4b-q4_K_M"
    embed_model: str = "nomic-embed-text"
    llm_context_length: int = 4096
    llm_num_parallel: int = 1
    llm_temperature: float = 0.1

    kubeconfig_path: str = "./data/assistant-kubeconfig.yaml"
    kubernetes_context: str = "kind-kube-assistant"
    permitted_namespaces_raw: str = "dev,staging"
    kubeconform_schema_dir: str = "./data/schemas"
    deployment_verify_timeout_seconds: int = 120

    database_url: str = "sqlite+aiosqlite:///./data/sqlite/kube_assistant.db"

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "kube_assistant_docs"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    log_level: str = "INFO"
    log_format: str = "console"
    environment: str = "development"

    approval_token_expiry_minutes: int = 30
    max_manifest_retry: int = 2

    rag_top_k_final: int = 8
    rag_version_filter: bool = True

    # --- Computed properties ---

    @property
    def permitted_namespaces(self) -> List[str]:
        return [ns.strip() for ns in self.permitted_namespaces_raw.split(",") if ns.strip()]

    @property
    def is_development(self) -> bool:
        return self.environment == "development"

    # --- Validators ---

    @field_validator("ollama_base_url")
    @classmethod
    def validate_ollama_url(cls, v: str) -> str:
        v = v.rstrip("/")
        if not _is_allowed_ollama_url(v):
            raise ValueError(
                f"OLLAMA_BASE_URL '{v}' does not point to a local or private-network address. "
                "External AI service URLs are not permitted. "
                "Use http://localhost:11434 or the Docker gateway address."
            )
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v.upper() not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}")
        return v.upper()

    @field_validator("log_format")
    @classmethod
    def validate_log_format(cls, v: str) -> str:
        if v not in {"json", "console"}:
            raise ValueError("LOG_FORMAT must be 'json' or 'console'")
        return v

    @field_validator("llm_num_parallel")
    @classmethod
    def validate_num_parallel(cls, v: int) -> int:
        if v < 1:
            raise ValueError("LLM_NUM_PARALLEL must be at least 1")
        return v

    @model_validator(mode="after")
    def validate_cross_field(self) -> "Settings":
        # Warn (not fail) if context length is high — VRAM may not support it.
        if self.llm_context_length > 8192 and self.environment != "test":
            import warnings
            warnings.warn(
                f"LLM_CONTEXT_LENGTH={self.llm_context_length} is high. "
                "Ensure VRAM diagnostics confirm sufficient headroom before increasing beyond 8192.",
                stacklevel=2,
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached Settings instance. Called once at startup."""
    return Settings()
