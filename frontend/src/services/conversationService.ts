import axios from 'axios'

import type {
  Conversation,
  ConversationListResponse,
  ConversationHistoryResponse,
  ConversationDeleteResponse,
} from '../types/conversation'

const conversationApi = axios.create({
  baseURL: '/conversations',
  timeout: 30000,
  headers: {
    Accept: 'application/json',
  },
})

export async function getConversations(
  signal?: AbortSignal,
): Promise<ConversationListResponse> {
  const response =
    await conversationApi.get<ConversationListResponse>(
      '',
      { signal },
    )

  return response.data
}

export async function createConversation(
  title = 'New conversation',
): Promise<Conversation> {
  const response =
    await conversationApi.post<Conversation>(
      '',
      { title },
    )

  return response.data
}

export async function getConversationHistory(
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationHistoryResponse> {
  const response =
    await conversationApi.get<ConversationHistoryResponse>(
      `/${encodeURIComponent(conversationId)}/messages`,
      {
        params: { limit: 100 },
        signal,
      },
    )

  return response.data
}

export async function deleteConversation(
  conversationId: string,
): Promise<ConversationDeleteResponse> {
  const response =
    await conversationApi.delete<ConversationDeleteResponse>(
      `/${encodeURIComponent(conversationId)}`,
    )

  return response.data
}