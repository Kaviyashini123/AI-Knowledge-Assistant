import time

from collections.abc import Generator
from contextlib import closing

from backend.app.agents.agent_router import AgentRouter

from backend.app.memory.conversation_store import (
    ConversationStore,
)

from backend.app.memory.context_resolver import (
    ContextResolver,
)


from backend.app.streaming.cancellation import CancellationToken


class ConversationNotFoundError(Exception):
    """Raised when a conversation ID does not exist."""


class ConversationAgent:
    """Coordinates persistent and streaming conversations."""

    HISTORY_LIMIT = 10

    def __init__(
        self,
        conversation_store=None,
        context_resolver=None,
        agent_router=None,
    ):

        self.store = (
            conversation_store or ConversationStore()
        )

        self.resolver = context_resolver
        self.router = agent_router

    @staticmethod
    def generate_title(message: str) -> str:

        title = " ".join(message.split())

        if len(title) > 60:

            title = title[:57] + "..."

        return title

    def prepare_conversation(
        self,
        message: str,
        conversation_id: str | None = None,
    ) -> Generator[dict, None, dict]:
        """Load history and resolve contextual references."""

        message = message.strip()

        if not message:

            raise ValueError("Message cannot be empty.")

        is_new_conversation = conversation_id is None

        yield {
            "stage": "conversation_loading",
            "message": (
                "Preparing a new conversation..."
                if is_new_conversation
                else "Loading conversation history..."
            ),
        }

        # 1. Load conversation history.

        if is_new_conversation:

            history = []

        else:

            conversation = self.store.get_conversation(
                conversation_id
            )

            if conversation is None:

                raise ConversationNotFoundError(
                    "Conversation not found."
                )

            history = self.store.get_history(
                conversation_id,
                limit=self.HISTORY_LIMIT,
            )

        # 2. Resolve contextual references.

        if history:

            yield {
                "stage": "context_resolution",
                "message": (
                    "Understanding your question "
                    "in conversation context..."
                ),
            }

            resolver = (
                self.resolver or ContextResolver()
            )

            resolution = resolver.resolve(
                message=message,
                history=history,
            )

        else:

            resolution = {
                "original_message": message,
                "resolved_message": message,
                "context_used": False,
                "history_messages_used": 0,
                "reason": "No conversation history.",
            }

        yield {
            "stage": "context_ready",
            "message": (
                "Conversation context resolved."
                if resolution["context_used"]
                else "Question ready for processing."
            ),
        }

        return {
            "message": message,
            "conversation_id": conversation_id,
            "is_new_conversation": is_new_conversation,
            "resolution": resolution,
        }

    def save_completed_turn(
        self,
        prepared: dict,
        result: dict,
        start_time: float,
        cancellation: CancellationToken | None = None,
    ) -> dict:
        """Persist only a successfully completed answer."""

        message = prepared["message"]

        conversation_id = prepared[
            "conversation_id"
        ]

        is_new_conversation = prepared[
            "is_new_conversation"
        ]

        resolution = prepared["resolution"]

        answer = result["answer"]

        if not isinstance(answer, str) or not answer.strip():

            raise ValueError(
                "Cannot save an empty assistant response."
            )

        # A new conversation and its first turn must commit together.
        if cancellation is not None:
            cancellation.check()

        if is_new_conversation:
            conversation_id = self.store.create_conversation_with_turn(
                title=self.generate_title(message),
                user_message=message,
                assistant_message=answer,
                cancellation=cancellation,
            )
        else:
            self.store.add_turn(
                conversation_id=conversation_id,
                user_message=message,
                assistant_message=answer,
                cancellation=cancellation,
            )

        result["conversation_id"] = conversation_id

        result["memory_metadata"] = {
            "is_new_conversation": is_new_conversation,
            "context_used": resolution["context_used"],
            "original_message": message,
            "resolved_message": resolution[
                "resolved_message"
            ],
            "history_messages_used": resolution[
                "history_messages_used"
            ],
            "resolution_reason": resolution["reason"],
            "total_execution_time_ms": round(
                (time.perf_counter() - start_time) * 1000,
                2,
            ),
        }

        return result

    def run(
        self,
        message: str,
        conversation_id: str | None = None,
    ) -> dict:
        """Execute the existing non-streaming conversation."""

        start_time = time.perf_counter()

        with closing(
            self.prepare_conversation(
                message=message,
                conversation_id=conversation_id,
            )
        ) as preparation:

            while True:

                try:

                    next(preparation)

                except StopIteration as completed:

                    prepared = completed.value

                    break

        resolved_message = prepared[
            "resolution"
        ]["resolved_message"]

        router = self.router or AgentRouter()

        result = router.run(resolved_message)

        return self.save_completed_turn(
            prepared=prepared,
            result=result,
            start_time=start_time,
        )

    def stream(
        self,
        message: str,
        conversation_id: str | None = None,
        request_id: str | None = None,
        cancellation: CancellationToken | None = None,
    ) -> Generator[dict, None, dict]:
        """Stream a context-aware response and save only a completed turn."""
        start_time = time.perf_counter()
        token = cancellation if cancellation is not None else CancellationToken()
        token.check()

        with closing(
            self.prepare_conversation(
                message=message,
                conversation_id=conversation_id,
            )
        ) as preparation:
            while True:
                token.check()
                try:
                    event = next(preparation)
                except StopIteration as completed:
                    prepared = completed.value
                    break

                token.check()
                yield {"type": "status", "data": event}

        token.check()
        resolved_message = prepared["resolution"]["resolved_message"]
        router = self.router or AgentRouter()

        with closing(
            router.stream(
                message=resolved_message,
                request_id=request_id,
            )
        ) as agent_stream:
            while True:
                token.check()
                try:
                    event = next(agent_stream)
                except StopIteration as completed:
                    result = completed.value
                    break
                token.check()
                yield event

        token.check()
        yield {
            "type": "status",
            "data": {
                "stage": "conversation_saving",
                "message": "Saving your conversation...",
            },
        }

        token.check()
        return self.save_completed_turn(
            prepared=prepared,
            result=result,
            start_time=start_time,
            cancellation=token,
        )
