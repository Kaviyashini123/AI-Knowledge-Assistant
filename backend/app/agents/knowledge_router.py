
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.vector_store import VectorStore
from backend.app.core.config import RAG_MAX_DISTANCE


class KnowledgeRouter:
    """Assess whether relevant knowledge base content exists."""

    def __init__(self):
        self.vector_store = VectorStore()
        self.embedding_service = EmbeddingService()

    def assess(self, question: str) -> dict:
        """Evaluate available document evidence for a question."""

        if not question.strip():
            raise ValueError("Question cannot be empty.")

        if self.vector_store.count() == 0:
            return {
                "has_relevant_context": False,
                "best_distance": None,
                "matched_chunks": 0,
                "reason": "empty_knowledge_base"
            }

        query_embedding = (
            self.embedding_service.generate_query_embedding(
                question
            )
        )

        chunks = self.vector_store.search(
            query_embedding=query_embedding,
            top_k=3,
            max_distance=RAG_MAX_DISTANCE
        )

        if not chunks:
            return {
                "has_relevant_context": False,
                "best_distance": None,
                "matched_chunks": 0,
                "reason": "no_relevant_context"
            }

        best_distance = min(
            chunk["distance"] for chunk in chunks
        )

        return {
            "has_relevant_context": True,
            "best_distance": round(best_distance, 4),
            "matched_chunks": len(chunks),
            "reason": "relevant_chunks_found"
        }
