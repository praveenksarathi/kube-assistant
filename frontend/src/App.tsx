import { useCallback } from 'react'
import { Sidebar } from './components/sidebar/Sidebar'
import { ChatPanel } from './components/chat/ChatPanel'
import { useChat } from './hooks/useChat'

export default function App() {
  const {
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
  } = useChat()

  return (
    <div className="flex h-screen bg-background text-foreground overflow-hidden">
      <Sidebar
        conversations={conversations}
        currentConversationId={currentConversationId}
        onNewConversation={startNewConversation}
        onSelectConversation={loadConversation}
        onDeleteConversation={removeConversation}
        onLoad={loadConversations}
      />
      <main className="flex-1 overflow-hidden">
        <ChatPanel
          messages={messages}
          isStreaming={isStreaming}
          error={error}
          onSend={sendMessage}
        />
      </main>
    </div>
  )
}
