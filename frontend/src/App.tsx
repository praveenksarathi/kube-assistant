import { useState, useCallback } from 'react'
import { MessageSquare, Server, FileText, History } from 'lucide-react'
import { Sidebar } from './components/sidebar/Sidebar'
import { ChatPanel } from './components/chat/ChatPanel'
import { ClusterPage } from './pages/ClusterPage'
import { DocumentsPage } from './pages/DocumentsPage'
import { DeploymentHistoryPage } from './pages/DeploymentHistoryPage'
import { useChat } from './hooks/useChat'

type Page = 'chat' | 'cluster' | 'documents' | 'history'

const NAV_ITEMS: { id: Page; label: string; icon: React.ReactNode }[] = [
  { id: 'chat', label: 'Chat', icon: <MessageSquare size={16} /> },
  { id: 'cluster', label: 'Cluster', icon: <Server size={16} /> },
  { id: 'documents', label: 'Knowledge', icon: <FileText size={16} /> },
  { id: 'history', label: 'History', icon: <History size={16} /> },
]

export default function App() {
  const [page, setPage] = useState<Page>('chat')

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
      {/* Left sidebar — conversations (chat only) */}
      {page === 'chat' && (
        <Sidebar
          conversations={conversations}
          currentConversationId={currentConversationId}
          onNewConversation={startNewConversation}
          onSelectConversation={loadConversation}
          onDeleteConversation={removeConversation}
          onLoad={loadConversations}
        />
      )}

      {/* Main content */}
      <div className="flex flex-1 overflow-hidden">
        {/* Nav rail */}
        <div className="flex flex-col items-center gap-1 px-2 py-4 border-r border-border bg-card w-14 flex-shrink-0">
          {NAV_ITEMS.map(item => (
            <button
              key={item.id}
              onClick={() => setPage(item.id)}
              title={item.label}
              className={`w-10 h-10 rounded-lg flex items-center justify-center transition-colors
                ${page === item.id
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-muted hover:text-foreground'}`}
            >
              {item.icon}
            </button>
          ))}
        </div>

        {/* Page content */}
        <main className="flex-1 overflow-hidden">
          {page === 'chat' && (
            <ChatPanel
              messages={messages}
              isStreaming={isStreaming}
              error={error}
              onSend={sendMessage}
            />
          )}
          {page === 'cluster' && <ClusterPage />}
          {page === 'documents' && <DocumentsPage />}
          {page === 'history' && <DeploymentHistoryPage />}
        </main>
      </div>
    </div>
  )
}
