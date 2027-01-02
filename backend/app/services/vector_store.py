
from pathlib import Path

import chromadb

from backend.app.core.config import (
    RAG_TOP_K,
    RAG_MAX_DISTANCE
)

class VectorStore:
    """Store and retrieve document chunks using ChromaDB."""

    def __init__(self):
        # Keep the database inside the project directory.
        project_root = Path(__file__).resolve().parents[3]
        database_path = project_root / "chroma_db"

        self.client = chromadb.PersistentClient(
            path=str(database_path)
        )

        self.collection = self.client.get_or_create_collection(
            name="knowledge_documents",
            metadata={"hnsw:space": "cosine"}
        )

    def add_chunks(
        self,
        chunks: list[str],
        embeddings: list[list[float]],
        document_name: str,
        document_id: str
    ) -> int:
        """Add document chunks and their embeddings."""

        if len(chunks) != len(embeddings):
            raise ValueError(
                "The number of chunks and embeddings must match."
            )

        if not chunks:
            return 0

        ids = [
            f"{document_id}_{index}"
            for index in range(len(chunks))
        ]

        metadatas = [
            {
                "document_id": document_id,
                "source": document_name,
                "chunk_index": index
            }
            for index in range(len(chunks))
        ]

        self.collection.add(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas
        )

        return len(chunks)


    def search(
        self,
        query_embedding: list[float],
        top_k: int = RAG_TOP_K,
        max_distance: float = RAG_MAX_DISTANCE,
        unique_documents: bool = False
) -> list[dict]:
        """Retrieve relevant document chunks using cosine distance."""

        if not query_embedding:
            raise ValueError("Query embedding cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        if max_distance < 0 or max_distance > 2:
            raise ValueError(
                "max_distance must be between 0 and 2."
    )

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"]
        )

        retrieved_chunks = []
        seen_documents = set()

        if not results["documents"] or not results["documents"][0]:
            return retrieved_chunks

        for document, metadata, distance in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
            # Exclude chunks that are not sufficiently relevant.
            if distance > max_distance:
                continue
            document_id = metadata["document_id"]

            if unique_documents and document_id in seen_documents:
                continue

            seen_documents.add(document_id)

            retrieved_chunks.append({
                "text": document,
                "metadata": metadata,
                "distance": distance
            })

        return retrieved_chunks


        retrieved_chunks = []

        if not results["documents"] or not results["documents"][0]:
            return retrieved_chunks

        for document, metadata, distance in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
            retrieved_chunks.append({
                "text": document,
                "metadata": metadata,
                "distance": distance
            })

        return retrieved_chunks

    def count(self) -> int:
        """Return the number of stored document chunks."""

        return self.collection.count()

    def list_documents(self) -> list[dict]:
        """Return all unique documents stored in ChromaDB."""

        results = self.collection.get(
            include=["metadatas"]
        )

        documents = {}

        for metadata in results["metadatas"] or []:
            document_id = metadata["document_id"]

            if document_id not in documents:
                documents[document_id] = {
                    "document_id": document_id,
                    "document_name": metadata["source"],
                    "total_chunks": 0
                }

            documents[document_id]["total_chunks"] += 1

        return list(documents.values())

    def delete_document(self, document_id: str) -> int:
        """Delete all chunks belonging to a document."""

        if not document_id.strip():
            raise ValueError("Document ID cannot be empty.")

        results = self.collection.get(
            where={"document_id": document_id},
            include=[]
        )

        ids = results["ids"]

        if not ids:
            return 0

        self.collection.delete(ids=ids)

        return len(ids)

    def get_document_chunks(
        self,
        document_id: str
    ) -> list[dict]:
        """Retrieve all chunks of a document in their original order."""

        if not document_id.strip():
            raise ValueError("Document ID cannot be empty.")

        results = self.collection.get(
            where={"document_id": document_id},
            include=["documents", "metadatas"]
        )

        chunks = []

        for text, metadata in zip(
            results["documents"] or [],
            results["metadatas"] or []
        ):
            chunks.append({
                "text": text,
                "metadata": metadata
            })

        chunks.sort(
            key=lambda chunk: chunk["metadata"]["chunk_index"]
        )

        return chunks
