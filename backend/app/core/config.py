
import os
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Gemini configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)
EMBEDDING_MODEL = "gemini-embedding-001"


def get_gemini_api_key() -> str:
    """Return the Gemini API key or raise an error if missing."""
    if not GEMINI_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY is missing. Check your .env file."
        )

    return GEMINI_API_KEY

# RAG retrieval configuration
RAG_TOP_K = 3
RAG_MAX_DISTANCE = 0.35
