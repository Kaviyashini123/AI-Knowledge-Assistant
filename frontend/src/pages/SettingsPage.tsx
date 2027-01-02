import { useCallback, useEffect, useState } from 'react'

import {
  Settings,
  Sun,
  Moon,
  Sparkles,
  MessageSquare,
  Database,
  BrainCircuit,
  Activity,
  RefreshCw,
  RotateCcw,
  Info,
  CheckCircle2,
  AlertCircle,
  LoaderCircle,
} from 'lucide-react'

import { useTheme } from '../context/ThemeContext'
import { useSettings } from '../context/SettingsContext'

import type { ChatMode } from '../types/chat'

type HealthStatus =
  | 'checking'
  | 'healthy'
  | 'unavailable'

const chatModes = [
  {
    id: 'auto',
    title: 'Agentic mode',
    description:
      'Intelligent routing, adaptive retrieval and evidence evaluation.',
    icon: Sparkles,
  },
  {
    id: 'general',
    title: 'General Chat',
    description:
      'Direct AI responses without document retrieval.',
    icon: MessageSquare,
  },
  {
    id: 'rag',
    title: 'Document Q&A',
    description:
      'Answers grounded in your uploaded knowledge base.',
    icon: Database,
  },
] as const

export default function SettingsPage() {
  const { theme, toggleTheme } = useTheme()

  const {
    settings,
    setChatMode,
    setEnableMemory,
    resetSettings,
  } = useSettings()

  const [health, setHealth] =
    useState<HealthStatus>('checking')

  const [lastChecked, setLastChecked] =
    useState<string | null>(null)

  const [serviceName, setServiceName] =
    useState('AI Knowledge Assistant API')

  const checkHealth = useCallback(async (
    signal?: AbortSignal,
  ) => {
    setHealth('checking')

    try {
      const response = await fetch('/health', {
        signal,
        cache: 'no-store',
      })

      if (!response.ok) {
        throw new Error('Backend unavailable')
      }

      const data = await response.json()

      if (signal?.aborted) return

      setHealth(
        data.status === 'healthy'
          ? 'healthy'
          : 'unavailable',
      )

      if (typeof data.service === 'string') {
        setServiceName(data.service)
      }

    } catch {
      if (signal?.aborted) return

      setHealth('unavailable')

    } finally {
      if (!signal?.aborted) {
        setLastChecked(
          new Date().toLocaleTimeString(),
        )
      }
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    void checkHealth(controller.signal)

    return () => controller.abort()
  }, [checkHealth])

  const handleReset = () => {
    const confirmed = window.confirm(
      'Restore default AI workspace preferences? Your documents and conversations will not be deleted.',
    )

    if (confirmed) {
      resetSettings()
    }
  }

  const sectionClass =
    'rounded-2xl border border-[var(--border)] bg-[var(--sidebar)] p-5 md:p-6'

  const iconClass =
    'flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]'

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">

      <div className="mx-auto max-w-5xl space-y-6 px-5 py-7 md:px-8">

        {/* Page heading */}

        <div className="flex flex-wrap items-center justify-between gap-4">

          <div>
            <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
              Settings
            </h1>

            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              Customize your Nexus AI workspace.
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-xl bg-[var(--accent-soft)] px-4 py-3 text-xs font-medium text-[var(--accent-text)]">
            <Settings size={17} />
            Workspace preferences
          </div>

        </div>

        {/* Appearance */}

        <section className={sectionClass}>

          <div className="mb-5 flex items-center gap-3">

            <div className={iconClass}>
              <Sun size={22} />
            </div>

            <div>
              <h2 className="font-semibold">
                Appearance
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Personalize your workspace theme.
              </p>
            </div>

          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">

            {(['dark', 'light'] as const).map(item => {
              const Icon = item === 'dark' ? Moon : Sun
              const selected = theme === item

              return (
                <button
                  key={item}
                  onClick={() => {
                    if (theme !== item) toggleTheme()
                  }}
                  aria-pressed={selected}
                  className={`rounded-xl border p-4 text-left transition ${
                    selected
                      ? 'border-violet-500 bg-[var(--accent-soft)]'
                      : 'border-[var(--border)] hover:border-violet-500/40'
                  }`}
                >

                  {/* Theme preview */}

                  <div
                    className={`mb-4 flex h-24 overflow-hidden rounded-lg border ${
                      item === 'dark'
                        ? 'border-zinc-700 bg-[#111217]'
                        : 'border-zinc-200 bg-[#ffffff]'
                    }`}
                  >

                    <div
                      className={`w-1/4 border-r p-2 ${
                        item === 'dark'
                          ? 'border-zinc-700 bg-[#1c1d25]'
                          : 'border-zinc-200 bg-[#f1f2f6]'
                      }`}
                    >
                      <div className="mb-2 h-3 rounded bg-violet-600" />
                      <div className="mb-2 h-1.5 rounded bg-violet-500/30" />
                      <div className="h-1.5 rounded bg-zinc-400/30" />
                    </div>

                    <div className="flex flex-1 flex-col gap-2 p-3">

                      <div className="h-2 w-1/2 rounded bg-zinc-400/40" />

                      <div className="ml-auto h-4 w-3/4 rounded bg-violet-500/30" />

                      <div className="h-2 w-4/5 rounded bg-zinc-400/30" />

                      <div className="h-2 w-3/5 rounded bg-zinc-400/30" />

                    </div>

                  </div>

                  <div className="flex items-center gap-2">

                    <Icon
                      size={18}
                      className="text-[var(--accent-text)]"
                    />

                    <span className="flex-1 text-sm font-medium">
                      {item === 'dark'
                        ? 'Dark mode'
                        : 'Light mode'}
                    </span>

                    {selected && (
                      <CheckCircle2
                        size={18}
                        className="text-violet-500"
                      />
                    )}

                  </div>

                </button>
              )
            })}

          </div>

        </section>

        {/* AI configuration */}

        <section className={sectionClass}>

          <div className="mb-5 flex items-center gap-3">

            <div className={iconClass}>
              <BrainCircuit size={22} />
            </div>

            <div>
              <h2 className="font-semibold">
                AI configuration
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Choose your preferred response mode.
              </p>
            </div>

          </div>

          <div className="space-y-3">

            {chatModes.map(mode => {
              const Icon = mode.icon
              const selected =
                settings.chatMode === mode.id

              return (
                <button
                  key={mode.id}
                  onClick={() =>
                    setChatMode(mode.id as ChatMode)
                  }
                  aria-pressed={selected}
                  className={`flex w-full items-center gap-4 rounded-xl border p-4 text-left transition ${
                    selected
                      ? 'border-violet-500 bg-[var(--accent-soft)]'
                      : 'border-[var(--border)] hover:border-violet-500/40'
                  }`}
                >

                  <div className={iconClass}>
                    <Icon size={20} />
                  </div>

                  <div className="min-w-0 flex-1">

                    <p className="text-sm font-semibold">
                      {mode.title}
                    </p>

                    <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                      {mode.description}
                    </p>

                  </div>

                  {selected ? (
                    <CheckCircle2
                      size={20}
                      className="shrink-0 text-violet-500"
                    />
                  ) : (
                    <div className="h-5 w-5 shrink-0 rounded-full border border-[var(--border)]" />
                  )}

                </button>
              )
            })}

          </div>

        </section>

        {/* Conversation memory */}

        <section className={sectionClass}>

          <div className="mb-5 flex items-center gap-3">

            <div className={iconClass}>
              <BrainCircuit size={22} />
            </div>

            <div>
              <h2 className="font-semibold">
                Conversation memory
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Manage conversational context.
              </p>
            </div>

          </div>

          <div className="flex items-center gap-4 rounded-xl border border-[var(--border)] p-4">

            <div className="min-w-0 flex-1">

              <p className="text-sm font-medium">
                Enable conversation memory
              </p>

              <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                Allow Nexus AI to use previous messages
                when answering follow-up questions.
              </p>

            </div>

            <button
              role="switch"
              aria-label="Enable conversation memory"
              aria-checked={settings.enableMemory}
              disabled={settings.chatMode !== 'auto'}
              onClick={() =>
                setEnableMemory(
                  !settings.enableMemory,
                )
              }
              className={`relative h-6 w-11 shrink-0 rounded-full transition ${
                settings.enableMemory
                  ? 'bg-violet-600'
                  : 'bg-zinc-500/50'
              } disabled:cursor-not-allowed disabled:opacity-40`}
            >

              <span
                className={`absolute top-1 h-4 w-4 rounded-full bg-white shadow transition-all ${
                  settings.enableMemory
                    ? 'left-6'
                    : 'left-1'
                }`}
              />

            </button>

          </div>

          {settings.chatMode !== 'auto' && (
            <div className="mt-3 flex items-center gap-2 rounded-lg bg-amber-500/10 p-3 text-xs text-amber-500">

              <Info size={16} className="shrink-0" />

              Conversation memory is available only
              in Agentic mode.

            </div>
          )}

          <p className="mt-4 text-xs leading-relaxed text-[var(--text-secondary)]">
            Disabling memory does not delete existing
            saved conversations.
          </p>

        </section>

        {/* Knowledge Base configuration */}

        <section className={sectionClass}>

          <div className="mb-5 flex items-center gap-3">

            <div className={iconClass}>
              <Database size={22} />
            </div>

            <div>
              <h2 className="font-semibold">
                Knowledge Base configuration
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Document processing and retrieval information.
              </p>
            </div>

          </div>

          <div className="divide-y divide-[var(--border)] rounded-xl border border-[var(--border)] px-4">

            {[
              ['Vector database', 'ChromaDB'],
              ['Supported documents', 'PDF, DOCX, TXT'],
              ['Maximum file size', '10 MB'],
              ['Retrieval approach', 'Semantic search'],
              ['Configuration access', 'Read-only'],
            ].map(([label, value]) => (
              <div
                key={label}
                className="flex flex-wrap items-center justify-between gap-3 py-4"
              >

                <span className="text-sm text-[var(--text-secondary)]">
                  {label}
                </span>

                <span className="text-sm font-medium">
                  {value}
                </span>

              </div>
            ))}

          </div>

          <p className="mt-4 text-xs text-[var(--text-secondary)]">
            Retrieval parameters are currently managed
            by the backend configuration.
          </p>

        </section>

        {/* System health */}

        <section className={sectionClass}>

          <div className="mb-5 flex items-center gap-3">

            <div className={iconClass}>
              <Activity size={22} />
            </div>

            <div className="flex-1">

              <h2 className="font-semibold">
                System health
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Check backend connectivity.
              </p>

            </div>

            <button
              onClick={() => void checkHealth()}
              disabled={health === 'checking'}
              aria-label="Refresh system health"
              className="rounded-lg border border-[var(--border)] p-2.5 transition hover:bg-[var(--surface-hover)] disabled:opacity-50"
            >

              <RefreshCw
                size={17}
                className={
                  health === 'checking'
                    ? 'animate-spin'
                    : ''
                }
              />

            </button>

          </div>

          <div className="flex flex-wrap items-center gap-4 rounded-xl border border-[var(--border)] p-4">

            {health === 'checking' ? (
              <LoaderCircle
                size={24}
                className="animate-spin text-violet-500"
              />
            ) : health === 'healthy' ? (
              <CheckCircle2
                size={24}
                className="text-emerald-500"
              />
            ) : (
              <AlertCircle
                size={24}
                className="text-red-500"
              />
            )}

            <div className="min-w-0 flex-1">

              <p className="text-sm font-medium">
                {serviceName}
              </p>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                {lastChecked
                  ? `Last checked: ${lastChecked}`
                  : 'Checking backend connection...'}
              </p>

            </div>

            <span
              className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                health === 'healthy'
                  ? 'bg-emerald-500/10 text-emerald-500'
                  : health === 'checking'
                    ? 'bg-violet-500/10 text-violet-500'
                    : 'bg-red-500/10 text-red-500'
              }`}
            >

              {health === 'healthy'
                ? 'Healthy'
                : health === 'checking'
                  ? 'Checking'
                  : 'Unavailable'}

            </span>

          </div>

          <p className="mt-4 text-xs text-[var(--text-secondary)]">
            This check verifies the backend health endpoint.
            It does not independently test Gemini or ChromaDB.
          </p>

        </section>

        {/* About Nexus AI */}

        <section className={sectionClass}>

          <div className="mb-5 flex items-center gap-3">

            <div className={iconClass}>
              <Info size={22} />
            </div>

            <div>
              <h2 className="font-semibold">
                About Nexus AI
              </h2>

              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Project and technology information.
              </p>
            </div>

          </div>

          <div className="rounded-xl border border-[var(--border)] p-5">

            <div className="mb-4 flex items-center gap-3">

              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-violet-600 text-white">
                <Sparkles size={26} />
              </div>

              <div>

                <h3 className="text-lg font-bold">
                  Nexus AI
                </h3>

                <p className="text-xs text-[var(--text-secondary)]">
                  Intelligent Knowledge Workspace
                </p>

              </div>

            </div>

            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              An Agentic RAG-powered knowledge assistant
              combining document intelligence, adaptive
              retrieval, conversation memory and agent
              observability.
            </p>

            <div className="mt-5 flex flex-wrap gap-2">

              {[
                'React',
                'TypeScript',
                'FastAPI',
                'Python',
                'Gemini',
                'ChromaDB',
                'SQLite',
                'Agentic RAG',
              ].map(technology => (
                <span
                  key={technology}
                  className="rounded-lg bg-[var(--accent-soft)] px-3 py-1.5 text-xs font-medium text-[var(--accent-text)]"
                >
                  {technology}
                </span>
              ))}

            </div>

            <p className="mt-5 text-xs text-[var(--text-secondary)]">
              Backend version 0.1.0 · Development environment
            </p>

          </div>

        </section>

        {/* Reset preferences */}

        <section className={sectionClass}>

          <div className="flex flex-wrap items-center gap-4">

            <div className={iconClass}>
              <RotateCcw size={22} />
            </div>

            <div className="min-w-0 flex-1">

              <h2 className="font-semibold">
                Reset preferences
              </h2>

              <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                Restore default AI mode and memory settings.
                Documents, conversations and theme are preserved.
              </p>

            </div>

            <button
              onClick={handleReset}
              className="flex items-center gap-2 rounded-xl border border-[var(--border)] px-4 py-2.5 text-sm font-medium transition hover:bg-[var(--surface-hover)]"
            >

              <RotateCcw size={16} />

              Reset settings

            </button>

          </div>

        </section>

        <p className="pb-4 text-center text-xs text-[var(--text-secondary)]">
          Nexus AI · Intelligent Knowledge Workspace
        </p>

      </div>

    </div>
  )
}