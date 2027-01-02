import {
  Sparkles,
  Plus,
  MessageSquare,
  Database,
  Activity,
  Settings,
  PanelLeftClose,
  X,
  Trash2,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react'

import type {
  ConversationListItem,
} from '../../types/conversation'

export type WorkspacePage =
  | 'chat'
  | 'documents'
  | 'insights'
  | 'settings'

interface SidebarProps {
  activePage: WorkspacePage
  conversations: ConversationListItem[]
  activeConversationId: string | null
  isLoading: boolean
  isBusy: boolean
  error: string
  onNavigate: (page: WorkspacePage) => void
  onNewChat: () => void
  onSelectConversation: (id: string) => void
  onDeleteConversation: (id: string) => void
  onRefresh: () => void
  onClose: () => void
}

const navigation = [
  { id: 'chat', label: 'AI Assistant', icon: MessageSquare },
  { id: 'documents', label: 'Knowledge Base', icon: Database },
  { id: 'insights', label: 'Agent Insights', icon: Activity },
  { id: 'settings', label: 'Settings', icon: Settings },
] as const

export default function Sidebar({
  activePage,
  conversations,
  activeConversationId,
  isLoading,
  isBusy,
  error,
  onNavigate,
  onNewChat,
  onSelectConversation,
  onDeleteConversation,
  onRefresh,
  onClose,
}: SidebarProps) {
  return (
    <aside className="flex h-full w-72 shrink-0 flex-col border-r border-[var(--border)] bg-[var(--sidebar)] p-4">

      <div className="mb-8 flex shrink-0 items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-600 text-white">
          <Sparkles size={23} />
        </div>

        <div className="flex-1">
          <h1 className="text-lg font-bold tracking-tight">
            Nexus AI
          </h1>
          <p className="text-[10px] tracking-widest text-[var(--text-secondary)]">
            KNOWLEDGE WORKSPACE
          </p>
        </div>

        <button
          onClick={onClose}
          aria-label="Close sidebar"
          className="rounded-lg p-2 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
        >
          <PanelLeftClose size={18} className="hidden md:block" />
          <X size={18} className="md:hidden" />
        </button>
      </div>

      <button
        onClick={onNewChat}
        disabled={isBusy}
        className="mb-8 flex shrink-0 items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-3 text-sm font-medium text-white transition hover:bg-violet-500 disabled:opacity-40"
      >
        <Plus size={19} />
        New conversation
      </button>

      <p className="mb-3 px-2 text-[10px] font-semibold tracking-widest text-[var(--text-secondary)]">
        WORKSPACE
      </p>

      <nav className="shrink-0 space-y-1">
        {navigation.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => onNavigate(id)}
            disabled={isBusy}
            aria-current={activePage === id ? 'page' : undefined}
            className={`flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm transition disabled:opacity-50 ${
              activePage === id
                ? 'bg-[var(--accent-soft)] text-[var(--accent-text)]'
                : 'text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]'
            }`}
          >
            <Icon size={18} />
            {label}
          </button>
        ))}
      </nav>

      <div className="mt-8 flex min-h-0 flex-1 flex-col">

        <div className="mb-3 flex items-center justify-between px-2">
          <p className="text-[10px] font-semibold tracking-widest text-[var(--text-secondary)]">
            RECENT CONVERSATIONS
          </p>

          <button
            onClick={onRefresh}
            disabled={isLoading || isBusy}
            aria-label="Refresh conversations"
            className="rounded-md p-1 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] disabled:opacity-40"
          >
            <RefreshCw
              size={14}
              className={isLoading ? 'animate-spin' : ''}
            />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-1 overflow-y-auto">

          {error && (
            <p role="alert" className="px-2 py-3 text-xs text-red-500">
              {error}
            </p>
          )}

          {isLoading && conversations.length === 0 && (
            <div className="flex items-center justify-center gap-2 py-5 text-xs text-[var(--text-secondary)]">
              <LoaderCircle size={15} className="animate-spin" />
              Loading conversations...
            </div>
          )}

          {!isLoading && !error && conversations.length === 0 && (
            <div className="rounded-xl border border-dashed border-[var(--border)] p-4 text-center">
              <MessageSquare
                size={20}
                className="mx-auto mb-2 text-[var(--text-secondary)]"
              />
              <p className="text-xs text-[var(--text-secondary)]">
                Your conversations will appear here.
              </p>
            </div>
          )}

          {conversations.map(conversation => {
            const selected =
              activePage === 'chat' &&
              activeConversationId === conversation.conversation_id

            return (
              <div
                key={conversation.conversation_id}
                className={`group flex items-center rounded-lg transition ${
                  selected
                    ? 'bg-[var(--accent-soft)] text-[var(--accent-text)]'
                    : 'hover:bg-[var(--surface-hover)]'
                }`}
              >
                <button
                  onClick={() =>
                    onSelectConversation(conversation.conversation_id)
                  }
                  disabled={isBusy}
                  title={conversation.title}
                  aria-current={selected ? 'true' : undefined}
                  className="flex min-w-0 flex-1 items-center gap-2 px-3 py-3 text-left disabled:opacity-50"
                >
                  <MessageSquare
                    size={15}
                    className="shrink-0 text-[var(--text-secondary)]"
                  />

                  <span className="truncate text-xs">
                    {conversation.title}
                  </span>
                </button>

                <button
                  onClick={() =>
                    onDeleteConversation(conversation.conversation_id)
                  }
                  disabled={isBusy}
                  aria-label={`Delete ${conversation.title}`}
                  className="mr-1 rounded-md p-2 text-[var(--text-secondary)] hover:bg-red-500/10 hover:text-red-500 disabled:opacity-40"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            )
          })}
        </div>
      </div>

      <div className="mt-4 flex shrink-0 items-center gap-3 border-t border-[var(--border)] pt-4">
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--accent-soft)] font-semibold text-[var(--accent-text)]">
          K
        </div>

        <div>
          <p className="text-sm font-medium">My workspace</p>
          <p className="text-xs text-[var(--text-secondary)]">
            Local environment
          </p>
        </div>
      </div>

    </aside>
  )
}