import type { ReactNode } from 'react'

import {
  Activity,
  BrainCircuit,
  Database,
  Route,
  ShieldCheck,
  RefreshCw,
  MessageSquare,
  GitBranch,
  FileText,
} from 'lucide-react'

import type { ChatMessage } from '../../types/chat'

interface AgentDiagnosticsProps {
  message: ChatMessage
}

function formatLabel(value: string) {
  return value
    .replaceAll('_', ' ')
    .replace(/\b\w/g, character =>
      character.toUpperCase(),
    )
}

function Metric({
  label,
  value,
}: {
  label: string
  value: string | number
}) {
  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--background)] p-4">

      <p className="text-xs text-[var(--text-secondary)]">
        {label}
      </p>

      <p className="mt-2 break-words text-lg font-semibold">
        {value}
      </p>

    </div>
  )
}

function Section({
  title,
  icon,
  children,
}: {
  title: string
  icon: ReactNode
  children: ReactNode
}) {
  return (
    <section className="space-y-4 rounded-2xl border border-[var(--border)] bg-[var(--sidebar)] p-5">

      <div className="flex items-center gap-3">

        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
          {icon}
        </div>

        <h3 className="font-semibold">
          {title}
        </h3>

      </div>

      {children}

    </section>
  )
}

function Detail({
  label,
  value,
}: {
  label: string
  value: string
}) {
  return (
    <div>

      <p className="text-xs font-medium text-[var(--text-secondary)]">
        {label}
      </p>

      <p className="mt-1 break-words text-sm leading-relaxed">
        {value}
      </p>

    </div>
  )
}

function EvidenceStatus({
  status,
}: {
  status: string
}) {
  const colors =
    status === 'sufficient'
      ? 'bg-emerald-500/10 text-emerald-500'
      : status === 'partial'
        ? 'bg-amber-500/10 text-amber-500'
        : status === 'insufficient'
          ? 'bg-red-500/10 text-red-500'
          : 'bg-[var(--accent-soft)] text-[var(--accent-text)]'

  return (
    <span className={`inline-flex rounded-full px-3 py-1.5 text-xs font-medium ${colors}`}>
      {formatLabel(status)}
    </span>
  )
}

export default function AgentDiagnostics({
  message,
}: AgentDiagnosticsProps) {
  const agent = message.agentMetadata
  const memory = message.memoryMetadata
  const retrieval = agent?.retrieval_metadata

  if (!agent) {
    return (
      <div className="rounded-2xl border border-dashed border-[var(--border)] p-8 text-center">

        <Activity
          size={32}
          className="mx-auto mb-3 text-[var(--text-secondary)]"
        />

        <p className="text-sm font-medium">
          No execution diagnostics available
        </p>

        <p className="mt-2 text-xs text-[var(--text-secondary)]">
          Generate a new AI response to inspect its agent execution.
        </p>

      </div>
    )
  }

  const totalTime =
    memory?.total_execution_time_ms ??
    agent.execution_time_ms

  return (
    <div className="space-y-5">

      {/* Execution overview */}

      <Section
        title="Execution overview"
        icon={<Activity size={21} />}
      >

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">

          <Metric
            label="Total execution time"
            value={`${(totalTime / 1000).toFixed(2)}s`}
          />

          <Metric
            label="Agent execution time"
            value={`${(agent.execution_time_ms / 1000).toFixed(2)}s`}
          />

          <Metric
            label="Selected tool"
            value={formatLabel(agent.tool_used)}
          />

          <Metric
            label="Execution status"
            value={formatLabel(agent.status)}
          />

        </div>

        <Detail
          label="Request ID"
          value={agent.request_id}
        />

      </Section>

      {/* Conversation memory */}

      {memory && (
        <Section
          title="Conversation context"
          icon={<MessageSquare size={21} />}
        >

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">

            <Metric
              label="Context used"
              value={memory.context_used ? 'Yes' : 'No'}
            />

            <Metric
              label="History messages used"
              value={memory.history_messages_used}
            />

            <Metric
              label="Conversation"
              value={
                memory.is_new_conversation
                  ? 'New'
                  : 'Existing'
              }
            />

          </div>

          <Detail
            label="Original user query"
            value={memory.original_message}
          />

          <Detail
            label="Resolved query"
            value={memory.resolved_message}
          />

          <Detail
            label="Context resolution reason"
            value={memory.resolution_reason}
          />

        </Section>
      )}

      {/* Intent classification */}

      <Section
        title="Intent classification and routing"
        icon={<Route size={21} />}
      >

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">

          <Metric
            label="Detected intent"
            value={formatLabel(agent.intent)}
          />

          <Metric
            label="Selected agent tool"
            value={formatLabel(agent.tool_used)}
          />

        </div>

        <Detail
          label="Routing reason"
          value={
            agent.routing_reason ??
            'No routing reason provided.'
          }
        />

      </Section>

      {/* Retrieval diagnostics */}

      {retrieval ? (
        <>

          <Section
            title="Semantic retrieval"
            icon={<Database size={21} />}
          >

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">

              <Metric
                label="Initial retrieved chunks"
                value={retrieval.initial_retrieved_chunks}
              />

              <Metric
                label="Final retrieved chunks"
                value={retrieval.final_retrieved_chunks}
              />

              <Metric
                label="Best initial distance"
                value={
                  agent.best_distance != null
                    ? agent.best_distance.toFixed(4)
                    : 'Unavailable'
                }
              />

            </div>

            <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
              Lower cosine distance indicates greater semantic
              similarity. Distance is not a confidence percentage
              or a guarantee of answer correctness.
            </p>

          </Section>

          {/* Evidence evaluation */}

          <Section
            title="Evidence evaluation"
            icon={<ShieldCheck size={21} />}
          >

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">

              <div className="rounded-xl border border-[var(--border)] p-4">

                <p className="mb-3 text-xs text-[var(--text-secondary)]">
                  Initial evidence status
                </p>

                <EvidenceStatus
                  status={retrieval.initial_evidence_status}
                />

              </div>

              <div className="rounded-xl border border-[var(--border)] p-4">

                <p className="mb-3 text-xs text-[var(--text-secondary)]">
                  Final evidence status
                </p>

                <EvidenceStatus
                  status={retrieval.final_evidence_status}
                />

              </div>

            </div>

            <Detail
              label="Evidence evaluation reason"
              value={retrieval.evidence_reason}
            />

            <Metric
              label="Supporting chunks"
              value={retrieval.supporting_chunks.length}
            />

          </Section>

          {/* Adaptive recovery */}

          <Section
            title="Adaptive retrieval and recovery"
            icon={<RefreshCw size={21} />}
          >

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">

              <Metric
                label="Recovery attempts"
                value={retrieval.retry_count}
              />

              <Metric
                label="Additional searches"
                value={retrieval.additional_searches}
              />

              <Metric
                label="Recovery strategy"
                value={formatLabel(
                  retrieval.recovery_strategy,
                )}
              />

            </div>

            {retrieval.rewritten_query && (
              <Detail
                label="Rewritten search query"
                value={retrieval.rewritten_query}
              />
            )}

            {retrieval.subqueries.length > 0 && (
              <div className="space-y-3">

                <div className="flex items-center gap-2 text-sm font-medium">

                  <GitBranch
                    size={17}
                    className="text-[var(--accent-text)]"
                  />

                  Decomposed queries

                </div>

                {retrieval.subqueries.map((query, index) => (
                  <div
                    key={`${index}-${query}`}
                    className="flex items-start gap-3 rounded-xl border border-[var(--border)] p-3 text-sm"
                  >

                    <span className="text-[var(--accent-text)]">
                      {index + 1}.
                    </span>

                    <span className="break-words">
                      {query}
                    </span>

                  </div>
                ))}

              </div>
            )}

            {retrieval.retry_count === 0 && (
              <p className="text-xs text-[var(--text-secondary)]">
                No adaptive recovery was performed for this request.
              </p>
            )}

          </Section>

        </>
      ) : (
        <Section
          title="Retrieval diagnostics"
          icon={<BrainCircuit size={21} />}
        >

          <p className="text-sm text-[var(--text-secondary)]">
            No retrieval diagnostics were returned for this response.
          </p>

        </Section>
      )}

      {/* Retrieved sources */}

      <Section
        title="Retrieved sources"
        icon={<FileText size={21} />}
      >

        {message.sources && message.sources.length > 0 ? (
          <div className="space-y-3">

            {message.sources.map(source => (
              <div
                key={source.citation_id}
                className="rounded-xl border border-[var(--border)] bg-[var(--background)] p-4"
              >

                <div className="flex items-center gap-3">

                  <FileText
                    size={20}
                    className="shrink-0 text-[var(--accent-text)]"
                  />

                  <div className="min-w-0 flex-1">

                    <p className="break-all text-sm font-medium">
                      [{source.citation_id}]{' '}
                      {source.document_name}
                    </p>

                    <p className="mt-1 text-xs text-[var(--text-secondary)]">
                      Chunk index: {source.chunk_index}
                    </p>

                  </div>

                </div>

                <div className="mt-3 flex items-center justify-between border-t border-[var(--border)] pt-3 text-xs">

                  <span className="text-[var(--text-secondary)]">
                    Cosine distance
                  </span>

                  <span className="font-medium">
                    {source.distance.toFixed(4)}
                  </span>

                </div>

              </div>
            ))}

          </div>
        ) : (
          <p className="text-sm text-[var(--text-secondary)]">
            No document sources were returned for this response.
          </p>
        )}

      </Section>

      <p className="pb-4 text-center text-xs text-[var(--text-secondary)]">
        Diagnostics generated from actual backend execution metadata.
      </p>

    </div>
  )
}
