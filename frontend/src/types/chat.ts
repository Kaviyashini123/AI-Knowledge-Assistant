export type ChatMode = 'auto' | 'general' | 'rag'

export interface ChatRequest {
  message: string
  mode: ChatMode
  enable_memory: boolean
  conversation_id?: string
}

export interface ChatSource {
  citation_id: string
  document_name: string
  document_id: string
  chunk_index: number
  distance: number
}

export interface RetrievalMetadata {
  initial_evidence_status: string
  final_evidence_status: string
  evidence_reason: string
  supporting_chunks: string[]
  initial_retrieved_chunks: number
  final_retrieved_chunks: number
  retry_count: number
  additional_searches: number
  recovery_strategy: string
  rewritten_query: string | null
  subqueries: string[]
}

export interface AgentMetadata {
  request_id: string
  intent: string
  tool_used: string
  execution_time_ms: number
  status: string
  routing_reason: string | null
  best_distance: number | null
  retrieval_metadata: RetrievalMetadata | null
}

export interface MemoryMetadata {
  is_new_conversation: boolean
  context_used: boolean
  original_message: string
  resolved_message: string
  history_messages_used: number
  resolution_reason: string
  total_execution_time_ms: number
}

export interface ChatResponse {
  answer: string
  model: string
  sources: ChatSource[]
  retrieved_chunks: number
  mode: ChatMode | null
  conversation_id: string | null
  agent_metadata: AgentMetadata | null
  memory_metadata: MemoryMetadata | null
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  createdAt: string
  sources?: ChatSource[]
  agentMetadata?: AgentMetadata | null
  memoryMetadata?: MemoryMetadata | null
}