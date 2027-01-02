
from pathlib import Path

from backend.app.services.document_processor import DocumentProcessor
from backend.app.services.text_chunker import TextChunker
from backend.app.services.embedding_service import EmbeddingService
from backend.app.services.vector_store import VectorStore


class DocumentIngestionService:
    """Process documents and store their embeddings."""

    def __init__(self):
        self.document_processor = DocumentProcessor()
        self.text_chunker = TextChunker()
        self.embedding_service = EmbeddingService()
        self.vector_store = VectorStore()

    def ingest_document(
        self,
        file_path: str,
        document_id: str,
        document_name: str | None = None
    ) -> dict:
        """Extract, chunk, embed and store a document."""

        path = Path(file_path)
        display_name = document_name or path.name

        # 1. Extract document text.
        text = self.document_processor.extract_text(
            str(path)
        )

        # 2. Split the text into chunks.
        chunks = self.text_chunker.split_text(text)

        if not chunks:
            raise ValueError("No text chunks were generated.")

        # 3. Generate embeddings for each chunk.
        embeddings = self.embedding_service.generate_embeddings(
            chunks
        )

        # 4. Store chunks and embeddings in ChromaDB.
        stored_count = self.vector_store.add_chunks(
            chunks=chunks,
            embeddings=embeddings,
            document_name=display_name,
            document_id=document_id
        )

        return {
            "document_name": display_name,
            "document_id": document_id,
            "total_chunks": len(chunks),
            "stored_chunks": stored_count,
            "status": "success"
        }
