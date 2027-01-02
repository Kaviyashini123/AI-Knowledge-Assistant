
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):

    message: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="The user's message to the AI assistant."
    )

    use_knowledge_base: bool = Field(
        default=True,
        description="Legacy option for knowledge base access."
    )

    mode: Literal["auto", "general", "rag"] | None = Field(
        default=None,
        description="Select automatic, general, or RAG mode."
    )

    conversation_id: str | None = Field(
        default=None,
        max_length=100,
        description="Existing conversation ID."
    )

    enable_memory: bool = Field(
        default=False,
        description="Enable persistent conversation memory."
    )


class ChatSource(BaseModel):

    citation_id: str
    document_name: str
    document_id: str
    chunk_index: int
    distance: float


class RetrievalMetadata(BaseModel):

    initial_evidence_status: str
    final_evidence_status: str
    evidence_reason: str

    supporting_chunks: list[str] = Field(
        default_factory=list
    )

    initial_retrieved_chunks: int = 0
    final_retrieved_chunks: int = 0
    retry_count: int = 0
    additional_searches: int = 0

    recovery_strategy: str = "none"

    rewritten_query: str | None = None

    subqueries: list[str] = Field(
        default_factory=list
    )


class AgentMetadata(BaseModel):

    request_id: str
    intent: str
    tool_used: str
    execution_time_ms: float
    status: str

    routing_reason: str | None = None
    best_distance: float | None = None

    retrieval_metadata: RetrievalMetadata | None = None


class MemoryMetadata(BaseModel):

    is_new_conversation: bool
    context_used: bool
    original_message: str
    resolved_message: str
    history_messages_used: int
    resolution_reason: str
    total_execution_time_ms: float


class ChatResponse(BaseModel):

    answer: str
    model: str

    sources: list[ChatSource] = Field(
        default_factory=list
    )

    retrieved_chunks: int = 0

    mode: str | None = None

    conversation_id: str | None = None

    agent_metadata: AgentMetadata | None = None

    memory_metadata: MemoryMetadata | None = None
