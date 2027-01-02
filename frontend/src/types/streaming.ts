
import type {
  ChatMode,
  ChatSource,
  AgentMetadata,
  MemoryMetadata,
} from './chat'

export interface StreamStart {
  request_id: string
  mode: ChatMode
}

export interface StreamStatus {
  stage: string
  message: string
}

export interface StreamDelta {
  text: string
}

export interface StreamSources {
  sources: ChatSource[]
}

export interface StreamMetadata {
  model: string
  mode: ChatMode
  retrieved_chunks: number
  agent_metadata: AgentMetadata | null
  memory_metadata: MemoryMetadata | null
}

export interface StreamError {
  message: string
  code: string
  retryable: boolean
}

export interface StreamDone {
  request_id: string
  execution_time_ms: number
  conversation_id: string | null
}

export type ChatStreamEvent =
  | { type: 'start'; data: StreamStart }
  | { type: 'status'; data: StreamStatus }
  | { type: 'delta'; data: StreamDelta }
  | { type: 'sources'; data: StreamSources }
  | { type: 'metadata'; data: StreamMetadata }
  | { type: 'error'; data: StreamError }
  | { type: 'done'; data: StreamDone }

export interface StreamCallbacks {
  onStart?: (data: StreamStart) => void
  onStatus?: (data: StreamStatus) => void
  onDelta?: (data: StreamDelta) => void
  onSources?: (data: StreamSources) => void
  onMetadata?: (data: StreamMetadata) => void
  onError?: (data: StreamError) => void
  onDone?: (data: StreamDone) => void
}
