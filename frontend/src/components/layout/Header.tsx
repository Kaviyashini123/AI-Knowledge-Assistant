import {
  PanelLeftOpen,
  Sun,
  Moon,
  Sparkles,
  MessageSquare,
  Database,
} from 'lucide-react'

import { useTheme } from '../../context/ThemeContext'
import { useSettings } from '../../context/SettingsContext'
import type { WorkspacePage } from './Sidebar'

interface HeaderProps {
  activePage: WorkspacePage
  sidebarOpen: boolean
  onOpenSidebar: () => void
}

const pageTitles: Record<WorkspacePage, string> = {
  chat: 'AI Assistant',
  documents: 'Knowledge Base',
  insights: 'Agent Insights',
  settings: 'Settings',
}

const modeConfig = {
  auto: {
    label: 'Agentic mode',
    icon: Sparkles,
  },
  general: {
    label: 'General Chat',
    icon: MessageSquare,
  },
  rag: {
    label: 'Document Q&A',
    icon: Database,
  },
}

export default function Header({
  activePage,
  sidebarOpen,
  onOpenSidebar,
}: HeaderProps) {
  const { theme, toggleTheme } = useTheme()
  const { settings } = useSettings()

  const currentMode = modeConfig[settings.chatMode]
  const ModeIcon = currentMode.icon

  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-[var(--border)] px-4 md:px-6">

      <div className="flex items-center gap-3">

        {!sidebarOpen && (
          <button
            onClick={onOpenSidebar}
            aria-label="Open sidebar"
            className="rounded-lg p-2 hover:bg-[var(--surface-hover)]"
          >
            <PanelLeftOpen size={21} />
          </button>
        )}

        <h2 className="text-sm font-semibold md:text-base">
          {pageTitles[activePage]}
        </h2>

      </div>

      <div className="flex items-center gap-3">

        <div className="hidden items-center gap-2 rounded-lg bg-[var(--accent-soft)] px-3 py-2 text-xs font-medium text-[var(--accent-text)] sm:flex">

          <ModeIcon size={15} />

          {currentMode.label}

        </div>

        <button
          onClick={toggleTheme}
          aria-label="Toggle color theme"
          className="rounded-lg p-2 text-[var(--text-secondary)] transition hover:bg-[var(--surface-hover)]"
        >
          {theme === 'dark' ? (
            <Sun size={20} />
          ) : (
            <Moon size={20} />
          )}
        </button>

      </div>

    </header>
  )
}