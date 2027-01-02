import { useEffect, useRef, useState } from 'react'

import {
  AlertCircle,
  X,
  LoaderCircle,
  Info,
} from 'lucide-react'

import WelcomeScreen from '../components/chat/WelcomeScreen'
import ChatInput from '../components/chat/ChatInput'
import MessageBubble from '../components/chat/MessageBubble'
import TypingIndicator from '../components/chat/TypingIndicator'

import { useSettings } from '../context/SettingsContext'

import { streamChatMessage } from '../services/streamingService'
import { getConversationHistory } from '../services/conversationService'
import { getApiError } from '../services/api'

import type { ChatMessage } from '../types/chat'

import '../styles/markdown.css'


interface ChatPageProps {
  initialConversationId: string | null
  onConversationUpdated: (id: string) => void
  onBusyChange: (busy: boolean) => void
  onAttach: () => void
  onExecutionRecorded: (message: ChatMessage) => void
  onViewInsights: (id: string) => void
  disabled: boolean
}


export default function ChatPage({
  initialConversationId,
  onConversationUpdated,
  onBusyChange,
  onAttach,
  onExecutionRecorded,
  onViewInsights,
  disabled,
}: ChatPageProps) {
  const { settings } = useSettings()

  const memoryEnabled =
    settings.chatMode === 'auto' &&
    settings.enableMemory

  const [message, setMessage] = useState('')

  const [messages, setMessages] =
    useState<ChatMessage[]>([])

  const [temporaryMessages, setTemporaryMessages] =
    useState<ChatMessage[]>([])

  const [conversationId, setConversationId] =
    useState<string | null>(initialConversationId)

  const [isLoading, setIsLoading] = useState(false)

  const [isHistoryLoading, setIsHistoryLoading] =
    useState(Boolean(initialConversationId))

  const [historyFailed, setHistoryFailed] =
    useState(false)

  const [historyRetry, setHistoryRetry] = useState(0)

  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [isStopping, setIsStopping] = useState(false)
  const [stoppedQuestion, setStoppedQuestion] = useState('')
  const retryBlockedUntil = useRef(0)
  const cooldownTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [streamingMessageId, setStreamingMessageId] =
    useState<string | null>(null)

  const [hasStreamedText, setHasStreamedText] =
    useState(false)

  const [streamStatus, setStreamStatus] =
    useState('Preparing your request...')

  const bottomRef = useRef<HTMLDivElement>(null)

  const controllerRef =
    useRef<AbortController | null>(null)

  const mountedRef = useRef(true)

  const visibleMessages = memoryEnabled
    ? messages
    : temporaryMessages

  const historyBlocked =
    memoryEnabled &&
    (isHistoryLoading || historyFailed)


  // Restore saved conversation history.

  useEffect(() => {
    if (!initialConversationId) return

    const controller = new AbortController()

    async function loadHistory() {
      setIsHistoryLoading(true)
      setHistoryFailed(false)
      setError('')

      try {
        const response = await getConversationHistory(
          initialConversationId!,
          controller.signal,
        )

        if (controller.signal.aborted) return

        const restoredMessages: ChatMessage[] =
          response.messages.map(item => ({
            id: `saved-${item.message_id}`,
            role: item.role,
            content: item.content,
            createdAt: item.created_at,
          }))

        setMessages(restoredMessages)

        setConversationId(response.conversation_id)

      } catch (requestError) {
        if (controller.signal.aborted) return

        setError(getApiError(requestError))
        setHistoryFailed(true)

      } finally {
        if (!controller.signal.aborted) {
          setIsHistoryLoading(false)
        }
      }
    }

    void loadHistory()

    return () => controller.abort()

  }, [initialConversationId, historyRetry])


  // Scroll as streamed content arrives.

  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: isLoading ? 'instant' : 'smooth',
      block: 'end',
    })
  }, [
    visibleMessages,
    isLoading,
    streamStatus,
    error,
  ])


  // Cancel pending requests when unmounted.

  useEffect(() => {
    mountedRef.current = true

    return () => {
      mountedRef.current = false
      if (cooldownTimer.current !== null) clearTimeout(cooldownTimer.current)
      controllerRef.current?.abort()
    }
  }, [])


  const stopCleanupRef = useRef<(() => void) | null>(null)

  const handleStop = () => {
    const controller = controllerRef.current
    if (!controller || controller.signal.aborted) return
    stopCleanupRef.current?.()
    controller.abort()
  }

  // Send a message using real-time SSE streaming.

  const handleSend = async () => {
    const userText = message.trim()

    if (
      !userText ||
      Date.now() < retryBlockedUntil.current ||
      isStopping ||
      disabled ||
      isLoading ||
      historyBlocked ||
      controllerRef.current
    ) {
      return
    }

    const requestMode = settings.chatMode

    const requestMemory =
      requestMode === 'auto' &&
      settings.enableMemory

    const updateMessages = requestMemory
      ? setMessages
      : setTemporaryMessages

    const controller = new AbortController()

    controllerRef.current = controller

    const userMessage: ChatMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: userText,
      createdAt: new Date().toISOString(),
    }

    const assistantId = crypto.randomUUID()

    const assistantCreatedAt =
      new Date().toISOString()

    let streamedAnswer = ''

    let assistantAdded = false

    const requestIsActive = () =>
      mountedRef.current &&
      !controller.signal.aborted &&
      controllerRef.current === controller

    updateMessages(previous => [
      ...previous,
      userMessage,
    ])

    setMessage('')
    setError('')
    setNotice('')
    setStoppedQuestion('')
    setIsStopping(false)
    setIsLoading(true)
    setHasStreamedText(false)
    setStreamingMessageId(assistantId)
    setStreamStatus('Preparing your request...')

    onBusyChange(true)
    stopCleanupRef.current = () => {
      if (controllerRef.current !== controller) return
      controllerRef.current = null
      stopCleanupRef.current = null
      updateMessages(previous => previous.filter(
        item => item.id !== userMessage.id && item.id !== assistantId,
      ))
      setMessage('')
      setStoppedQuestion(userText)
      retryBlockedUntil.current = Date.now() + 1000
      setIsLoading(false)
      setIsStopping(true)
      if (cooldownTimer.current !== null) clearTimeout(cooldownTimer.current)
      cooldownTimer.current = setTimeout(() => {
        cooldownTimer.current = null
        if (mountedRef.current) setIsStopping(false)
      }, 1000)
      setHasStreamedText(false)
      setStreamingMessageId(null)
      setStreamStatus('')
      setNotice(requestMemory
        ? 'Generation stopped locally. The server may still save this turn. Refresh saved history before retrying.'
        : 'Generation stopped. Restore your question if you want to retry.')
      onBusyChange(false)
    }

    try {
      const response = await streamChatMessage(
        {
          message: userText,
          mode: requestMode,
          enable_memory: requestMemory,

          ...(requestMemory && conversationId
            ? { conversation_id: conversationId }
            : {}),
        },

        {
          onStart: () => {
            if (!requestIsActive()) return

            setStreamStatus(
              'Request initialized...',
            )
          },

          onStatus: data => {
            if (!requestIsActive()) return

            setStreamStatus(data.message)
          },

          onDelta: data => {
            if (
              !requestIsActive() ||
              !data.text
            ) {
              return
            }

            streamedAnswer += data.text

            const currentAnswer = streamedAnswer

            if (!assistantAdded) {
              assistantAdded = true

              const assistantMessage: ChatMessage = {
                id: assistantId,
                role: 'assistant',
                content: currentAnswer,
                createdAt: assistantCreatedAt,
              }

              updateMessages(previous => [
                ...previous,
                assistantMessage,
              ])

              setHasStreamedText(true)

            } else {
              updateMessages(previous =>
                previous.map(item =>
                  item.id === assistantId
                    ? {
                        ...item,
                        content: currentAnswer,
                      }
                    : item,
                ),
              )
            }
          },
        },

        controller.signal,
      )

      if (controller.signal.aborted) {
        throw new Error('Request stopped.')
      }
      if (!requestIsActive()) return

      // Finalize the streamed assistant message.

      const assistantMessage: ChatMessage = {
        id: assistantId,
        role: 'assistant',
        content: response.answer,
        createdAt: assistantCreatedAt,
        sources: response.sources,
        agentMetadata: response.agent_metadata,
        memoryMetadata: response.memory_metadata,
      }

      updateMessages(previous =>
        assistantAdded
          ? previous.map(item =>
              item.id === assistantId
                ? assistantMessage
                : item,
            )
          : [
              ...previous,
              assistantMessage,
            ],
      )

      // Update persistent conversation history.

      if (
        requestMemory &&
        response.conversation_id
      ) {
        setConversationId(
          response.conversation_id,
        )

        onConversationUpdated(
          response.conversation_id,
        )
      }

      // Record completed agent diagnostics.

      if (assistantMessage.agentMetadata) {
        onExecutionRecorded(assistantMessage)
      }

    } catch (requestError) {
      if (!mountedRef.current || controllerRef.current !== controller) return

      const stopped = controller.signal.aborted

      updateMessages(previous => previous.filter(
        item => item.id !== userMessage.id && item.id !== assistantId,
      ))
      setMessage(current => current || userText)
      setHasStreamedText(false)
      setStreamingMessageId(null)

      if (stopped) {
        setNotice('Generation stopped. Your question has been restored.')
      } else {
        setError(getApiError(requestError))
      }

      // A disconnected browser cannot establish whether a server commit occurred.
      // Refresh existing history using a separate request, not the aborted signal.
      if (requestMemory) {
        const warning = 'The server may still finish this request. Check saved history before retrying.'
        setNotice(current => [current, warning].filter(Boolean).join(' '))
        if (conversationId) {
          setStreamStatus('Checking saved conversation...')
          try {
            const history = await getConversationHistory(conversationId)
            if (!mountedRef.current || controllerRef.current !== controller) return
            const restored: ChatMessage[] = history.messages.map(item => ({
              id: `saved-${item.message_id}`,
              role: item.role,
              content: item.content,
              createdAt: item.created_at,
            }))
            setMessages(restored)
            onConversationUpdated(conversationId)
          } catch {
            if (mountedRef.current) {
              setNotice(current => `${current} History refresh failed; reopen the conversation to check it.`)
            }
          }
        } else {
          setNotice(current => `${current} Refresh the conversation sidebar to check for a newly saved chat.`)
        }
      }

    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null
        stopCleanupRef.current = null

        if (mountedRef.current) {
          setIsLoading(false)
          setIsStopping(false)
          setHasStreamedText(false)
          setStreamingMessageId(null)
          setStreamStatus('')
          onBusyChange(false)
        }
      }
    }
  }


  return (
    <div className="flex min-h-0 flex-1 flex-col">

      {/* Temporary chat information */}

      {!memoryEnabled && (
        <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pt-4">

          <div className="flex items-start gap-3 rounded-xl border border-[var(--border)] bg-[var(--sidebar)] p-3">

            <Info
              size={18}
              className="mt-0.5 shrink-0 text-[var(--accent-text)]"
            />

            <div>
              <p className="text-xs font-semibold">
                Temporary chat
              </p>

              <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                Messages in this workspace are not saved
                to conversation history. Each request is
                processed independently.
              </p>
            </div>

          </div>

        </div>
      )}


      {/* Conversation history loading */}

      {memoryEnabled && isHistoryLoading ? (

        <div className="flex flex-1 items-center justify-center gap-3 text-sm text-[var(--text-secondary)]">

          <LoaderCircle
            size={22}
            className="animate-spin text-violet-500"
          />

          Loading conversation...

        </div>

      ) : memoryEnabled && historyFailed ? (

        <div className="flex flex-1 flex-col items-center justify-center gap-4 px-5 text-center">

          <AlertCircle
            size={30}
            className="text-red-500"
          />

          <p className="text-sm font-medium">
            Unable to load this conversation.
          </p>

          <button
            onClick={() =>
              setHistoryRetry(previous => previous + 1)
            }
            className="rounded-lg bg-violet-600 px-4 py-2 text-sm text-white hover:bg-violet-500"
          >
            Try again
          </button>

        </div>

      ) : visibleMessages.length === 0 ? (

        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">

          <WelcomeScreen
            onSelectPrompt={setMessage}
          />

        </div>

      ) : (

        <div className="min-h-0 flex-1 overflow-y-auto">

          <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-5 py-8">

            {visibleMessages.map(item => (
              <MessageBubble
                key={item.id}
                message={item}
                onViewInsights={onViewInsights}
                isStreaming={
                  isLoading &&
                  item.id === streamingMessageId
                }
              />
            ))}

            {isLoading && !hasStreamedText && (
              <TypingIndicator
                status={streamStatus}
              />
            )}

            {isLoading && hasStreamedText && (
              <div
                role="status"
                className="ml-12 flex items-center gap-2 text-xs text-[var(--text-secondary)]"
              >
                <LoaderCircle
                  size={13}
                  className="animate-spin text-violet-500"
                />

                {streamStatus}
              </div>
            )}

            <div ref={bottomRef} />

          </div>

        </div>

      )}


      {/* API error notification */}

      {error && (
        <div className="mx-auto mb-3 w-full max-w-3xl px-4">

          <div
            role="alert"
            className="flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-500"
          >

            <AlertCircle
              size={18}
              className="mt-0.5 shrink-0"
            />

            <div className="flex-1">

              <p className="font-semibold">
                Unable to complete the request
              </p>

              <p className="mt-1 text-xs">
                {error}
              </p>

            </div>

            <button
              onClick={() => setError('')}
              aria-label="Dismiss error"
            >
              <X size={16} />
            </button>

          </div>

        </div>
      )}


      {notice && (
        <div className="mx-auto mb-3 w-full max-w-3xl px-4">
          <div role="status" className="flex items-start gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 text-xs text-[var(--text-secondary)]">
            <Info size={18} className="shrink-0 text-[var(--accent-text)]" />
            <div className="flex-1">
              <p>{notice}</p>
              {stoppedQuestion && (
                <button
                  type="button"
                  disabled={isStopping || isLoading}
                  onClick={() => {
                    setMessage(current => current || stoppedQuestion)
                    setStoppedQuestion('')
                  }}
                  className="mt-2 rounded-md border border-[var(--border)] px-3 py-1.5 text-[var(--accent-text)] disabled:opacity-40"
                >Restore question</button>
              )}
            </div>
            <button onClick={() => setNotice('')} aria-label="Dismiss notice">
              <X size={16} />
            </button>
          </div>
        </div>
      )}

      {/* Chat input */}

      <ChatInput
        message={message}
        isLoading={
          isLoading ||
          isStopping ||
          historyBlocked ||
          disabled
        }
        isGenerating={isLoading && !isStopping}
        onStop={handleStop}
        onChange={setMessage}
        onSend={handleSend}
        onAttach={onAttach}
      />

    </div>
  )
}
