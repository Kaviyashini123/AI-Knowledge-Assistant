"""Test ingestion with real extraction/chunking and isolated service doubles."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from backend.app.services import document_ingestion as module


class DocumentIngestionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.path = self.directory / "uploaded.txt"
        self.path.write_text("A machine learning document.", encoding="utf-8")
        self.embedding = Mock()
        self.store = Mock()
        self.embedding.generate_embeddings.side_effect = lambda chunks: [
            [float(i + 1), 0.1] for i in range(len(chunks))
        ]
        self.store.add_chunks.side_effect = lambda **kwargs: len(kwargs["chunks"])
        for name, value in [("EmbeddingService", self.embedding), ("VectorStore", self.store)]:
            patcher = patch.object(module, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.service = module.DocumentIngestionService()

    def test_actual_text_extraction_and_chunking_ingestion_flow(self):
        text = "abcdefghijklmnopqrstuvwxyz" * 50
        self.path.write_text(text, encoding="utf-8")
        expected_chunks = [text[:1000], text[800:]]
        result = self.service.ingest_document(str(self.path), "doc-a", "Original.txt")
        self.embedding.generate_embeddings.assert_called_once_with(expected_chunks)
        self.store.add_chunks.assert_called_once_with(
            chunks=expected_chunks, embeddings=[[1.0, 0.1], [2.0, 0.1]],
            document_name="Original.txt", document_id="doc-a",
        )
        self.assertEqual(result, {
            "document_name": "Original.txt", "document_id": "doc-a",
            "total_chunks": 2, "stored_chunks": 2, "status": "success",
        })

    def test_default_name_uses_file_basename(self):
        result = self.service.ingest_document(str(self.path), "doc-a")
        self.assertEqual(result["document_name"], "uploaded.txt")
        self.assertEqual(self.store.add_chunks.call_args.kwargs["document_name"], "uploaded.txt")

    def test_missing_or_empty_document_does_not_embed_or_store(self):
        with self.assertRaises(FileNotFoundError):
            self.service.ingest_document(str(self.directory / "missing.txt"), "doc-a")
        self.path.write_text(" \n ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "No readable text"):
            self.service.ingest_document(str(self.path), "doc-a")
        self.embedding.generate_embeddings.assert_not_called()
        self.store.add_chunks.assert_not_called()

    def test_empty_chunk_result_stops_ingestion(self):
        with patch.object(self.service.text_chunker, "split_text", return_value=[]):
            with self.assertRaisesRegex(ValueError, "No text chunks"):
                self.service.ingest_document(str(self.path), "doc-a")
        self.embedding.generate_embeddings.assert_not_called()
        self.store.add_chunks.assert_not_called()

    def test_embedding_failure_prevents_storage(self):
        self.embedding.generate_embeddings.side_effect = RuntimeError("Simulated embedding failure")
        with self.assertRaisesRegex(RuntimeError, "Simulated embedding failure"):
            self.service.ingest_document(str(self.path), "doc-a")
        self.store.add_chunks.assert_not_called()

    def test_storage_failure_propagates_instead_of_reporting_success(self):
        self.store.add_chunks.side_effect = RuntimeError("Simulated storage failure")
        with self.assertRaisesRegex(RuntimeError, "Simulated storage failure"):
            self.service.ingest_document(str(self.path), "doc-a")
        self.embedding.generate_embeddings.assert_called_once()
        self.store.add_chunks.assert_called_once()
