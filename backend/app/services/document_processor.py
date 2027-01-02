
from pathlib import Path

from pypdf import PdfReader
from docx import Document


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


class DocumentProcessor:
    """Extract text from supported document formats."""

    def extract_text(self, file_path: str) -> str:
        path = Path(file_path)

        if not path.exists() or not path.is_file():
            raise FileNotFoundError("Document not found.")

        extension = path.suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file format: {extension}"
            )

        if extension == ".pdf":
            text = self._extract_pdf(path)

        elif extension == ".docx":
            text = self._extract_docx(path)

        else:
            text = self._extract_txt(path)

        text = text.strip()

        if not text:
            raise ValueError(
                "No readable text found in the document."
            )

        return text

    def _extract_pdf(self, path: Path) -> str:
        reader = PdfReader(str(path))

        pages = []

        for page in reader.pages:
            pages.append(page.extract_text() or "")

        return "\n".join(pages)

    def _extract_docx(self, path: Path) -> str:
        document = Document(str(path))

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        return "\n".join(paragraphs)

    def _extract_txt(self, path: Path) -> str:
        return path.read_text(encoding="utf-8-sig")
