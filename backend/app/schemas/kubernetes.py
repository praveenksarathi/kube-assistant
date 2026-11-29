"""Pydantic schemas for Kubernetes resource endpoints."""

from typing import List, Optional
from pydantic import BaseModel


class ServerVersionResponse(BaseModel):
    git_version: str
    major: str
    minor: str
    platform: str


class ClusterHealthResponse(BaseModel):
    connected: bool
    version: Optional[str] = None
    context: str
    error: Optional[str] = None


class NamespaceSummary(BaseModel):
    name: str
    status: str
    age: str


class NamespaceListResponse(BaseModel):
    namespaces: List[NamespaceSummary]


class PodSummary(BaseModel):
    name: str
    namespace: str
    phase: str
    reason: str
    ready: bool
    restart_count: int
    node: str
    age: str
    containers: List[str]


class PodListResponse(BaseModel):
    namespace: str
    pods: List[PodSummary]


class PodLogsResponse(BaseModel):
    pod_name: str
    namespace: str
    logs: str


class DeploymentSummary(BaseModel):
    name: str
    namespace: str
    desired_replicas: int
    ready_replicas: int
    available_replicas: int
    updated_replicas: int
    age: str
    images: List[str]


class DeploymentListResponse(BaseModel):
    namespace: str
    deployments: List[DeploymentSummary]


class ServicePort(BaseModel):
    name: str
    port: int
    target_port: str
    protocol: str


class ServiceSummary(BaseModel):
    name: str
    namespace: str
    type: str
    cluster_ip: str
    ports: List[ServicePort]
    age: str


class ServiceListResponse(BaseModel):
    namespace: str
    services: List[ServiceSummary]


class EventSummary(BaseModel):
    name: str
    namespace: str
    type: str
    reason: str
    message: str
    object: str
    count: int
    age: str


class EventListResponse(BaseModel):
    namespace: str
    events: List[EventSummary]


class IngressRule(BaseModel):
    host: str
    paths: List[str]


class IngressSummary(BaseModel):
    name: str
    namespace: str
    rules: List[IngressRule]
    age: str


class IngressListResponse(BaseModel):
    namespace: str
    ingresses: List[IngressSummary]
