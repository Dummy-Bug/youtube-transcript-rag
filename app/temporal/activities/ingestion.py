from pathlib import Path

from langchain_core.documents import Document
from temporalio import activity

from app.repositories.vector_store_repository import VectorStoreRepository
from app.services.document_service import DocumentService


def _to_dicts(documents: list[Document]) -> list[dict]:
    return [{"page_content": doc.page_content, "metadata": doc.metadata} for doc in documents]


def _from_dicts(payload: list[dict]) -> list[Document]:
    return [Document(page_content=d["page_content"], metadata=d["metadata"]) for d in payload]


@activity.defn(name="parse_documents_activity")
async def parse_documents_activity(local_path: str, filename: str) -> list[dict]:
    activity.logger.info(f"Parsing documents from {local_path} with filename {filename}")

    service = DocumentService()
    docs: list[Document] = service.load_file(Path(local_path), source_name=filename)
    return _to_dicts(docs)


@activity.defn(name="chunk_documents_activity")
async def chunk_documents_activity(document_dicts: list[dict]) -> list[dict]:
    activity.logger.info(f"Chunking {len(document_dicts)} documents")

    service = DocumentService()
    chunked_docs: list[Document] = service.split_documents(_from_dicts(payload=document_dicts))
    return _to_dicts(chunked_docs)


@activity.defn(name="index_documents_activity")
async def index_documents_activity(chunk_dicts: list[dict]) -> int:
    if not chunk_dicts:
        return 0
    repo = VectorStoreRepository()
    ids = repo.add_documents(_from_dicts(chunk_dicts))
    activity.logger.info(f"Indexed {len(ids)} chunks")
    return len(ids)
