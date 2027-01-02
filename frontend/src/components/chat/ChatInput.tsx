
import {
  ArrowUp,
  Paperclip,
  Sparkles,
  LoaderCircle,
  MessageSquare,
  Database,
  BrainCircuit,
  Square,
} from 'lucide-react'

import { useSettings } from '../../context/SettingsContext'

interface ChatInputProps {
  message: string
  isLoading: boolean
  isGenerating?: boolean
  onChange: (message: string) => void
  onSend: () => void
  onAttach: () => void
  onStop?: () => void
}

const modeConfig = {
  auto: {
    label: 'Agentic RAG',
    placeholder: 'Ask anything about your knowledge...',
    icon: Sparkles,
  },
  general: {
    label: 'General Chat',
    placeholder: 'Ask Nexus AI anything...',
    icon: MessageSquare,
  },
  rag: {
    label: 'Document Q&A',
    placeholder: 'Ask a question about your documents...',
    icon: Database,
  },
}

export default function ChatInput({
  message,
  isLoading,
  isGenerating = false,
  onChange,
  onSend,
  onAttach,
  onStop,
}: ChatInputProps) {
  const { settings } = useSettings()

  const currentMode = modeConfig[settings.chatMode]
  const ModeIcon = currentMode.icon

  const memoryEnabled =
    settings.chatMode === 'auto' &&
    settings.enableMemory

  const canSend =
    message.trim().length > 0 && !isLoading

  const canStop =
    isGenerating && Boolean(onStop)

  return (
    <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-3">
      <form
        onSubmit={event => {
          event.preventDefault()
          if (canSend) onSend()
        }}
        className="rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-3 shadow-lg transition focus-within:border-violet-500/60"
      >
        <textarea
          value={message}
          onChange={event =>
            onChange(event.target.value)
          }
          placeholder={
            isLoading
              ? 'Nexus AI is processing your request...'
              : currentMode.placeholder
          }
          aria-label="Your message"
          rows={1}
          maxLength={10000}
          onKeyDown={event => {
            if (
              event.key === 'Enter' &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault()
              if (canSend) onSend()
            }
          }}
          className="max-h-40 w-full resize-y bg-transparent px-2 py-2 text-sm outline-none placeholder:text-[var(--text-secondary)]"
        />

        <div className="flex items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={onAttach}
              disabled={isLoading}
              aria-label="Open Knowledge Base"
              title="Open Knowledge Base"
              className="rounded-lg p-2 text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] disabled:opacity-40"
            >
              <Paperclip size={20} />
            </button>

            <div className="flex items-center gap-1.5 text-xs text-[var(--accent-text)]">
              <ModeIcon size={14} />
              {currentMode.label}
            </div>

            {settings.chatMode === 'auto' && (
              <div
                title={
                  memoryEnabled
                    ? 'Conversation memory enabled'
                    : 'Conversation memory disabled'
                }
                className={`hidden items-center gap-1.5 rounded-md px-2 py-1 text-[10px] sm:flex ${
                  memoryEnabled
                    ? 'bg-emerald-500/10 text-emerald-500'
                    : 'bg-[var(--surface-hover)] text-[var(--text-secondary)]'
                }`}
              >
                <BrainCircuit size={13} />

                {memoryEnabled
                  ? 'Memory on'
                  : 'Memory off'}
              </div>
            )}
          </div>

          {canStop ? (
            <button
              type="button"
              onClick={onStop}
              aria-label="Stop generation"
              title="Stop generation"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-600 text-white transition hover:bg-violet-500"
            >
              <Square
                size={16}
                fill="currentColor"
              />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!canSend}
              aria-label="Send message"
              title="Send message"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-600 text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {isLoading ? (
                <LoaderCircle
                  size={20}
                  className="animate-spin"
                />
              ) : (
                <ArrowUp size={21} />
              )}
            </button>
          )}
        </div>
      </form>

      <p className="mt-3 text-center text-[10px] text-[var(--text-secondary)]">
        {settings.chatMode === 'general'
          ? 'Powered by Gemini | Stateless chat'
          : settings.chatMode === 'rag'
            ? 'Powered by Gemini | RAG | ChromaDB'
            : 'Powered by Gemini | Agentic RAG | ChromaDB'}
      </p>
    </div>
  )
}
