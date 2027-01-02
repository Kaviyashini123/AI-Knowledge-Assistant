
from typing import Literal

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):

    title: str = Field(
        default="New conversation",
        min_length=1,
        max_length=100
    )


class ConversationResponse(BaseModel):

    conversation_id: str
    title: str
    created_at: str
    updated_at: str


class ConversationListItem(ConversationResponse):

    message_count: int = 0


class ConversationListResponse(BaseModel):

    conversations: list[ConversationListItem]
    total: int


class ConversationMessage(BaseModel):

    message_id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: str


class ConversationHistoryResponse(BaseModel):

    conversation_id: str
    messages: list[ConversationMessage]
    total: int


class ConversationDeleteResponse(BaseModel):

    message: str
    conversation_id: str
