
from fastapi import FastAPI

app = FastAPI(
    title="Intelligent AI Knowledge Assistant",
    description="An Agentic RAG-powered document intelligence chatbot.",
    version="0.1.0",
)


@app.get("/")
def home():
    return {
        "message": "Welcome to Intelligent AI Knowledge Assistant!",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "AI Knowledge Assistant API",
    }
