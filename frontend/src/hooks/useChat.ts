import { useState, useCallback, useRef } from 'react'
import type { Message, ConversationListItem } from '../types/chat'
import { sendChatMessage, parseSSEChunk, getConversations, getConversation, deleteConversation } from '../services/chatService'

interface UseChatReturn {
  messages: Message[]
  conversations: ConversationListItem[]
  currentConversationId: string | null
  isStreaming: boolean
  error: string | null
  sendMessage: (text: string) => Promise<void>
  loadConversation: (id: string) => Promise<void>
  startNewConversation: () => void
  loadConversations: () => Promise<void>
  removeConversation: (id: string) => Promise<void>
}

export function useChat(): UseChatReturn {
  const [messages, setMessages] = useState<Message[]>([])
  const [conversations, setConversations] = useState<ConversationListItem[]>([])
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const streamingMessageId = useRef<string | null>(null)
  const decoder = useRef(new TextDecoder())

  const loadConversations = useCallback(async () => {
    try {
      const list = await getConversations()
      setConversations(list)
    } catch (e) {
      console.error('Failed to load conversations', e)
    }
  }, [])

  const loadConversation = useCallback(async (id: string) => {
    try {
      const conv = await getConversation(id)
      setCurrentConversationId(id)
      setMessages(conv.messages)
    } catch (e) {
      setError('Failed to load conversation')
    }
  }, [])

  const startNewConversation = useCallback(() => {
    setCurrentConversationId(null)
    setMessages([])
    setError(null)
  }, [])

  const removeConversation = useCallback(async (id: string) => {
    await deleteConversation(id)
    setConversations(prev => prev.filter(c => c.id !== id))
    if (currentConversationId === id) {
      startNewConversation()
    }
  }, [currentConversationId, startNewConversation])

  const sendMessage = useCallback(async (text: string) => {
    if (isStreaming) return
    setError(null)

    // Add user message immediately
    const userMsg: Message = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: text,
      created_at: new Date().toISOString(),
    }
    setMessages(prev => [...prev, userMsg])

    // Placeholder for streaming assistant message
    const assistantMsgId = `assistant-${Date.now()}`
    streamingMessageId.current = assistantMsgId
    const assistantMsg: Message = {
      id: assistantMsgId,
      role: 'assistant',
      content: '',
      created_at: new Date().toISOString(),
      isStreaming: true,
    }
    setMessages(prev => [...prev, assistantMsg])
    setIsStreaming(true)

    let resolvedConversationId = currentConversationId

    try {
      const reader = await sendChatMessage(
        { message: text, conversation_id: currentConversationId ?? undefined },
        (id) => {
          resolvedConversationId = id
          setCurrentConversationId(id)
        },
      )

      if (!reader) throw new Error('No response stream')

      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.current.decode(value, { stream: true })

        // Process complete SSE events (terminated by double newline)
        const parts = buffer.split('\n\n')
        buffer = parts.pop() ?? ''

        for (const part of parts) {
          if (!part.trim()) continue
          const events = parseSSEChunk(part + '\n\n')

          for (const { event, data } of events) {
            const d = data as Record<string, unknown>

            if (event === 'token') {
              const token = (d.content as string) ?? ''
              setMessages(prev => prev.map(m =>
                m.id === assistantMsgId
                  ? { ...m, content: m.content + token }
                  : m
              ))
            } else if (event === 'approval_required') {
              // Attach approval data to the streaming message
              setMessages(prev => prev.map(m =>
                m.id === assistantMsgId
                  ? { ...m, approvalData: d as unknown as import('../types/chat').ApprovalData, isStreaming: false }
                  : m
              ))
            } else if (event === 'done') {
              setMessages(prev => prev.map(m =>
                m.id === assistantMsgId ? { ...m, isStreaming: false } : m
              ))
              // Refresh conversation list
              await loadConversations()
            } else if (event === 'error') {
              setError((d.message as string) ?? 'An error occurred')
              setMessages(prev => prev.map(m =>
                m.id === assistantMsgId
                  ? { ...m, content: (d.message as string) ?? 'Error', isStreaming: false }
                  : m
              ))
            }
          }
        }
      }
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Failed to send message'
      setError(msg)
      setMessages(prev => prev.map(m =>
        m.id === assistantMsgId
          ? { ...m, content: `Error: ${msg}`, isStreaming: false }
          : m
      ))
    } finally {
      setIsStreaming(false)
      streamingMessageId.current = null
    }
  }, [isStreaming, currentConversationId, loadConversations])

  return {
    messages,
    conversations,
    currentConversationId,
    isStreaming,
    error,
    sendMessage,
    loadConversation,
    startNewConversation,
    loadConversations,
    removeConversation,
  }
}
