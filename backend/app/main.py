
from fastapi import FastAPI

from backend.app.api.chat import (
    router as chat_router,
)

from backend.app.api.chat_stream import (
    router as chat_stream_router,
)

from backend.app.api.documents import (
    router as documents_router,
)

from backend.app.api.conversations import (
    router as conversations_router,
)


app = FastAPI(
    title="Intelligent AI Knowledge Assistant",
    description=(
        "An Agentic RAG-powered document "
        "intelligence chatbot."
    ),
    version="0.1.0",
)


@app.get("/")
def home():

    return {
        "message": (
            "Welcome to Intelligent AI "
            "Knowledge Assistant!"
        ),
        "status": "running",
    }


@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "service": "AI Knowledge Assistant API",
    }


app.include_router(
    chat_router,
    prefix="/api",
    tags=["Chat"],
)

app.include_router(
    chat_stream_router,
    prefix="/api",
    tags=["Streaming Chat"],
)

app.include_router(
    documents_router,
    prefix="/api/documents",
    tags=["Documents"],
)

app.include_router(
    conversations_router,
)
