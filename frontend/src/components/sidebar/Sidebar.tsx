import { useEffect } from 'react'
import { PlusCircle, MessageSquare, Trash2 } from 'lucide-react'
import type { ConversationListItem } from '../../types/chat'
import { ConnectionIndicator } from '../status/ConnectionIndicator'
import { ModelStatus } from '../status/ModelStatus'

interface SidebarProps {
  conversations: ConversationListItem[]
  currentConversationId: string | null
  onNewConversation: () => void
  onSelectConversation: (id: string) => void
  onDeleteConversation: (id: string) => void
  onLoad: () => void
}

export function Sidebar({
  conversations,
  currentConversationId,
  onNewConversation,
  onSelectConversation,
  onDeleteConversation,
  onLoad,
}: SidebarProps) {
  useEffect(() => {
    onLoad()
  }, [onLoad])

  return (
    <div className="flex flex-col h-full bg-card border-r border-border w-64 flex-shrink-0">
      {/* Header */}
      <div className="p-4 border-b border-border">
        <div className="flex items-center gap-2 mb-3">
          <div className="w-7 h-7 rounded-lg bg-primary flex items-center justify-center text-primary-foreground font-bold text-sm">
            K
          </div>
          <span className="font-semibold text-foreground">Kube Assistant</span>
        </div>
        <ConnectionIndicator />
      </div>

      {/* New conversation button */}
      <div className="p-3">
        <button
          onClick={onNewConversation}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm
                     bg-primary text-primary-foreground hover:bg-primary/90
                     transition-colors font-medium"
        >
          <PlusCircle size={16} />
          New conversation
        </button>
      </div>

      {/* Conversation list */}
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {conversations.length === 0 && (
          <p className="text-xs text-muted-foreground px-2 py-4 text-center">
            No conversations yet.<br />Start a new one above.
          </p>
        )}
        {conversations.map(conv => (
          <div
            key={conv.id}
            className={`group flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer
                        text-sm transition-colors
                        ${currentConversationId === conv.id
                          ? 'bg-accent text-foreground'
                          : 'text-muted-foreground hover:bg-muted hover:text-foreground'}`}
            onClick={() => onSelectConversation(conv.id)}
          >
            <MessageSquare size={14} className="flex-shrink-0" />
            <span className="flex-1 truncate">{conv.title}</span>
            <button
              onClick={e => { e.stopPropagation(); onDeleteConversation(conv.id) }}
              className="opacity-0 group-hover:opacity-100 hover:text-destructive transition-opacity"
            >
              <Trash2 size={13} />
            </button>
          </div>
        ))}
      </div>

      {/* Footer — model status */}
      <div className="border-t border-border">
        <ModelStatus />
      </div>
    </div>
  )
}
