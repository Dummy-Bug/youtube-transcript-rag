import uuid
from pathlib import Path
from uuid import uuid4

from langchain_core.documents import Document

from app.configs.settings import get_settings
from app.repositories.vector_store_repository import VectorStoreRepository
from app.services.document_service import DocumentService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class IngestionService:

    def __init__(self) -> None:
        self.settings = get_settings()
        self.document_service = DocumentService()
        self.vector_store_repository = VectorStoreRepository()

    def save_upload_batch(self, file_pairs: list[tuple[str, bytes]]) -> tuple[str, list[Path]]:
        """Save a batch of files to the upload directory."""

        batch_id = str(uuid.uuid4())
        batch_dir = Path(self.settings.upload_dir) / batch_id
        batch_dir.mkdir(parents=True, exist_ok=True)

        paths: list[Path] = []

        for file_name, file_content in file_pairs:
            safe_name = Path(file_name).name
            destination = batch_dir / safe_name
            destination.write_bytes(file_content)
            paths.append(destination)
            logger.info(f"Uploaded {file_name} to {destination}")
        return batch_id, paths

    def ingest_file_at_path(self, file_path: Path, source_name: str | None = None) -> dict:
        name = source_name or file_path.name

        chunks: list[Document] = self.document_service.process_file(file_path, name)

        if not chunks:
            return {"filename": name, "chunks_created": 0, "document_ids": []}

        ids = self.vector_store_repository.add_documents(chunks)
        return {"filename": name, "chunks_created": len(chunks), "document_ids": ids}

    def ingest_files_sync(self, file_pairs: list[tuple[str, bytes]]) -> dict:
        _, paths = self.save_upload_batch(file_pairs)

        results: list[dict] = []
        for path in paths:
            results.append(self.ingest_file_at_path(path))

        total_chunks = sum(result["chunks_created"] for result in results)

        return {
            "chunks_created": total_chunks,
            "files": results,
            "files_total": len(results),
            "message": "Documents uploaded and indexed successfully",
        }
