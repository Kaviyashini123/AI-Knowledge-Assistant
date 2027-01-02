
import json

from enum import Enum
from typing import Any


class StreamEvent(str, Enum):
    """Supported Nexus AI streaming event types."""

    START = "start"
    STATUS = "status"
    DELTA = "delta"
    SOURCES = "sources"
    METADATA = "metadata"
    ERROR = "error"
    DONE = "done"


def encode_event(
    event: StreamEvent,
    data: dict[str, Any],
) -> str:
    """Encode a structured event using the SSE protocol."""

    payload = json.dumps(
        data,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )

    return (
        f"event: {event.value}\n"
        f"data: {payload}\n\n"
    )


def start_event(
    request_id: str,
    mode: str,
) -> str:

    return encode_event(
        StreamEvent.START,
        {
            "request_id": request_id,
            "mode": mode,
        },
    )


def status_event(
    stage: str,
    message: str,
) -> str:

    return encode_event(
        StreamEvent.STATUS,
        {
            "stage": stage,
            "message": message,
        },
    )


def delta_event(text: str) -> str:

    return encode_event(
        StreamEvent.DELTA,
        {
            "text": text,
        },
    )


def sources_event(
    sources: list[dict[str, Any]],
) -> str:

    return encode_event(
        StreamEvent.SOURCES,
        {
            "sources": sources,
        },
    )


def metadata_event(
    metadata: dict[str, Any],
) -> str:

    return encode_event(
        StreamEvent.METADATA,
        metadata,
    )


def error_event(
    message: str,
    code: str = "stream_error",
    retryable: bool = False,
) -> str:

    return encode_event(
        StreamEvent.ERROR,
        {
            "message": message,
            "code": code,
            "retryable": retryable,
        },
    )


def done_event(
    request_id: str,
    execution_time_ms: float,
    conversation_id: str | None = None,
) -> str:

    return encode_event(
        StreamEvent.DONE,
        {
            "request_id": request_id,
            "execution_time_ms": execution_time_ms,
            "conversation_id": conversation_id,
        },
    )
