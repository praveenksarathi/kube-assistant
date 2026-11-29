import { apiFetch, apiDelete } from './api'
import type { Conversation, ConversationListItem } from '../types/chat'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

export interface ChatRequest {
  message: string
  conversation_id?: string
  workspace_id?: string
  namespace?: string
}

/**
 * Send a chat message and return a ReadableStream for SSE processing.
 * The caller iterates over SSE events from the stream.
 */
export async function sendChatMessage(
  request: ChatRequest,
  onConversationId: (id: string) => void,
): Promise<ReadableStreamDefaultReader<Uint8Array> | null> {
  const response = await fetch(`${BASE_URL}/api/v1/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const error = await response.json().catch(() => ({ message: response.statusText }))
    throw new Error(error.message || `HTTP ${response.status}`)
  }

  // Extract conversation ID from response header
  const conversationId = response.headers.get('X-Conversation-ID')
  if (conversationId) {
    onConversationId(conversationId)
  }

  return response.body?.getReader() ?? null
}

export async function getConversations(): Promise<ConversationListItem[]> {
  const data = await apiFetch<{ conversations: ConversationListItem[] }>('/api/v1/conversations')
  return data.conversations
}

export async function getConversation(id: string): Promise<Conversation> {
  return apiFetch<Conversation>(`/api/v1/conversations/${id}`)
}

export async function deleteConversation(id: string): Promise<void> {
  return apiDelete(`/api/v1/conversations/${id}`)
}

/**
 * Parse SSE lines from a Uint8Array chunk.
 * Returns parsed {event, data} objects.
 */
export function parseSSEChunk(chunk: string): Array<{ event: string; data: unknown }> {
  const events: Array<{ event: string; data: unknown }> = []
  const lines = chunk.split('\n')

  let currentEvent = 'message'
  let currentData = ''

  for (const line of lines) {
    if (line.startsWith('event: ')) {
      currentEvent = line.slice(7).trim()
    } else if (line.startsWith('data: ')) {
      currentData = line.slice(6).trim()
    } else if (line === '' && currentData) {
      try {
        events.push({ event: currentEvent, data: JSON.parse(currentData) })
      } catch {
        events.push({ event: currentEvent, data: { raw: currentData } })
      }
      currentEvent = 'message'
      currentData = ''
    }
  }

  return events
}
