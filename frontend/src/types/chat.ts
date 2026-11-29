export type MessageRole = 'user' | 'assistant' | 'system'

export interface ApprovalData {
  deployment_id: string
  cluster_context: string
  namespace: string
  resources: Array<{ kind: string; name: string }>
  combined_hash: string
  validation_summary: {
    passed: boolean
    error_count: number
    warning_count: number
  }
  manifests: Array<{ kind: string; name: string; yaml: string }>
}

export interface Message {
  id: string
  role: MessageRole
  content: string
  created_at: string
  metadata?: Record<string, unknown>
  isStreaming?: boolean
  approvalData?: ApprovalData
}

export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
  messages: Message[]
}

export interface ConversationListItem {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export type SSEEventType = 'token' | 'status' | 'approval_required' | 'deployment_complete' | 'error' | 'done'

export interface SSEEvent {
  event: SSEEventType
  data: Record<string, unknown>
}
