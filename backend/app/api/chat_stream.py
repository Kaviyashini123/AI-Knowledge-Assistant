import logging
import time
import uuid

from collections.abc import Iterator
from contextlib import closing

from fastapi import APIRouter, HTTPException

from google.genai import errors

from backend.app.models.chat import ChatRequest

from backend.app.services.gemini_service import (
    GeminiService,
    RETRYABLE_STATUS_CODES,
)

from backend.app.rag.rag_pipeline import RAGPipeline
from backend.app.agents.agent_router import AgentRouter

from backend.app.agents.conversation_agent import (
    ConversationAgent,
    ConversationNotFoundError,
)

from backend.app.streaming.events import (
    start_event,
    status_event,
    delta_event,
    sources_event,
    metadata_event,
    error_event,
    done_event,
)

from backend.app.core.config import GEMINI_MODEL
from backend.app.streaming.cancellation import (
    CancellationToken,
    CancellableStreamingResponse,
    StreamCancelled,
)


router = APIRouter()

logger = logging.getLogger(__name__)


def generate_chat_stream(
    message: str,
    request_id: str,
    mode: str = "general",
    enable_memory: bool = False,
    conversation_id: str | None = None,
    cancellation: CancellationToken | None = None,
) -> Iterator[str]:

    token = cancellation if cancellation is not None else CancellationToken()
    start_time = time.perf_counter()

    sources = []
    retrieved_chunks = 0
    agent_metadata = None
    memory_metadata = None

    token.check()
    yield start_event(
        request_id=request_id,
        mode=mode,
    )

    try:

        token.check()

        # 1. Automatic agentic streaming.

        if mode == "auto":

            if enable_memory or conversation_id is not None:

                agent = ConversationAgent()

                agent_stream = agent.stream(
                    message=message,
                    conversation_id=conversation_id,
                    request_id=request_id,
                    cancellation=token,
                )

            else:

                agent = AgentRouter()

                agent_stream = agent.stream(
                    message=message,
                    request_id=request_id,
                )

            with closing(agent_stream) as stream:

                while True:

                    token.check()

                    try:

                        event = next(stream)

                    except StopIteration as completed:

                        result = completed.value

                        break

                    token.check()
                    event_type = event["type"]
                    data = event["data"]

                    if event_type == "status":

                        yield status_event(
                            stage=data["stage"],
                            message=data["message"],
                        )

                    elif event_type == "delta":

                        yield delta_event(
                            data["text"]
                        )

                    else:

                        raise RuntimeError(
                            f"Unknown agent event: {event_type}"
                        )

            token.check()
            sources = result.get("sources", [])

            retrieved_chunks = result.get(
                "retrieved_chunks",
                0,
            )

            agent_metadata = result.get(
                "agent_metadata"
            )

            memory_metadata = result.get(
                "memory_metadata"
            )

            conversation_id = result.get(
                "conversation_id"
            )

        # 2. Manual document-grounded streaming.

        elif mode == "rag":

            yield status_event(
                stage="retrieval",
                message="Searching your knowledge base...",
            )

            token.check()
            pipeline = RAGPipeline()

            chunks = pipeline.retrieve(
                question=message,
            )

            token.check()
            prepared = pipeline.prepare_answer(
                question=message,
                retrieved_chunks=chunks,
            )

            token.check()
            sources = prepared["sources"]

            retrieved_chunks = prepared[
                "retrieved_chunks"
            ]

            yield status_event(
                stage="evidence_ready",
                message=(
                    f"Retrieved {retrieved_chunks} "
                    "relevant document chunks."
                ),
            )

            if retrieved_chunks == 0:

                yield status_event(
                    stage="no_evidence",
                    message="No relevant evidence was found.",
                )

            else:

                yield status_event(
                    stage="generation",
                    message=(
                        "Generating a document-grounded "
                        "response..."
                    ),
                )

            token.check()
            with closing(
                pipeline.stream_prepared_answer(
                    prepared
                )
            ) as stream:

                while True:
                    token.check()
                    try:
                        text = next(stream)
                    except StopIteration:
                        break
                    token.check()
                    yield delta_event(text)

        # 3. General chat streaming.

        elif mode == "general":

            yield status_event(
                stage="generation",
                message="Generating your response...",
            )

            token.check()
            service = GeminiService()

            with closing(
                service.stream_response(message)
            ) as stream:

                while True:
                    token.check()
                    try:
                        text = next(stream)
                    except StopIteration:
                        break
                    token.check()
                    yield delta_event(text)

        else:

            raise ValueError(
                f"Unsupported streaming mode: {mode}"
            )

        # 4. Send final sources and diagnostics.

        token.check()
        execution_time_ms = round(
            (time.perf_counter() - start_time) * 1000,
            2,
        )

        yield sources_event(sources)

        token.check()
        yield metadata_event({
            "model": GEMINI_MODEL,
            "mode": mode,
            "retrieved_chunks": retrieved_chunks,
            "agent_metadata": agent_metadata,
            "memory_metadata": memory_metadata,
        })

        token.check()
        yield done_event(
            request_id=request_id,
            execution_time_ms=execution_time_ms,
            conversation_id=conversation_id,
        )

    except StreamCancelled:
        return

    # 5. Handle conversation errors.

    except ConversationNotFoundError:

        if token.cancelled:
            return

        yield error_event(
            message="Conversation not found.",
            code="conversation_not_found",
            retryable=False,
        )

    # 6. Handle provider errors.

    except errors.APIError as error:

        if token.cancelled:
            return

        provider_status = getattr(
            error,
            "code",
            None,
        )

        logger.warning(
            "Streaming provider error: request=%s status=%s",
            request_id,
            provider_status,
        )

        if provider_status == 429:

            yield error_event(
                message=(
                    "The AI service has reached a usage "
                    "or rate limit. Please try again later."
                ),
                code="rate_limit",
                retryable=False,
            )

        elif provider_status in RETRYABLE_STATUS_CODES:

            yield error_event(
                message=(
                    "The AI service is temporarily "
                    "unavailable. Please try again."
                ),
                code="provider_unavailable",
                retryable=True,
            )

        elif provider_status in {401, 403}:

            yield error_event(
                message=(
                    "The AI service is unavailable "
                    "due to a configuration issue."
                ),
                code="provider_configuration_error",
                retryable=False,
            )

        else:

            yield error_event(
                message=(
                    "The AI provider could not "
                    "process the request."
                ),
                code="provider_error",
                retryable=False,
            )

    except Exception:

        if token.cancelled:
            return

        logger.exception(
            "Streaming request %s failed.",
            request_id,
        )

        yield error_event(
            message="Unable to complete the response.",
            code="stream_error",
            retryable=False,
        )


@router.post("/chat/stream")
def chat_stream(request: ChatRequest):

    message = request.message.strip()

    if not message:

        raise HTTPException(
            status_code=400,
            detail="Message cannot be empty.",
        )

    mode = request.mode

    if mode not in {"general", "rag", "auto"}:

        raise HTTPException(
            status_code=400,
            detail=(
                "Streaming requires an explicit mode: "
                "general, rag, or auto."
            ),
        )

    memory_enabled = (
        request.enable_memory
        or request.conversation_id is not None
    )

    if memory_enabled and mode != "auto":

        raise HTTPException(
            status_code=400,
            detail=(
                "Conversation memory is currently "
                "supported only in automatic mode."
            ),
        )

    request_id = uuid.uuid4().hex

    cancellation = CancellationToken()

    return CancellableStreamingResponse(
        generate_chat_stream(
            message=message,
            request_id=request_id,
            mode=mode,
            enable_memory=memory_enabled,
            conversation_id=request.conversation_id,
            cancellation=cancellation,
        ),
        cancellation=cancellation,
        request_id=request_id,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
