
import logging

from fastapi import APIRouter, HTTPException
from google.genai import errors

from backend.app.models.chat import (
    ChatRequest,
    ChatResponse,
)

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

from backend.app.core.config import GEMINI_MODEL


router = APIRouter()

logger = logging.getLogger(__name__)


@router.post(
    "/chat",
    response_model=ChatResponse,
)
def chat(request: ChatRequest):

    try:

        message = request.message.strip()

        if not message:
            raise ValueError("Message cannot be empty.")

        # 1. Determine the execution mode.
        mode = request.mode

        if mode is None:

            if (
                request.enable_memory
                or request.conversation_id is not None
            ):

                mode = "auto"

            else:

                mode = (
                    "rag"
                    if request.use_knowledge_base
                    else "general"
                )

        # 2. Determine whether memory is required.
        memory_enabled = (
            request.enable_memory
            or request.conversation_id is not None
        )

        if memory_enabled and mode != "auto":

            raise ValueError(
                "Conversation memory is currently "
                "supported only in automatic mode."
            )

        # 3. Conversation-aware automatic mode.
        if mode == "auto" and memory_enabled:

            agent = ConversationAgent()

            result = agent.run(
                message=message,
                conversation_id=request.conversation_id,
            )

            return ChatResponse(
                answer=result["answer"],
                model=GEMINI_MODEL,
                sources=result.get("sources", []),
                retrieved_chunks=result.get(
                    "retrieved_chunks", 0
                ),
                mode="auto",
                conversation_id=result["conversation_id"],
                agent_metadata=result.get(
                    "agent_metadata"
                ),
                memory_metadata=result.get(
                    "memory_metadata"
                ),
            )

        # 4. Stateless automatic mode.
        if mode == "auto":

            result = AgentRouter().run(message)

            return ChatResponse(
                answer=result["answer"],
                model=GEMINI_MODEL,
                sources=result.get("sources", []),
                retrieved_chunks=result.get(
                    "retrieved_chunks", 0
                ),
                mode="auto",
                agent_metadata=result.get(
                    "agent_metadata"
                ),
            )

        # 5. Manual RAG mode.
        if mode == "rag":

            pipeline = RAGPipeline()

            result = pipeline.answer_question(
                question=message
            )

            return ChatResponse(
                answer=result["answer"],
                model=GEMINI_MODEL,
                sources=result.get("sources", []),
                retrieved_chunks=result.get(
                    "retrieved_chunks", 0
                ),
                mode="rag",
            )

        # 6. General conversation mode.
        service = GeminiService()

        answer = service.generate_response(message)

        return ChatResponse(
            answer=answer,
            model=GEMINI_MODEL,
            sources=[],
            retrieved_chunks=0,
            mode="general",
        )

    # 7. Conversation-related errors.
    except ConversationNotFoundError as error:

        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

    # 8. Invalid user requests.
    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    # 9. Gemini provider errors.
    except errors.APIError as error:

        status_code = getattr(error, "code", None)

        logger.warning(
            "Gemini provider request failed: status=%s",
            status_code,
        )

        if status_code == 429:

            raise HTTPException(
                status_code=429,
                detail=(
                    "The AI service has reached a usage "
                    "or rate limit. Please try again later."
                ),
            ) from error

        if status_code in RETRYABLE_STATUS_CODES:

            raise HTTPException(
                status_code=503,
                detail=(
                    "The AI service is temporarily unavailable. "
                    "Please try again in a moment."
                ),
            ) from error

        if status_code in {401, 403}:

            raise HTTPException(
                status_code=502,
                detail=(
                    "The AI service is currently unavailable "
                    "due to a configuration issue."
                ),
            ) from error

        raise HTTPException(
            status_code=502,
            detail=(
                "The AI provider could not process "
                "the request."
            ),
        ) from error

    # 10. Unexpected backend errors.
    except Exception:

        logger.exception(
            "Chat request failed."
        )

        raise HTTPException(
            status_code=502,
            detail="Unable to process the chat request.",
        )
