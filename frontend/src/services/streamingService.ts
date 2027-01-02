import type {
  ChatRequest,
  ChatResponse,
  ChatSource,
} from '../types/chat'

import type {
  ChatStreamEvent,
  StreamCallbacks,
  StreamMetadata,
  StreamDone,
  StreamError,
} from '../types/streaming'


export class ChatStreamError extends Error {
  readonly code: string
  readonly retryable: boolean

  constructor(
    message: string,
    code = 'stream_error',
    retryable = false,
  ) {
    super(message)

    this.name = 'ChatStreamError'
    this.code = code
    this.retryable = retryable
  }
}


// Parse a complete SSE event frame.

export function parseSSEEvent(
  frame: string,
): ChatStreamEvent | null {
  let eventType = ''

  const dataLines: string[] = []

  for (const line of frame.split(/\r\n|\r|\n/)) {
    if (!line || line.startsWith(':')) {
      continue
    }

    const separator = line.indexOf(':')

    const field =
      separator === -1
        ? line
        : line.slice(0, separator)

    let value =
      separator === -1
        ? ''
        : line.slice(separator + 1)

    if (value.startsWith(' ')) {
      value = value.slice(1)
    }

    if (field === 'event') {
      eventType = value
    }

    if (field === 'data') {
      dataLines.push(value)
    }
  }

  if (!eventType || dataLines.length === 0) {
    return null
  }

  const supportedEvents = [
    'start',
    'status',
    'delta',
    'sources',
    'metadata',
    'error',
    'done',
  ]

  if (!supportedEvents.includes(eventType)) {
    return null
  }

  try {
    const data = JSON.parse(
      dataLines.join('\n'),
    )

    if (
      typeof data !== 'object' ||
      data === null ||
      Array.isArray(data)
    ) {
      throw new Error('Invalid event payload.')
    }

    return {
      type: eventType,
      data,
    } as ChatStreamEvent

  } catch {
    throw new ChatStreamError(
      'The server returned an invalid streaming event.',
      'invalid_stream_event',
    )
  }
}


// Handle HTTP errors before streaming starts.

async function readHttpError(
  response: Response,
): Promise<string> {
  try {
    const body = await response.json()

    if (typeof body.detail === 'string') {
      return body.detail
    }

    if (Array.isArray(body.detail)) {
      return body.detail
        .map(
          (item: { msg?: string }) =>
            item.msg || 'Invalid request.',
        )
        .join(' ')
    }

  } catch {
    // Use the default HTTP error below.
  }

  return `Request failed (${response.status}). Please try again.`
}


// Send a message and consume real-time SSE events.

export async function streamChatMessage(
  request: ChatRequest,
  callbacks: StreamCallbacks = {},
  signal?: AbortSignal,
): Promise<ChatResponse> {
  const checkAborted = () => signal?.throwIfAborted()
  checkAborted()
  let response: Response

  try {
    response = await fetch('/api/chat/stream', {
      method: 'POST',

      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },

      body: JSON.stringify(request),

      signal,
    })

  } catch (error) {
    if (signal?.aborted) {
      throw error
    }

    throw new ChatStreamError(
      'Unable to connect to the backend. Make sure the FastAPI server is running.',
      'connection_error',
      true,
    )
  }

  if (!response.ok) {
    throw new ChatStreamError(
      await readHttpError(response),
      `http_${response.status}`,
      response.status >= 500,
    )
  }

  const contentType =
    response.headers.get('content-type') || ''

  if (!contentType.includes('text/event-stream')) {
    throw new ChatStreamError(
      'The server did not return a streaming response.',
      'invalid_content_type',
    )
  }

  if (!response.body) {
    throw new ChatStreamError(
      'Streaming is unavailable in this response.',
      'missing_stream_body',
    )
  }

  const reader = response.body.getReader()

  const cancelReader = () => { void reader.cancel().catch(() => {}) }
  signal?.addEventListener('abort', cancelReader, { once: true })

  const decoder = new TextDecoder('utf-8')

  let buffer = ''

  const answerParts: string[] = []

  let sources: ChatSource[] | null = null

  let metadata: StreamMetadata | null = null

  let done: StreamDone | null = null

  let requestId: string | null = null


  function handleEvent(
    event: ChatStreamEvent,
  ): void {
    checkAborted()
    if (done) {
      throw new ChatStreamError(
        'Received an event after stream completion.',
        'invalid_stream_sequence',
      )
    }

    switch (event.type) {
      case 'start':

        if (
          requestId ||
          typeof event.data.request_id !== 'string' ||
          !event.data.request_id ||
          event.data.mode !== request.mode
        ) {
          throw new ChatStreamError(
            'Invalid stream initialization.',
            'invalid_stream_start',
          )
        }

        requestId = event.data.request_id

        callbacks.onStart?.(event.data)

        break


      case 'status':

        callbacks.onStatus?.(event.data)

        break


      case 'delta':

        if (
          !requestId ||
          typeof event.data.text !== 'string'
        ) {
          throw new ChatStreamError(
            'Invalid streamed text.',
            'invalid_stream_delta',
          )
        }

        answerParts.push(event.data.text)

        callbacks.onDelta?.(event.data)

        break


      case 'sources':

        if (!Array.isArray(event.data.sources)) {
          throw new ChatStreamError(
            'Invalid document sources.',
            'invalid_stream_sources',
          )
        }

        sources = event.data.sources

        callbacks.onSources?.(event.data)

        break


      case 'metadata':

        metadata = event.data

        callbacks.onMetadata?.(event.data)

        break


      case 'error': {
        const streamError: StreamError = event.data

        callbacks.onError?.(streamError)

        throw new ChatStreamError(
          streamError.message ||
            'Unable to complete the response.',
          streamError.code,
          streamError.retryable,
        )
      }


      case 'done':

        if (
          !requestId ||
          event.data.request_id !== requestId
        ) {
          throw new ChatStreamError(
            'Streaming request ID mismatch.',
            'request_id_mismatch',
          )
        }

        done = event.data

        break
    }
  }


  // Process complete SSE frames while retaining
  // any incomplete frame for the next network chunk.

  function processBuffer(): void {
    while (true) {
      checkAborted()
      const boundary =
        /\r\n\r\n|\n\n|\r\r/.exec(buffer)

      if (!boundary) {
        break
      }

      const frame = buffer.slice(
        0,
        boundary.index,
      )

      buffer = buffer.slice(
        boundary.index + boundary[0].length,
      )

      const event = parseSSEEvent(frame)

      if (event) {
        handleEvent(event)
      }
    }
  }


  try {
    while (true) {
      checkAborted()
      const result = await reader.read()
      checkAborted()

      if (result.done) {
        break
      }

      buffer += decoder.decode(
        result.value,
        { stream: true },
      )

      processBuffer()
    }

    // Flush any remaining UTF-8 decoder bytes.

    buffer += decoder.decode()

    processBuffer()

    if (buffer.trim()) {
      throw new ChatStreamError(
        'The streaming response ended with an incomplete event.',
        'incomplete_stream_event',
        true,
      )
    }

    const finalMetadata =
      metadata as StreamMetadata | null

    const finalDone =
      done as StreamDone | null

    if (
      !requestId ||
      !finalDone ||
      !finalMetadata ||
      sources === null
    ) {
      throw new ChatStreamError(
        'The connection ended before the response was completed.',
        'incomplete_stream',
        true,
      )
    }

    if (finalMetadata.mode !== request.mode) {
      throw new ChatStreamError(
        'The response mode does not match the request.',
        'stream_mode_mismatch',
      )
    }

    if (
      finalMetadata.agent_metadata &&
      finalMetadata.agent_metadata.request_id !== requestId
    ) {
      throw new ChatStreamError(
        'Agent diagnostics request ID mismatch.',
        'agent_request_id_mismatch',
      )
    }

    const memoryExpected =
      request.enable_memory ||
      request.conversation_id !== undefined

    if (
      memoryExpected &&
      (
        !finalDone.conversation_id ||
        !finalMetadata.memory_metadata
      )
    ) {
      throw new ChatStreamError(
        'The completed response is missing conversation memory information.',
        'missing_memory_metadata',
      )
    }

    if (
      request.conversation_id &&
      finalDone.conversation_id !== request.conversation_id
    ) {
      throw new ChatStreamError(
        'Conversation ID mismatch.',
        'conversation_id_mismatch',
      )
    }

    const answer = answerParts.join('')

    if (!answer.trim()) {
      throw new ChatStreamError(
        'The assistant returned an empty response.',
        'empty_response',
      )
    }

    checkAborted()
    callbacks.onDone?.(finalDone)

    return {
      answer,
      model: finalMetadata.model,
      sources,
      retrieved_chunks:
        finalMetadata.retrieved_chunks,
      mode: finalMetadata.mode,
      conversation_id:
        finalDone.conversation_id,
      agent_metadata:
        finalMetadata.agent_metadata,
      memory_metadata:
        finalMetadata.memory_metadata,
    }

  } finally {
    signal?.removeEventListener('abort', cancelReader)
    try {
      await reader.cancel()
    } catch {
      // The connection may already be closed.
    }

    reader.releaseLock()
  }
}
