import { useEffect, useRef } from 'react'
import { Bot } from 'lucide-react'
import type { Message } from '../../types/chat'
import { MessageBubble } from './MessageBubble'
import { ChatInput } from './ChatInput'

interface ChatPanelProps {
  messages: Message[]
  isStreaming: boolean
  error: string | null
  onSend: (message: string) => void
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center h-full gap-4 text-center px-8">
      <div className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center">
        <Bot size={32} className="text-primary" />
      </div>
      <div>
        <h2 className="text-lg font-semibold text-foreground mb-1">Kube Assistant</h2>
        <p className="text-sm text-muted-foreground max-w-md">
          Ask me anything about Kubernetes — deployments, troubleshooting, manifests, scaling, and more.
          Everything runs locally on your GPU.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-2 w-full max-w-md mt-2">
        {[
          'What is the difference between a Deployment and a StatefulSet?',
          'How do I configure a readiness probe?',
          'Why is my pod stuck in CrashLoopBackOff?',
        ].map(prompt => (
          <div key={prompt}
            className="text-xs text-left px-3 py-2 rounded-lg border border-border
                       text-muted-foreground bg-card">
            "{prompt}"
          </div>
        ))}
      </div>
    </div>
  )
}

export function ChatPanel({ messages, isStreaming, error, onSend }: ChatPanelProps) {
  const bottomRef = useRef<HTMLDivElement>(null)

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <EmptyState />
        ) : (
          <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
            {messages.map(msg => (
              <MessageBubble key={msg.id} message={msg} />
            ))}
            {error && (
              <div className="rounded-lg border border-destructive/50 bg-destructive/10
                              px-4 py-3 text-sm text-destructive">
                {error}
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Input */}
      <ChatInput onSend={onSend} disabled={isStreaming} />
    </div>
  )
}
