"""Cooperative cancellation for synchronous SSE streams."""

import logging
from collections.abc import Iterator
from threading import Event

import anyio
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)


class StreamCancelled(Exception):
    """A disconnected client no longer needs this response."""


class CancellationToken:
    """Thread-safe, request-scoped cancellation signal."""

    def __init__(self):
        self._event = Event()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self) -> None:
        self._event.set()

    def check(self) -> None:
        if self.cancelled:
            raise StreamCancelled("Streaming request cancelled.")


_END = object()


def _advance(iterator, token: CancellationToken):
    token.check()
    try:
        item = next(iterator)
    except StopIteration:
        return _END
    token.check()
    return item


class CancellableStreamingResponse(StreamingResponse):
    """Listen for ASGI disconnects while a sync generator is working.

    Only this response consumes ASGI receive messages. Worker calls are
    not abandoned: the generator is closed after its active next() exits.
    """

    def __init__(
        self,
        content: Iterator[str],
        *,
        cancellation: CancellationToken,
        request_id: str,
        **kwargs,
    ):
        self._stream = iter(content)
        self.cancellation = cancellation
        self.request_id = request_id
        super().__init__(content, **kwargs)

    async def __call__(self, scope, receive, send):
        token = self.cancellation
        completed = False

        try:
            async with anyio.create_task_group() as group:

                async def watch_disconnect():
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            token.cancel()
                            group.cancel_scope.cancel()
                            return

                group.start_soon(watch_disconnect)
                try:
                    await send({
                        "type": "http.response.start",
                        "status": self.status_code,
                        "headers": self.raw_headers,
                    })

                    while True:
                        token.check()
                        # Default run_sync behavior waits for an active
                        # worker before allowing cancellation to unwind.
                        chunk = await anyio.to_thread.run_sync(
                            _advance, self._stream, token
                        )
                        token.check()
                        if chunk is _END:
                            break
                        if isinstance(chunk, str):
                            chunk = chunk.encode(self.charset)
                        await send({
                            "type": "http.response.body",
                            "body": chunk,
                            "more_body": True,
                        })
                        # Let the disconnect listener run between chunks.
                        await anyio.lowlevel.checkpoint()

                    token.check()
                    await send({
                        "type": "http.response.body",
                        "body": b"",
                        "more_body": False,
                    })
                    completed = True

                except (StreamCancelled, OSError):
                    token.cancel()
                finally:
                    if not completed:
                        token.cancel()
                    group.cancel_scope.cancel()
        finally:
            if not completed:
                token.cancel()
            # Never close a generator concurrently with next().
            close = getattr(self._stream, "close", None)
            try:
                if close is not None:
                    with anyio.CancelScope(shield=True):
                        await anyio.to_thread.run_sync(close)
            finally:
                if not completed:
                    logger.info(
                        "Streaming request cancelled or interrupted: request=%s",
                        self.request_id,
                    )

        if completed and self.background is not None:
            await self.background()
