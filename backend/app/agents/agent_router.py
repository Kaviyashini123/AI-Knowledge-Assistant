
import logging
import time
import uuid

from collections.abc import Generator
from contextlib import closing

from backend.app.agents.intent_classifier import (
    Intent,
    IntentClassifier,
)

from backend.app.agents.tool_registry import ToolRegistry
from backend.app.agents.adaptive_rag import AdaptiveRAG


logger = logging.getLogger(__name__)


class AgentRouter:
    """Coordinates standard and streaming agentic workflows."""

    GENERAL_FALLBACK_PREFIX = (
        "Based on general knowledge "
        "(sufficient evidence was not found "
        "in the uploaded documents):\n\n"
    )

    def __init__(
        self,
        intent_classifier=None,
        tool_registry=None,
        adaptive_rag=None,
    ):

        self.intent_classifier = (
            intent_classifier or IntentClassifier()
        )

        self.tool_registry = (
            tool_registry or ToolRegistry()
        )

        self.adaptive_rag = adaptive_rag

    def prepare_route(
        self,
        message: str,
    ) -> Generator[dict, None, dict]:
        """Prepare an agent route and yield progress events."""

        message = message.strip()

        if not message:
            raise ValueError("Message cannot be empty.")

        yield {
            "stage": "intent_classification",
            "message": "Understanding your question...",
        }

        intent = self.intent_classifier.classify(
            message
        )

        tool_used = intent.value
        routing_reason = "intent_based_routing"
        best_distance = None
        retrieval_metadata = None
        prefix = ""

        yield {
            "stage": "routing",
            "message": (
                f"Selected intent: {intent.value}."
            ),
        }

        # Handle knowledge-based questions.

        if intent in {
            Intent.KNOWLEDGE_QUERY,
            Intent.DOCUMENT_QA,
        }:

            adaptive = (
                self.adaptive_rag or AdaptiveRAG()
            )

            with closing(
                adaptive.prepare_evidence(
                    question=message,
                    allow_empty_recovery=(
                        intent == Intent.DOCUMENT_QA
                    ),
                )
            ) as preparation:

                prepared = yield from preparation

            retrieval_metadata = prepared[
                "retrieval_metadata"
            ]

            evidence_status = retrieval_metadata[
                "final_evidence_status"
            ]

            tool_used = "adaptive_rag"

            routing_reason = (
                f"document_evidence_{evidence_status}"
            )

            sources = prepared["sources"]

            if (
                sources
                and retrieval_metadata["retry_count"] == 0
            ):

                best_distance = round(
                    min(
                        source["distance"]
                        for source in sources
                    ),
                    4,
                )

            prefix = prepared["prefix"]

            # General knowledge fallback is permitted
            # only for ordinary knowledge queries.

            if (
                intent == Intent.KNOWLEDGE_QUERY
                and evidence_status == "insufficient"
            ):

                yield {
                    "stage": "general_fallback",
                    "message": (
                        "Insufficient document evidence. "
                        "Using general knowledge..."
                    ),
                }

                prepared = self.tool_registry.prepare_tool(
                    intent=Intent.GENERAL_CHAT,
                    message=message,
                )

                prefix = self.GENERAL_FALLBACK_PREFIX

                tool_used = Intent.GENERAL_CHAT.value

                routing_reason = (
                    "insufficient_document_evidence_fallback"
                )

        else:

            # Prepare other registered tools.

            tool_messages = {
                Intent.GENERAL_CHAT: (
                    "Preparing a general response..."
                ),
                Intent.DOCUMENT_SUMMARY: (
                    "Selecting and preparing your document..."
                ),
                Intent.LIST_DOCUMENTS: (
                    "Loading your uploaded documents..."
                ),
            }

            yield {
                "stage": "tool_preparation",
                "message": tool_messages.get(
                    intent,
                    "Preparing the selected tool...",
                ),
            }

            prepared = self.tool_registry.prepare_tool(
                intent=intent,
                message=message,
            )

        return {
            "prepared": prepared,
            "prefix": prefix,
            "intent": intent.value,
            "tool_used": tool_used,
            "routing_reason": routing_reason,
            "best_distance": best_distance,
            "retrieval_metadata": retrieval_metadata,
        }

    @staticmethod
    def build_result(
        route: dict,
        answer: str,
        request_id: str,
        start_time: float,
    ) -> dict:

        prepared = route["prepared"]

        execution_time = round(
            (time.perf_counter() - start_time) * 1000,
            2,
        )

        return {
            "answer": answer,
            "sources": prepared["sources"],
            "retrieved_chunks": prepared["retrieved_chunks"],
            "agent_metadata": {
                "request_id": request_id,
                "intent": route["intent"],
                "tool_used": route["tool_used"],
                "routing_reason": route["routing_reason"],
                "best_distance": route["best_distance"],
                "execution_time_ms": execution_time,
                "status": "success",
                "retrieval_metadata": route[
                    "retrieval_metadata"
                ],
            },
        }

    def run(self, message: str) -> dict:
        """Execute the standard non-streaming agent workflow."""

        message = message.strip()

        if not message:
            raise ValueError("Message cannot be empty.")

        request_id = uuid.uuid4().hex
        start_time = time.perf_counter()

        try:

            with closing(
                self.prepare_route(message)
            ) as preparation:

                while True:

                    try:

                        next(preparation)

                    except StopIteration as completed:

                        route = completed.value

                        break

            prepared = route["prepared"]

            generated = (
                self.tool_registry.generate_prepared_response(
                    prepared
                )
            )

            answer = (
                route["prefix"]
                + generated["answer"]
            )

            result = self.build_result(
                route=route,
                answer=answer,
                request_id=request_id,
                start_time=start_time,
            )

            logger.info(
                "Agent %s: intent=%s tool=%s reason=%s",
                request_id,
                route["intent"],
                route["tool_used"],
                route["routing_reason"],
            )

            return result

        except Exception:

            logger.exception(
                "Agent request %s failed",
                request_id,
            )

            raise

    def stream(
        self,
        message: str,
        request_id: str | None = None,
    ) -> Generator[dict, None, dict]:
        """Stream agent progress and answer text."""

        message = message.strip()

        if not message:
            raise ValueError("Message cannot be empty.")

        request_id = request_id or uuid.uuid4().hex

        start_time = time.perf_counter()

        try:

            with closing(
                self.prepare_route(message)
            ) as preparation:

                while True:

                    try:

                        event = next(preparation)

                        yield {
                            "type": "status",
                            "data": event,
                        }

                    except StopIteration as completed:

                        route = completed.value

                        break

            prepared = route["prepared"]

            if prepared["prompt"] is not None:

                yield {
                    "type": "status",
                    "data": {
                        "stage": "generation",
                        "message": (
                            "Generating your response..."
                        ),
                    },
                }

            else:

                yield {
                    "type": "status",
                    "data": {
                        "stage": "response_ready",
                        "message": (
                            "Preparing the final response..."
                        ),
                    },
                }

            parts = []

            if route["prefix"]:

                parts.append(route["prefix"])

                yield {
                    "type": "delta",
                    "data": {
                        "text": route["prefix"],
                    },
                }

            with closing(
                self.tool_registry.stream_prepared_response(
                    prepared
                )
            ) as stream:

                for text in stream:

                    parts.append(text)

                    yield {
                        "type": "delta",
                        "data": {
                            "text": text,
                        },
                    }

            answer = "".join(parts)

            result = self.build_result(
                route=route,
                answer=answer,
                request_id=request_id,
                start_time=start_time,
            )

            logger.info(
                "Streaming agent %s: intent=%s tool=%s reason=%s",
                request_id,
                route["intent"],
                route["tool_used"],
                route["routing_reason"],
            )

            return result

        except Exception:

            logger.exception(
                "Streaming agent request %s failed",
                request_id,
            )

            raise
