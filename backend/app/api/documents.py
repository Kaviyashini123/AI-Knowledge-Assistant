
import uuid
from pathlib import Path
import re

from backend.app.services.vector_store import VectorStore

from fastapi import APIRouter, UploadFile, File, HTTPException

from backend.app.services.document_ingestion import (
    DocumentIngestionService
)


router = APIRouter()

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    """Upload and ingest a PDF, DOCX or TXT document."""

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No filename provided."
        )

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF, DOCX and TXT files are supported."
        )

    document_id = uuid.uuid4().hex
    safe_filename = f"{document_id}{extension}"
    file_path = UPLOAD_DIR / safe_filename

    try:
        content = await file.read(MAX_FILE_SIZE + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is empty."
            )

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File size exceeds the 10 MB limit."
            )

        file_path.write_bytes(content)

        service = DocumentIngestionService()

        original_filename = Path(file.filename).name

        result = service.ingest_document(
            file_path=str(file_path),
            document_id=document_id,
            document_name=original_filename
)

        return {
            "message": "Document uploaded and processed successfully.",
            **result
        }

    except HTTPException:
        raise

    except (ValueError, FileNotFoundError) as error:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Unable to process the uploaded document."
        )

    finally:
        await file.close()

@router.get("/")
def list_documents():
    """List all uploaded documents."""

    try:
        vector_store = VectorStore()
        documents = vector_store.list_documents()

        return {
            "total_documents": len(documents),
            "total_chunks": vector_store.count(),
            "documents": documents
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve documents."
        )


@router.delete("/{document_id}")
def delete_document(document_id: str):
    """Delete a document and its stored chunks."""

    if not re.fullmatch(r"[a-f0-9]{32}", document_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid document ID."
        )

    try:
        vector_store = VectorStore()

        deleted_chunks = vector_store.delete_document(
            document_id
        )

        if deleted_chunks == 0:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        # Remove the original uploaded file, if it exists.
        for file_path in UPLOAD_DIR.glob(f"{document_id}.*"):
            file_path.unlink(missing_ok=True)

        return {
            "message": "Document deleted successfully.",
            "document_id": document_id,
            "deleted_chunks": deleted_chunks
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to delete the document."
        )
