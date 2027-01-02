
import {
  Sparkles,
  User,
  Copy,
  Check,
  FileText,
  Activity,
} from 'lucide-react'

import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import type { ChatMessage } from '../../types/chat'

interface MessageBubbleProps {
  message: ChatMessage
  onViewInsights?: (id: string) => void
  isStreaming?: boolean
}

export default function MessageBubble({
  message,
  onViewInsights,
  isStreaming = false,
}: MessageBubbleProps) {
  const [copied, setCopied] = useState(false)

  const isUser = message.role === 'user'

  const copyMessage = async () => {
    try {
      await navigator.clipboard.writeText(message.content)

      setCopied(true)

      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div
      className={`flex gap-3 ${
        isUser ? 'justify-end' : 'justify-start'
      }`}
    >
      {!isUser && (
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--accent-soft)] text-[var(--accent-text)]">
          <Sparkles size={19} />
        </div>
      )}

      <div
        className={`min-w-0 ${
          isUser ? 'max-w-[85%]' : 'flex-1'
        }`}
      >
        <p
          className={`mb-2 text-xs font-semibold ${
            isUser ? 'text-right' : ''
          }`}
        >
          {isUser ? 'You' : 'Nexus AI'}
        </p>

        {isUser ? (
          <div className="whitespace-pre-wrap break-words rounded-2xl bg-[var(--accent-soft)] px-4 py-3 text-sm leading-relaxed">
            {message.content}
          </div>
        ) : (
          <>
            <div className="markdown-content break-words text-sm leading-relaxed">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {message.content}
              </ReactMarkdown>
            </div>

            {isStreaming && (
              <span
                aria-label="Generating response"
                className="mt-1 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-violet-500"
              />
            )}
          </>
        )}

        {!isUser &&
          !isStreaming &&
          message.sources &&
          message.sources.length > 0 && (
            <div className="mt-4">
              <p className="mb-2 text-xs font-semibold text-[var(--text-secondary)]">
                Retrieved sources
              </p>

              <div className="flex flex-wrap gap-2">
                {message.sources.map(source => (
                  <div
                    key={source.citation_id}
                    className="flex max-w-full items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs"
                  >
                    <FileText
                      size={15}
                      className="shrink-0 text-[var(--accent-text)]"
                    />

                    <span className="break-all">
                      [{source.citation_id}]{' '}
                      {source.document_name}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

        {!isUser && !isStreaming && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button
              onClick={copyMessage}
              aria-label={
                copied ? 'Response copied' : 'Copy response'
              }
              title={copied ? 'Copied!' : 'Copy response'}
              className="rounded-lg p-2 text-[var(--text-secondary)] transition hover:bg-[var(--surface-hover)]"
            >
              {copied ? (
                <Check
                  size={15}
                  className="text-emerald-500"
                />
              ) : (
                <Copy size={15} />
              )}
            </button>

            {message.agentMetadata && (
              <span className="text-[10px] text-[var(--text-secondary)]">
                {message.agentMetadata.tool_used.replaceAll(
                  '_',
                  ' ',
                )}

                {' \u00B7 '}

                {(
                  (
                    message.memoryMetadata
                      ?.total_execution_time_ms ??
                    message.agentMetadata.execution_time_ms
                  ) / 1000
                ).toFixed(1)}s
              </span>
            )}

            {message.agentMetadata && onViewInsights && (
              <button
                onClick={() => onViewInsights(message.id)}
                title="Inspect agent execution diagnostics"
                aria-label="View agent insights"
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-soft)] px-2.5 py-1.5 text-xs font-medium text-[var(--accent-text)] transition hover:opacity-80"
              >
                <Activity size={14} />
                View Insights
              </button>
            )}
          </div>
        )}
      </div>

      {isUser && (
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[var(--surface)] text-[var(--text-secondary)]">
          <User size={18} />
        </div>
      )}
    </div>
  )
}
