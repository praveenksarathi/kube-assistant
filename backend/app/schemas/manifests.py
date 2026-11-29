"""Pydantic schemas for manifest generation and validation endpoints."""

from typing import List, Optional
from pydantic import BaseModel


class ManifestGenerateRequest(BaseModel):
    app_name: str
    image: str
    port: int = 8000
    namespace: str = "dev"
    replicas: int = 1
    app_type: Optional[str] = None
    health_path: Optional[str] = None
    env_var_names: List[str] = []


class ManifestResource(BaseModel):
    resource_kind: str
    resource_name: str
    namespace: str
    yaml_content: str
    content_hash: str


class ValidationResultResponse(BaseModel):
    passed: bool
    kubeconform_passed: bool
    policy_passed: bool
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]


class ManifestValidateRequest(BaseModel):
    yaml_content: str


class ManifestValidateResponse(BaseModel):
    validation: ValidationResultResponse


class ManifestGenerateResponse(BaseModel):
    manifests: List[ManifestResource]
    combined_hash: str
    validation: ValidationResultResponse
