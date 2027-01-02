"""Vector store unit tests and isolated real ChromaDB integration tests.

All vectors are supplied explicitly; no Gemini or embedding model is called.
The real database constructor is redirected to a unique temporary directory.
"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from backend.app.services import vector_store as vector_module


class VectorStoreUnitTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.collection = self.client.get_or_create_collection.return_value
        self.collection.count.return_value = 0
        patcher = patch.object(
            vector_module.chromadb, "PersistentClient", return_value=self.client
        )
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.store = vector_module.VectorStore()

    def test_constructor_configures_cosine_collection(self):
        self.factory.assert_called_once()
        self.client.get_or_create_collection.assert_called_once_with(
            name="knowledge_documents", metadata={"hnsw:space": "cosine"}
        )

    def test_add_chunks_creates_document_metadata_and_ids(self):
        chunks = ["first", "second"]
        vectors = [[1.0, 0.0], [0.0, 1.0]]
        self.assertEqual(self.store.add_chunks(chunks, vectors, "notes.txt", "doc-a"), 2)
        self.collection.add.assert_called_once_with(
            ids=["doc-a_0", "doc-a_1"], documents=chunks, embeddings=vectors,
            metadatas=[
                {"document_id": "doc-a", "source": "notes.txt", "chunk_index": 0},
                {"document_id": "doc-a", "source": "notes.txt", "chunk_index": 1},
            ],
        )

    def test_empty_add_is_noop(self):
        self.assertEqual(self.store.add_chunks([], [], "notes.txt", "doc-a"), 0)
        self.collection.add.assert_not_called()

    def test_mismatched_embeddings_rejected(self):
        with self.assertRaisesRegex(ValueError, "must match"):
            self.store.add_chunks(["first"], [], "notes.txt", "doc-a")
        self.collection.add.assert_not_called()

    def test_invalid_search_arguments_rejected(self):
        for vector, top_k, distance in [
            ([], 3, 0.35), ([1.0], 0, 0.35), ([1.0], -1, 0.35),
            ([1.0], 3, -0.1), ([1.0], 3, 2.1),
        ]:
            with self.subTest(vector=vector, top_k=top_k, distance=distance):
                with self.assertRaises(ValueError):
                    self.store.search(vector, top_k=top_k, max_distance=distance)
        self.collection.query.assert_not_called()

    def test_empty_search_results(self):
        for documents in [[], [[]]]:
            self.collection.query.return_value = {
                "documents": documents, "metadatas": [[]], "distances": [[]]
            }
            self.assertEqual(self.store.search([1.0, 0.0]), [])

    def test_search_filters_distance_and_preserves_rank(self):
        metadatas = [
            {"document_id": "doc-a", "source": "a.txt", "chunk_index": 0},
            {"document_id": "doc-a", "source": "a.txt", "chunk_index": 1},
            {"document_id": "doc-b", "source": "b.txt", "chunk_index": 0},
            {"document_id": "doc-c", "source": "c.txt", "chunk_index": 0},
        ]
        self.collection.query.return_value = {
            "documents": [["first", "second", "third", "irrelevant"]],
            "metadatas": [metadatas],
            "distances": [[0.1, 0.2, 0.35, 0.8]],
        }
        results = self.store.search([1.0, 0.0], top_k=4, max_distance=0.35)
        self.assertEqual([item["text"] for item in results], ["first", "second", "third"])
        self.assertEqual(results[0]["metadata"], metadatas[0])
        self.assertEqual(results[2]["distance"], 0.35)
        self.collection.query.assert_called_once_with(
            query_embeddings=[[1.0, 0.0]], n_results=4,
            include=["documents", "metadatas", "distances"],
        )

    def test_unique_documents_keeps_best_ranked_chunk_per_document(self):
        self.collection.query.return_value = {
            "documents": [["first", "duplicate", "other"]],
            "metadatas": [[
                {"document_id": "a"}, {"document_id": "a"}, {"document_id": "b"},
            ]],
            "distances": [[0.1, 0.2, 0.3]],
        }
        results = self.store.search([1.0], top_k=3, max_distance=1.0, unique_documents=True)
        self.assertEqual([item["text"] for item in results], ["first", "other"])

    def test_list_documents_aggregates_chunk_counts(self):
        self.collection.get.return_value = {"metadatas": [
            {"document_id": "a", "source": "a.txt", "chunk_index": 0},
            {"document_id": "b", "source": "b.txt", "chunk_index": 0},
            {"document_id": "a", "source": "a.txt", "chunk_index": 1},
        ]}
        result = {item["document_id"]: item for item in self.store.list_documents()}
        self.assertEqual(result, {
            "a": {"document_id": "a", "document_name": "a.txt", "total_chunks": 2},
            "b": {"document_id": "b", "document_name": "b.txt", "total_chunks": 1},
        })
        self.collection.get.assert_called_once_with(include=["metadatas"])

    def test_list_documents_handles_empty_metadata(self):
        for metadata in [None, []]:
            self.collection.get.return_value = {"metadatas": metadata}
            self.assertEqual(self.store.list_documents(), [])

    def test_delete_document_removes_only_matching_ids(self):
        self.collection.get.return_value = {"ids": ["doc-a_0", "doc-a_1"]}
        self.assertEqual(self.store.delete_document("doc-a"), 2)
        self.collection.get.assert_called_once_with(
            where={"document_id": "doc-a"}, include=[]
        )
        self.collection.delete.assert_called_once_with(ids=["doc-a_0", "doc-a_1"])

    def test_delete_missing_document_is_noop(self):
        self.collection.get.return_value = {"ids": []}
        self.assertEqual(self.store.delete_document("missing"), 0)
        self.collection.delete.assert_not_called()

    def test_blank_document_id_rejected(self):
        with self.assertRaises(ValueError):
            self.store.delete_document("  ")
        with self.assertRaises(ValueError):
            self.store.get_document_chunks("  ")
        self.collection.get.assert_not_called()

    def test_document_chunks_sorted_by_original_index(self):
        self.collection.get.return_value = {
            "documents": ["last", "first", "middle"],
            "metadatas": [
                {"document_id": "a", "chunk_index": 2},
                {"document_id": "a", "chunk_index": 0},
                {"document_id": "a", "chunk_index": 1},
            ],
        }
        result = self.store.get_document_chunks("a")
        self.assertEqual([item["text"] for item in result], ["first", "middle", "last"])
        self.assertEqual([item["metadata"]["chunk_index"] for item in result], [0, 1, 2])
        self.collection.get.assert_called_once_with(
            where={"document_id": "a"}, include=["documents", "metadatas"]
        )

    def test_count_returns_collection_count(self):
        self.collection.count.return_value = 7
        self.assertEqual(self.store.count(), 7)


class VectorStoreIntegrationTests(unittest.TestCase):
    def setUp(self):
        # Chroma may keep SQLite/index file handles open on Windows.
        # A unique temporary directory prevents interference with user data.
        self.temporary = TemporaryDirectory(prefix="nexus-chroma-", ignore_cleanup_errors=True)
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "isolated_db"

        from chromadb.config import Settings

        original_factory = vector_module.chromadb.PersistentClient

        def isolated_factory(*args, **kwargs):
            return original_factory(
                path=str(self.path),
                settings=Settings(anonymized_telemetry=False),
            )

        patcher = patch.object(
            vector_module.chromadb, "PersistentClient", side_effect=isolated_factory
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = vector_module.VectorStore()

    def seed(self):
        self.store.add_chunks(
            ["Exact match", "Related chunk"],
            [[1.0, 0.0, 0.0], [0.8, 0.6, 0.0]], "first.txt", "a",
        )
        self.store.add_chunks(
            ["Another related document"],
            [[0.9, 0.435889894, 0.0]], "second.txt", "b",
        )
        self.store.add_chunks(
            ["Unrelated document"], [[0.0, 1.0, 0.0]], "third.txt", "c",
        )

    def test_real_chroma_insert_list_order_and_count(self):
        self.assertEqual(self.store.count(), 0)
        self.seed()
        self.assertEqual(self.store.count(), 4)
        documents = {d["document_id"]: d["total_chunks"] for d in self.store.list_documents()}
        self.assertEqual(documents, {"a": 2, "b": 1, "c": 1})
        self.assertEqual(
            [chunk["text"] for chunk in self.store.get_document_chunks("a")],
            ["Exact match", "Related chunk"],
        )

    def test_real_chroma_cosine_search_and_unique_documents(self):
        self.seed()
        results = self.store.search([1.0, 0.0, 0.0], top_k=4, max_distance=0.35)
        self.assertEqual(
            [r["text"] for r in results],
            ["Exact match", "Another related document", "Related chunk"],
        )
        self.assertAlmostEqual(results[0]["distance"], 0.0, places=5)
        self.assertTrue(all(r["distance"] <= 0.35 for r in results))
        unique = self.store.search(
            [1.0, 0.0, 0.0], top_k=4, max_distance=0.35, unique_documents=True
        )
        self.assertEqual([r["metadata"]["document_id"] for r in unique], ["a", "b"])

    def test_real_chroma_delete_preserves_other_documents(self):
        self.seed()
        self.assertEqual(self.store.delete_document("a"), 2)
        self.assertEqual(self.store.count(), 2)
        self.assertEqual(self.store.get_document_chunks("a"), [])
        self.assertEqual({d["document_id"] for d in self.store.list_documents()}, {"b", "c"})
        self.assertEqual(self.store.delete_document("a"), 0)

    def test_reopening_store_reads_same_persistent_directory(self):
        self.seed()
        reopened = vector_module.VectorStore()
        self.assertEqual(reopened.count(), 4)
        self.assertEqual(
            [c["text"] for c in reopened.get_document_chunks("a")],
            ["Exact match", "Related chunk"],
        )
