import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from 'react'

import Sidebar from './Sidebar'
import type { WorkspacePage } from './Sidebar'
import Header from './Header'

import ChatPage from '../../pages/ChatPage'
import DocumentsPage from '../../pages/DocumentsPage'
import AgentInsightsPage from '../../pages/AgentInsightsPage'
import SettingsPage from '../../pages/SettingsPage'

import { useSettings } from '../../context/SettingsContext'

import {
  getConversations,
  deleteConversation,
} from '../../services/conversationService'

import { getApiError } from '../../services/api'

import type {
  ConversationListItem,
} from '../../types/conversation'

import type { ChatMessage } from '../../types/chat'

const STORAGE_KEY = 'nexus-active-conversation'

export default function AppLayout() {
  const { settings, resetSettings } = useSettings()

  const memoryEnabled =
    settings.chatMode === 'auto' &&
    settings.enableMemory

  const [sidebarOpen, setSidebarOpen] = useState(
    () => window.innerWidth >= 768,
  )

  const [activePage, setActivePage] =
    useState<WorkspacePage>('chat')

  const [conversations, setConversations] =
    useState<ConversationListItem[]>([])

  const [activeConversationId, setActiveConversationId] =
    useState<string | null>(
      () => localStorage.getItem(STORAGE_KEY),
    )

  const [initialConversationId, setInitialConversationId] =
    useState<string | null>(
      () => localStorage.getItem(STORAGE_KEY),
    )

  const [chatKey, setChatKey] = useState(0)

  const [isLoading, setIsLoading] = useState(true)

  const [isChatBusy, setIsChatBusy] = useState(false)

  const [isDeleting, setIsDeleting] = useState(false)

  const [error, setError] = useState('')

  const [documentsVisited, setDocumentsVisited] =
    useState(false)

  const [insightsVisited, setInsightsVisited] =
    useState(false)

  const [executions, setExecutions] =
    useState<ChatMessage[]>([])

  const [selectedExecutionId, setSelectedExecutionId] =
    useState<string | null>(null)

  const refreshVersion = useRef(0)

  const isBusy = isChatBusy || isDeleting

  // Retrieve saved conversations.

  const refreshConversations = useCallback(async () => {
    const version = ++refreshVersion.current

    setIsLoading(true)
    setError('')

    try {
      const response = await getConversations()

      if (version !== refreshVersion.current) return

      setConversations(response.conversations)

    } catch (requestError) {
      if (version !== refreshVersion.current) return

      setError(getApiError(requestError))

    } finally {
      if (version === refreshVersion.current) {
        setIsLoading(false)
      }
    }
  }, [])

  // Load conversations when the workspace opens.

  useEffect(() => {
    void refreshConversations()

    return () => {
      refreshVersion.current += 1
    }
  }, [refreshConversations])

  // Preserve the selected saved conversation.

  useEffect(() => {
    if (activeConversationId) {
      localStorage.setItem(
        STORAGE_KEY,
        activeConversationId,
      )
    } else {
      localStorage.removeItem(STORAGE_KEY)
    }
  }, [activeConversationId])

  // Workspace navigation.

  const navigate = (page: WorkspacePage) => {
    if (isBusy) return

    if (page === 'documents') {
      setDocumentsVisited(true)
    }

    if (page === 'insights') {
      setInsightsVisited(true)
    }

    setActivePage(page)

    if (window.innerWidth < 768) {
      setSidebarOpen(false)
    }
  }

  // Start a new conversation using the selected mode.

  const newChat = () => {
    if (isBusy) return

    setActiveConversationId(null)
    setInitialConversationId(null)

    setChatKey(previous => previous + 1)

    navigate('chat')
  }

  // Restore a saved conversation.
  // Saved conversations require Agentic mode and memory.

  const selectConversation = (id: string) => {
    if (isBusy) return

    if (!memoryEnabled) {
      resetSettings()
    }

    if (id !== activeConversationId) {
      setActiveConversationId(id)
      setInitialConversationId(id)

      setChatKey(previous => previous + 1)
    }

    navigate('chat')
  }

  // Update the conversation sidebar.

  const handleConversationUpdated = useCallback(
    (id: string) => {
      setActiveConversationId(id)

      void refreshConversations()
    },
    [refreshConversations],
  )

  // Record actual agent execution metadata.

  const handleExecutionRecorded = useCallback(
    (message: ChatMessage) => {
      if (!message.agentMetadata) return

      setExecutions(previous => {
        const alreadyExists = previous.some(
          item =>
            item.agentMetadata?.request_id ===
            message.agentMetadata?.request_id,
        )

        if (alreadyExists) return previous

        return [message, ...previous]
      })

      setSelectedExecutionId(message.id)
    },
    [],
  )

  // Open diagnostics for a specific AI response.

  const handleViewInsights = (id: string) => {
    if (isBusy) return

    setSelectedExecutionId(id)

    navigate('insights')
  }

  // Delete a saved conversation.

  const handleDeleteConversation = async (id: string) => {
    if (isBusy) return

    const conversation = conversations.find(
      item => item.conversation_id === id,
    )

    const confirmed = window.confirm(
      `Delete "${conversation?.title ?? 'this conversation'}"? This cannot be undone.`,
    )

    if (!confirmed) return

    setIsDeleting(true)
    setError('')

    try {
      await deleteConversation(id)

      if (activeConversationId === id) {
        setActiveConversationId(null)
        setInitialConversationId(null)

        setChatKey(previous => previous + 1)

        setActivePage('chat')
      }

      await refreshConversations()

    } catch (requestError) {
      setError(getApiError(requestError))

    } finally {
      setIsDeleting(false)
    }
  }

  return (
    <div className="flex h-dvh overflow-hidden bg-[var(--background)] text-[var(--text-primary)]">

      {/* Workspace sidebar */}

      {sidebarOpen && (
        <>
          <button
            aria-label="Dismiss sidebar"
            onClick={() => setSidebarOpen(false)}
            className="fixed inset-0 z-30 bg-black/50 md:hidden"
          />

          <div className="fixed inset-y-0 left-0 z-40 md:relative md:z-auto">

            <Sidebar
              activePage={activePage}
              conversations={conversations}
              activeConversationId={
                memoryEnabled
                  ? activeConversationId
                  : null
              }
              isLoading={isLoading}
              isBusy={isBusy}
              error={error}
              onNavigate={navigate}
              onNewChat={newChat}
              onSelectConversation={selectConversation}
              onDeleteConversation={handleDeleteConversation}
              onRefresh={refreshConversations}
              onClose={() => setSidebarOpen(false)}
            />

          </div>
        </>
      )}

      {/* Main workspace */}

      <main className="flex min-w-0 flex-1 flex-col">

        {/* Workspace header */}

        <Header
          activePage={activePage}
          sidebarOpen={sidebarOpen}
          onOpenSidebar={() => setSidebarOpen(true)}
        />

        {/* AI Assistant */}

        <div
          className={
            activePage === 'chat'
              ? 'flex min-h-0 flex-1 flex-col'
              : 'hidden'
          }
        >

          <ChatPage
            key={chatKey}
            initialConversationId={initialConversationId}
            onConversationUpdated={handleConversationUpdated}
            onBusyChange={setIsChatBusy}
            onAttach={() => navigate('documents')}
            onExecutionRecorded={handleExecutionRecorded}
            onViewInsights={handleViewInsights}
            disabled={isDeleting}
          />

        </div>

        {/* Knowledge Base */}

        {documentsVisited && (
          <div
            className={
              activePage === 'documents'
                ? 'flex min-h-0 flex-1 flex-col'
                : 'hidden'
            }
          >

            <DocumentsPage />

          </div>
        )}

        {/* Agent Insights */}

        {insightsVisited && (
          <div
            className={
              activePage === 'insights'
                ? 'flex min-h-0 flex-1 flex-col'
                : 'hidden'
            }
          >

            <AgentInsightsPage
              executions={executions}
              selectedExecutionId={selectedExecutionId}
              onSelectExecution={setSelectedExecutionId}
              onOpenChat={() => navigate('chat')}
            />

          </div>
        )}

        {/* Settings */}

        {activePage === 'settings' && (
          <div className="flex min-h-0 flex-1 flex-col">

            <SettingsPage />

          </div>
        )}

      </main>

    </div>
  )
}