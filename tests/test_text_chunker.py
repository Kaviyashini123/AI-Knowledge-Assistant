"""Deterministic tests of character-based chunking."""

import unittest

from backend.app.services.text_chunker import TextChunker


class TextChunkerTests(unittest.TestCase):
    def test_default_configuration(self):
        chunker = TextChunker()
        self.assertEqual(chunker.chunk_size, 1000)
        self.assertEqual(chunker.chunk_overlap, 200)

    def test_empty_text_returns_no_chunks(self):
        chunker = TextChunker(chunk_size=10, chunk_overlap=2)
        self.assertEqual(chunker.split_text(""), [])
        self.assertEqual(chunker.split_text(" \n\t "), [])

    def test_short_text_produces_single_trimmed_chunk(self):
        chunker = TextChunker(chunk_size=20, chunk_overlap=4)
        self.assertEqual(chunker.split_text("  AI systems  "), ["AI systems"])

    def test_exact_size_produces_one_chunk(self):
        chunker = TextChunker(chunk_size=10, chunk_overlap=2)
        self.assertEqual(chunker.split_text("0123456789"), ["0123456789"])

    def test_overlapping_chunks_preserve_order_and_tail(self):
        chunker = TextChunker(chunk_size=6, chunk_overlap=2)
        self.assertEqual(
            chunker.split_text("abcdefghijklmn"),
            ["abcdef", "efghij", "ijklmn"],
        )

    def test_zero_overlap_preserves_every_character(self):
        text = "abcdefghijklmn"
        chunks = TextChunker(chunk_size=5, chunk_overlap=0).split_text(text)
        self.assertEqual(chunks, ["abcde", "fghij", "klmn"])
        self.assertEqual("".join(chunks), text)

    def test_prefers_newline_boundary(self):
        chunks = TextChunker(chunk_size=12, chunk_overlap=0).split_text(
            "abcdefgh\nijklmnopq"
        )
        self.assertEqual(chunks, ["abcdefgh", "ijklmnopq"])

    def test_prefers_sentence_boundary_when_possible(self):
        chunks = TextChunker(chunk_size=12, chunk_overlap=0).split_text(
            "abcdefgh. ijklmnopq"
        )
        self.assertEqual(chunks, ["abcdefgh.", "ijklmnopq"])

    def test_chunk_size_limit_for_large_text(self):
        text = "abcdefghijklmnopqrstuvwxyz" * 200
        chunks = TextChunker(chunk_size=80, chunk_overlap=15).split_text(text)
        self.assertTrue(chunks)
        self.assertTrue(all(0 < len(chunk) <= 80 for chunk in chunks))
        self.assertEqual(chunks[0], text[:80])
        reconstructed = chunks[0] + "".join(chunk[15:] for chunk in chunks[1:])
        self.assertEqual(reconstructed, text)

    def test_high_overlap_still_makes_forward_progress(self):
        chunks = TextChunker(chunk_size=4, chunk_overlap=3).split_text("abcdef")
        self.assertEqual(chunks, ["abcd", "bcde", "cdef"])

    def test_invalid_configuration_rejected(self):
        for size, overlap in [(0, 0), (-1, 0), (10, -1), (10, 10), (10, 11)]:
            with self.subTest(size=size, overlap=overlap):
                with self.assertRaises(ValueError):
                    TextChunker(chunk_size=size, chunk_overlap=overlap)
