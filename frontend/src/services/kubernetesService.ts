import { apiFetch } from './api'

export interface ClusterHealth {
  connected: boolean
  version: string | null
  context: string
  error: string | null
}

export interface Namespace {
  name: string
  status: string
  age: string
}

export interface Pod {
  name: string
  namespace: string
  phase: string
  reason: string
  ready: boolean
  restart_count: number
  node: string
  age: string
  containers: string[]
}

export interface Deployment {
  name: string
  namespace: string
  desired_replicas: number
  ready_replicas: number
  available_replicas: number
  updated_replicas: number
  age: string
  images: string[]
}

export interface KubeEvent {
  name: string
  namespace: string
  type: string
  reason: string
  message: string
  object: string
  count: number
  age: string
}

export const kubernetesService = {
  async getHealth(): Promise<ClusterHealth> {
    return apiFetch('/api/v1/kubernetes/health')
  },
  async getNamespaces(): Promise<{ namespaces: Namespace[] }> {
    return apiFetch('/api/v1/kubernetes/namespaces')
  },
  async getPods(namespace: string): Promise<{ pods: Pod[] }> {
    return apiFetch(`/api/v1/kubernetes/pods?namespace=${namespace}`)
  },
  async getDeployments(namespace: string): Promise<{ deployments: Deployment[] }> {
    return apiFetch(`/api/v1/kubernetes/deployments?namespace=${namespace}`)
  },
  async getEvents(namespace: string): Promise<{ events: KubeEvent[] }> {
    return apiFetch(`/api/v1/kubernetes/events?namespace=${namespace}`)
  },
  async getPodLogs(namespace: string, podName: string, tail = 100): Promise<{ logs: string }> {
    return apiFetch(`/api/v1/kubernetes/pods/${podName}/logs?namespace=${namespace}&tail=${tail}`)
  },
}
