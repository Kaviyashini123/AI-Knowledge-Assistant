import re


# Only complete, unambiguous casual messages
# are eligible for the fast path.

SIMPLE_CASUAL_MESSAGES = frozenset({
    "hi",
    "hello",
    "hey",
    "hey there",
    "hello there",
    "hi there",
    "good morning",
    "good afternoon",
    "good evening",
    "good night",
    "thanks",
    "thank you",
    "thanks a lot",
    "thank you very much",
    "bye",
    "goodbye",
    "see you",
    "how are you",
})


def normalize_message(message: str) -> str:
    """Normalize text for exact fast-path matching."""

    normalized = message.casefold().strip()

    normalized = re.sub(
        r"[.!?,]+$",
        "",
        normalized,
    )

    normalized = " ".join(normalized.split())

    return normalized


def is_simple_casual_message(message: str) -> bool:
    """Detect unambiguous casual messages locally."""

    return (
        normalize_message(message)
        in SIMPLE_CASUAL_MESSAGES
    )