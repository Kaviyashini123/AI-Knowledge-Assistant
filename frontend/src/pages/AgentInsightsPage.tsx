import { useState } from 'react'

import {
  Activity,
  BrainCircuit,
  Timer,
  Database,
  RefreshCw,
  ChevronRight,
  MessageSquare,
  ArrowRight,
} from 'lucide-react'

import AgentDiagnostics from '../components/diagnostics/AgentDiagnostics'
import ExecutionPipeline from '../components/diagnostics/ExecutionPipeline'

import type { ChatMessage } from '../types/chat'

interface AgentInsightsPageProps {
  executions: ChatMessage[]
  selectedExecutionId: string | null
  onSelectExecution: (id: string) => void
  onOpenChat: () => void
}

function formatLabel(value: string) {
  return value
    .replaceAll('_', ' ')
    .replace(/\brag\b/gi, 'RAG')
    .replace(/\bqa\b/gi, 'QA')
    .replace(/\b\w/g, character =>
      character.toUpperCase(),
    )
}

function getExecutionTime(message: ChatMessage) {
  return (
    message.memoryMetadata?.total_execution_time_ms ??
    message.agentMetadata?.execution_time_ms ??
    0
  )
}

export default function AgentInsightsPage({
  executions,
  selectedExecutionId,
  onSelectExecution,
  onOpenChat,
}: AgentInsightsPageProps) {
  const [filter, setFilter] = useState('all')

  const [detailView, setDetailView] =
    useState<'overview' | 'pipeline' | 'diagnostics'>(
      'overview',
    )

  const records = executions.filter(
    message =>
      message.role === 'assistant' &&
      message.agentMetadata,
  )

  const totalExecutions = records.length

  const averageTime =
    totalExecutions > 0
      ? records.reduce(
          (total, message) =>
            total + getExecutionTime(message),
          0,
        ) / totalExecutions / 1000
      : 0

  const retrievalExecutions = records.filter(
    message =>
      message.agentMetadata?.retrieval_metadata,
  ).length

  const recoveryExecutions = records.filter(
    message =>
      (message.agentMetadata?.retrieval_metadata
        ?.retry_count ?? 0) > 0,
  ).length

  const filteredRecords = records.filter(message => {
    const retrieval =
      message.agentMetadata?.retrieval_metadata

    if (filter === 'retrieval') {
      return Boolean(retrieval)
    }

    if (filter === 'recovery') {
      return (retrieval?.retry_count ?? 0) > 0
    }

    if (filter === 'non-retrieval') {
      return !retrieval
    }

    return true
  })

  const selectedExecution =
    filteredRecords.find(
      message => message.id === selectedExecutionId,
    ) ?? filteredRecords[0]

  const stats = [
    {
      label: 'Total executions',
      value: totalExecutions,
      icon: Activity,
    },
    {
      label: 'Average response time',
      value: totalExecutions
        ? `${averageTime.toFixed(2)}s`
        : '—',
      icon: Timer,
    },
    {
      label: 'Retrieval executions',
      value: retrievalExecutions,
      icon: Database,
    },
    {
      label: 'Adaptive recoveries',
      value: recoveryExecutions,
      icon: RefreshCw,
    },
  ]

  const detailTabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'pipeline', label: 'Execution Pipeline' },
    { id: 'diagnostics', label: 'Detailed Diagnostics' },
  ] as const

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">

      <div className="mx-auto max-w-7xl space-y-7 px-5 py-7 md:px-8">

        {/* Page heading */}

        <div className="flex flex-wrap items-center justify-between gap-4">

          <div>

            <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
              Agent Insights
            </h1>

            <p className="mt-2 text-sm text-[var(--text-secondary)]">
              Explore the intelligence behind every AI response.
            </p>

          </div>

          <button
            onClick={onOpenChat}
            className="flex items-center gap-2 rounded-xl bg-[var(--accent-soft)] px-4 py-3 text-sm font-medium text-[var(--accent-text)] transition hover:opacity-80"
          >
            <MessageSquare size={17} />
            Open AI Assistant
            <ArrowRight size={16} />
          </button>

        </div>

        {/* Session information */}

        <div className="flex items-center gap-3 rounded-xl border border-[var(--border)] bg-[var(--sidebar)] px-4 py-3">

          <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />

          <div className="flex-1">

            <p className="text-xs font-medium">
              Live session diagnostics
            </p>

            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Metrics are calculated from responses generated
              since the current page was loaded.
            </p>

          </div>

        </div>

        {/* Performance statistics */}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">

          {stats.map(({ label, value, icon: Icon }) => (
            <div
              key={label}
              className="rounded-2xl border border-[var(--border)] bg-[var(--sidebar)] p-5"
            >

              <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
                <Icon size={21} />
              </div>

              <p className="text-3xl font-bold">
                {value}
              </p>

              <p className="mt-2 text-xs text-[var(--text-secondary)]">
                {label}
              </p>

            </div>
          ))}

        </div>

        {/* Empty state */}

        {records.length === 0 ? (

          <div className="rounded-2xl border border-dashed border-[var(--border)] bg-[var(--sidebar)] px-6 py-16 text-center">

            <div className="mx-auto mb-5 flex h-20 w-20 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
              <BrainCircuit size={38} />
            </div>

            <h2 className="text-xl font-semibold">
              No agent executions yet
            </h2>

            <p className="mx-auto mt-3 max-w-md text-sm leading-relaxed text-[var(--text-secondary)]">
              Start a conversation with Nexus AI to inspect
              intent classification, semantic retrieval,
              evidence evaluation and adaptive recovery.
            </p>

            <button
              onClick={onOpenChat}
              className="mt-6 inline-flex items-center gap-2 rounded-xl bg-violet-600 px-5 py-3 text-sm font-medium text-white transition hover:bg-violet-500"
            >
              Start exploring
              <ArrowRight size={17} />
            </button>

          </div>

        ) : (

          <div className="grid min-w-0 grid-cols-1 gap-6 xl:grid-cols-[300px_minmax(0,1fr)]">

            {/* Execution history */}

            <aside className="min-w-0 space-y-4">

              <div>

                <h2 className="text-lg font-semibold">
                  Execution history
                </h2>

                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  Select a response to inspect its diagnostics.
                </p>

              </div>

              <select
                value={filter}
                onChange={event =>
                  setFilter(event.target.value)
                }
                aria-label="Filter executions"
                className="w-full rounded-xl border border-[var(--border)] bg-[var(--sidebar)] px-3 py-3 text-sm text-[var(--text-primary)] outline-none"
              >

                <option value="all">
                  All executions
                </option>

                <option value="retrieval">
                  Retrieval executions
                </option>

                <option value="recovery">
                  Adaptive recovery
                </option>

                <option value="non-retrieval">
                  Without retrieval diagnostics
                </option>

              </select>

              <div className="max-h-[700px] space-y-3 overflow-y-auto">

                {filteredRecords.length === 0 && (
                  <p className="rounded-xl border border-dashed border-[var(--border)] p-5 text-center text-xs text-[var(--text-secondary)]">
                    No matching executions.
                  </p>
                )}

                {filteredRecords.map(message => {
                  const agent = message.agentMetadata!

                  const isSelected =
                    selectedExecution?.id === message.id

                  return (
                    <button
                      key={message.id}
                      onClick={() =>
                        onSelectExecution(message.id)
                      }
                      aria-pressed={isSelected}
                      className={`w-full rounded-xl border p-4 text-left transition ${
                        isSelected
                          ? 'border-violet-500/60 bg-[var(--accent-soft)]'
                          : 'border-[var(--border)] bg-[var(--sidebar)] hover:border-violet-500/40'
                      }`}
                    >

                      <div className="flex items-center gap-2">

                        <BrainCircuit
                          size={17}
                          className="shrink-0 text-[var(--accent-text)]"
                        />

                        <span className="min-w-0 flex-1 truncate text-sm font-semibold">
                          {formatLabel(agent.tool_used)}
                        </span>

                        <ChevronRight
                          size={16}
                          className="shrink-0 text-[var(--text-secondary)]"
                        />

                      </div>

                      <p className="mt-3 line-clamp-2 break-words text-xs leading-relaxed text-[var(--text-secondary)]">
                        {message.memoryMetadata
                          ?.original_message ??
                          message.content}
                      </p>

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">

                        <span className="text-xs text-[var(--text-secondary)]">
                          {new Date(
                            message.createdAt,
                          ).toLocaleTimeString()}
                        </span>

                        <span className="text-xs font-medium text-[var(--accent-text)]">
                          {(
                            getExecutionTime(message) /
                            1000
                          ).toFixed(2)}s
                        </span>

                      </div>

                    </button>
                  )
                })}

              </div>

            </aside>

            {/* Execution details */}

            <section className="min-w-0 space-y-4">

              <div>

                <h2 className="text-lg font-semibold">
                  Execution details
                </h2>

                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  Inspect the selected response and its processing stages.
                </p>

              </div>

              {/* View selector */}

              <div
                role="group"
                aria-label="Execution detail view"
                className="flex flex-wrap gap-1 rounded-xl border border-[var(--border)] bg-[var(--sidebar)] p-1.5"
              >

                {detailTabs.map(tab => (
                  <button
                    key={tab.id}
                    onClick={() =>
                      setDetailView(tab.id)
                    }
                    aria-pressed={detailView === tab.id}
                    className={`flex-1 rounded-lg px-3 py-2.5 text-xs font-medium transition ${
                      detailView === tab.id
                        ? 'bg-[var(--accent-soft)] text-[var(--accent-text)]'
                        : 'text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}

              </div>

              {selectedExecution ? (

                <>

                  {/* Selected request summary */}

                  <div className="rounded-2xl border border-[var(--border)] bg-[var(--sidebar)] p-5">

                    <p className="text-xs font-medium text-[var(--text-secondary)]">
                      Selected request
                    </p>

                    <p className="mt-2 break-words text-sm leading-relaxed">
                      {selectedExecution.memoryMetadata
                        ?.original_message ??
                        'Original query unavailable.'}
                    </p>

                    <div className="mt-4 flex flex-wrap items-center gap-3">

                      <span className="rounded-lg bg-[var(--accent-soft)] px-3 py-1.5 text-xs font-medium text-[var(--accent-text)]">
                        {formatLabel(
                          selectedExecution.agentMetadata!
                            .tool_used,
                        )}
                      </span>

                      <span className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
                        <Timer size={14} />

                        {(
                          getExecutionTime(
                            selectedExecution,
                          ) / 1000
                        ).toFixed(2)}s

                      </span>

                    </div>

                  </div>

                  {/* Execution pipeline */}

                  {(detailView === 'overview' ||
                    detailView === 'pipeline') && (

                    <ExecutionPipeline
                      message={selectedExecution}
                    />

                  )}

                  {/* Detailed execution diagnostics */}

                  {(detailView === 'overview' ||
                    detailView === 'diagnostics') && (

                    <AgentDiagnostics
                      message={selectedExecution}
                    />

                  )}

                </>

              ) : (

                <div className="rounded-2xl border border-dashed border-[var(--border)] p-10 text-center">

                  <Activity
                    size={30}
                    className="mx-auto mb-3 text-[var(--text-secondary)]"
                  />

                  <p className="text-sm font-medium">
                    No execution selected
                  </p>

                  <p className="mt-2 text-xs text-[var(--text-secondary)]">
                    Change the filter to view available executions.
                  </p>

                </div>

              )}

            </section>

          </div>

        )}

        <p className="pb-4 text-center text-xs text-[var(--text-secondary)]">
          Nexus AI · Agent observability and retrieval diagnostics
        </p>

      </div>

    </div>
  )
}