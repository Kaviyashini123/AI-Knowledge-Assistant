
from fastapi import APIRouter, HTTPException, Query

from backend.app.memory.conversation_store import (
    ConversationStore
)

from backend.app.models.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationListResponse,
    ConversationHistoryResponse,
    ConversationDeleteResponse
)


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"]
)


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=201
)
def create_conversation(
    request: ConversationCreateRequest
):

    title = request.title.strip()

    if not title:

        raise HTTPException(
            status_code=400,
            detail="Conversation title cannot be empty."
        )

    store = ConversationStore()

    conversation_id = store.create_conversation(
        title=title
    )

    return store.get_conversation(conversation_id)


@router.get(
    "",
    response_model=ConversationListResponse
)
def list_conversations():

    store = ConversationStore()

    conversations = store.list_conversations()

    return {
        "conversations": conversations,
        "total": len(conversations)
    }


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse
)
def get_conversation(conversation_id: str):

    store = ConversationStore()

    conversation = store.get_conversation(
        conversation_id
    )

    if conversation is None:

        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    return conversation


@router.get(
    "/{conversation_id}/messages",
    response_model=ConversationHistoryResponse
)
def get_conversation_messages(
    conversation_id: str,
    limit: int = Query(
        default=50,
        ge=1,
        le=100
    )
):

    store = ConversationStore()

    conversation = store.get_conversation(
        conversation_id
    )

    if conversation is None:

        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    messages = store.get_history(
        conversation_id,
        limit=limit
    )

    return {
        "conversation_id": conversation_id,
        "messages": messages,
        "total": len(messages)
    }


@router.delete(
    "/{conversation_id}",
    response_model=ConversationDeleteResponse
)
def delete_conversation(conversation_id: str):

    store = ConversationStore()

    deleted = store.delete_conversation(
        conversation_id
    )

    if not deleted:

        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    return {
        "message": "Conversation deleted successfully.",
        "conversation_id": conversation_id
    }
