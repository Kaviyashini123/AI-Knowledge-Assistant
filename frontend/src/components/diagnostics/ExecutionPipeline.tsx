import {
  MessageSquare,
  BrainCircuit,
  Route,
  Database,
  ShieldCheck,
  RefreshCw,
  Sparkles,
  ArrowDown,
  CheckCircle2,
  MinusCircle,
  AlertCircle,
} from 'lucide-react'

import type { ChatMessage } from '../../types/chat'

interface ExecutionPipelineProps {
  message: ChatMessage
}

type StageStatus =
  | 'completed'
  | 'skipped'
  | 'unavailable'
  | 'attention'

function formatLabel(value: string) {
  return value
    .replaceAll('_', ' ')
    .replace(/\b\w/g, character =>
      character.toUpperCase(),
    )
}

export default function ExecutionPipeline({
  message,
}: ExecutionPipelineProps) {
  const agent = message.agentMetadata
  const memory = message.memoryMetadata
  const retrieval = agent?.retrieval_metadata

  if (!agent) return null

  const stages: {
    title: string
    description: string
    icon: typeof MessageSquare
    status: StageStatus
  }[] = [
    {
      title: 'User query',
      description:
        memory?.original_message ??
        'User request received.',
      icon: MessageSquare,
      status: 'completed',
    },
    {
      title: 'Conversation context',
      description: memory
        ? memory.context_used
          ? memory.resolved_message
          : 'No previous context was required.'
        : 'Context metadata was not returned.',
      icon: BrainCircuit,
      status: memory ? 'completed' : 'unavailable',
    },
    {
      title: 'Intent classification and routing',
      description:
        `${formatLabel(agent.intent)} → ` +
        formatLabel(agent.tool_used),
      icon: Route,
      status: 'completed',
    },
    {
      title: 'Semantic retrieval',
      description: retrieval
        ? `${retrieval.initial_retrieved_chunks} initial chunks retrieved.`
        : 'No retrieval diagnostics returned.',
      icon: Database,
      status: retrieval
        ? 'completed'
        : 'unavailable',
    },
    {
      title: 'Evidence evaluation',
      description: retrieval
        ? `Initial evidence: ${formatLabel(
            retrieval.initial_evidence_status,
          )}`
        : 'No evidence evaluation metadata returned.',
      icon: ShieldCheck,
      status: retrieval
        ? retrieval.initial_evidence_status ===
          'sufficient'
          ? 'completed'
          : 'attention'
        : 'unavailable',
    },
    {
      title: 'Adaptive recovery',
      description: retrieval
        ? retrieval.retry_count > 0
          ? `${formatLabel(
              retrieval.recovery_strategy,
            )} · ${retrieval.additional_searches} additional searches`
          : 'No adaptive recovery was performed.'
        : 'Recovery metadata was not returned.',
      icon: RefreshCw,
      status: retrieval
        ? retrieval.retry_count > 0
          ? 'completed'
          : 'skipped'
        : 'unavailable',
    },
    {
      title: 'Final response',
      description: retrieval
        ? `Final evidence: ${formatLabel(
            retrieval.final_evidence_status,
          )} · Tool: ${formatLabel(agent.tool_used)}`
        : `Tool: ${formatLabel(agent.tool_used)}`,
      icon: Sparkles,
      status:
        agent.status === 'success'
          ? 'completed'
          : 'attention',
    },
  ]

  const statusConfig = {
    completed: {
      label: 'Completed',
      color: 'text-emerald-500',
      icon: CheckCircle2,
    },
    skipped: {
      label: 'Skipped',
      color: 'text-[var(--text-secondary)]',
      icon: MinusCircle,
    },
    unavailable: {
      label: 'Not reported',
      color: 'text-[var(--text-secondary)]',
      icon: MinusCircle,
    },
    attention: {
      label: 'Attention',
      color: 'text-amber-500',
      icon: AlertCircle,
    },
  }

  return (
    <section className="rounded-2xl border border-[var(--border)] bg-[var(--sidebar)] p-5">

      <div className="mb-5 flex items-center gap-3">

        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
          <BrainCircuit size={23} />
        </div>

        <div>
          <h3 className="font-semibold">
            Agent execution pipeline
          </h3>

          <p className="mt-1 text-xs text-[var(--text-secondary)]">
            Request processing stages
          </p>
        </div>

      </div>

      <div>

        {stages.map((stage, index) => {
          const Icon = stage.icon
          const status = statusConfig[stage.status]
          const StatusIcon = status.icon

          return (
            <div key={stage.title}>

              <div className="flex items-start gap-3 rounded-xl border border-[var(--border)] bg-[var(--background)] p-4">

                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
                  <Icon size={19} />
                </div>

                <div className="min-w-0 flex-1">

                  <div className="flex flex-wrap items-center justify-between gap-2">

                    <h4 className="text-sm font-semibold">
                      {stage.title}
                    </h4>

                    <span
                      className={`inline-flex items-center gap-1.5 text-xs ${status.color}`}
                    >
                      <StatusIcon size={14} />
                      {status.label}
                    </span>

                  </div>

                  <p className="mt-2 break-words text-xs leading-relaxed text-[var(--text-secondary)]">
                    {stage.description}
                  </p>

                </div>

              </div>

              {index < stages.length - 1 && (
                <div className="flex h-8 items-center pl-7">

                  <ArrowDown
                    size={17}
                    className="text-[var(--text-secondary)]"
                  />

                </div>
              )}

            </div>
          )
        })}

      </div>

      <p className="mt-5 text-xs leading-relaxed text-[var(--text-secondary)]">
        Pipeline reconstructed from backend response
        metadata. Individual stage timings and internal
        execution traces are not currently recorded.
      </p>

    </section>
  )
}