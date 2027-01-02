"""Offline document-processing tests using real temporary documents."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document

from backend.app.services.document_processor import DocumentProcessor


def _write_pdf(path, page_texts):
    """Write a minimal valid PDF with built-in Helvetica and no extra packages."""
    objects = []
    page_ids = [4 + 2 * i for i in range(len(page_texts))]
    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for page_id, text in zip(page_ids, page_texts):
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 50 700 Td ({escaped}) Tj ET".encode("ascii")
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                "/Resources << /Font << /F1 3 0 R >> >> "
                f"/Contents {page_id + 1} 0 R >>"
            ).encode("ascii")
        )
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )

    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{index} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    startxref = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{startxref}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(data)


class DocumentProcessorTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.processor = DocumentProcessor()

    def test_txt_extraction_strips_outer_whitespace(self):
        path = self.directory / "sample.txt"
        path.write_text("  First line\nSecond line  ", encoding="utf-8")
        self.assertEqual(self.processor.extract_text(str(path)), "First line\nSecond line")

    def test_txt_utf8_bom_and_unicode(self):
        path = self.directory / "sample.txt"
        path.write_text("AI notes — வணக்கம்", encoding="utf-8-sig")
        self.assertEqual(self.processor.extract_text(str(path)), "AI notes — வணக்கம்")

    def test_uppercase_extension_supported(self):
        path = self.directory / "NOTES.TXT"
        path.write_text("Knowledge base", encoding="utf-8")
        self.assertEqual(self.processor.extract_text(str(path)), "Knowledge base")

    def test_docx_extracts_nonempty_paragraphs_in_order(self):
        path = self.directory / "sample.docx"
        document = Document()
        document.add_paragraph("First paragraph")
        document.add_paragraph("   ")
        document.add_paragraph("Second paragraph")
        document.save(str(path))
        self.assertEqual(
            self.processor.extract_text(str(path)), "First paragraph\nSecond paragraph"
        )

    def test_pdf_extracts_multiple_pages_in_order(self):
        path = self.directory / "sample.pdf"
        _write_pdf(path, ["First page", "Second page"])
        text = self.processor.extract_text(str(path))
        self.assertIn("First page", text)
        self.assertIn("Second page", text)
        self.assertLess(text.index("First page"), text.index("Second page"))

    def test_missing_file_rejected(self):
        with self.assertRaisesRegex(FileNotFoundError, "Document not found"):
            self.processor.extract_text(str(self.directory / "missing.txt"))

    def test_directory_rejected(self):
        path = self.directory / "directory.txt"
        path.mkdir()
        with self.assertRaises(FileNotFoundError):
            self.processor.extract_text(str(path))

    def test_unsupported_extension_rejected(self):
        path = self.directory / "sample.csv"
        path.write_text("one,two", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unsupported file format"):
            self.processor.extract_text(str(path))

    def test_empty_txt_rejected(self):
        path = self.directory / "empty.txt"
        path.write_text(" \n\t ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "No readable text"):
            self.processor.extract_text(str(path))

    def test_empty_docx_rejected(self):
        path = self.directory / "empty.docx"
        Document().save(str(path))
        with self.assertRaisesRegex(ValueError, "No readable text"):
            self.processor.extract_text(str(path))

    def test_pdf_with_no_text_rejected(self):
        path = self.directory / "empty.pdf"
        _write_pdf(path, [""])
        with self.assertRaisesRegex(ValueError, "No readable text"):
            self.processor.extract_text(str(path))
