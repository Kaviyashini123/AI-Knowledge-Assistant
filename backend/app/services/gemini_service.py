
from functools import lru_cache
from collections.abc import Iterator

from google import genai
from google.genai import types

from backend.app.core.config import (
    get_gemini_api_key,
    GEMINI_MODEL,
)


RETRYABLE_STATUS_CODES = (
    408,
    429,
    500,
    502,
    503,
    504,
)


@lru_cache(maxsize=1)
def get_gemini_client():
    """Reuse a resilient Gemini client within the backend process."""

    retry_options = types.HttpRetryOptions(
        attempts=3,
        initial_delay=1.0,
        max_delay=4.0,
        exp_base=2.0,
        jitter=0.5,
        http_status_codes=list(RETRYABLE_STATUS_CODES),
    )

    http_options = types.HttpOptions(
        retry_options=retry_options,
    )

    return genai.Client(
        api_key=get_gemini_api_key(),
        http_options=http_options,
    )


class GeminiService:
    """Handles standard and streaming Gemini generation."""

    def __init__(self):

        self.client = get_gemini_client()
        self.model = GEMINI_MODEL

    def generate_response(self, prompt: str) -> str:
        """Generate a complete AI response."""

        if not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
        )

        return (
            response.text
            or "Gemini returned an empty response."
        )

    def stream_response(
        self,
        prompt: str,
    ) -> Iterator[str]:
        """Yield text chunks progressively from Gemini."""

        if not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        stream = self.client.models.generate_content_stream(
            model=self.model,
            contents=prompt,
        )

        received_text = False

        try:

            for chunk in stream:

                text = chunk.text

                if not text:
                    continue

                received_text = True

                yield text

            if not received_text:
                raise RuntimeError(
                    "Gemini returned an empty streaming response."
                )

        finally:

            close_stream = getattr(
                stream,
                "close",
                None,
            )

            if callable(close_stream):
                close_stream()
