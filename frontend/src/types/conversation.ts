export interface Conversation {
  conversation_id: string
  title: string
  created_at: string
  updated_at: string
}

export interface ConversationListItem extends Conversation {
  message_count: number
}

export interface ConversationListResponse {
  conversations: ConversationListItem[]
  total: number
}

export interface ConversationMessage {
  message_id: number
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

export interface ConversationHistoryResponse {
  conversation_id: string
  messages: ConversationMessage[]
  total: number
}

export interface ConversationDeleteResponse {
  message: string
  conversation_id: string
}