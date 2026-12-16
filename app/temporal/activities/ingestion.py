import json
from pathlib import Path

from langchain_core.documents import Document
from temporalio import activity

from app.repositories.vector_store_repository import VectorStoreRepository
from app.services.document_service import DocumentService
from app.utils.doc_chunk_writing import spill_path_for_upload, write_documents_to_jsonl, read_documents_from_jsonl_batch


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


@activity.defn(name="parse_documents_to_jsonl_activity")
async def parse_documents_to_jsonl_activity(local_path: str, filename: str) -> dict:
    upload_path: Path = Path(local_path)
    write_path: Path = spill_path_for_upload(upload_path, filename, "parsed")

    activity.logger.info(f"Parsing documents from {local_path} to {write_path}")

    service = DocumentService()
    docs: list[Document] = service.load_file(Path(local_path), source_name=filename)

    records_written = write_documents_to_jsonl(write_path, docs)

    return {"write_path": str(write_path), "records_written": records_written, "stage": "parsed"}


@activity.defn(name="chunk_documents_activity")
async def chunk_documents_activity(document_dicts: list[dict]) -> list[dict]:
    activity.logger.info(f"Chunking {len(document_dicts)} documents")

    service = DocumentService()
    chunked_docs: list[Document] = service.split_documents(_from_dicts(payload=document_dicts))
    return _to_dicts(chunked_docs)


@activity.defn(name="chunk_documents_from_jsonl_activity")
async def chunk_documents_from_jsonl_activity(parsed_documents_path: str, filename: str) -> dict:
    activity.logger.info(f"Chunking documents from {parsed_documents_path}")

    parsed_path: Path = Path(parsed_documents_path)

    documents: list[Document] = []

    with parsed_path.open(mode="r", encoding="utf-8") as reader:

        for line_number, line in enumerate(reader):

            if line_number % 500 == 0:
                activity.heartbeat(f"Reading parsed line {line_number} from {parsed_path}")

                text = line.strip()
                if not text:
                    continue

                payload = json.loads(text)
                documents.append(
                    Document(
                        page_content=payload["page_content"],
                        metadata=payload["metadata"]
                    )
                )

    upload_path: Path = parsed_path.parent.parent / Path(filename).name
    write_path = spill_path_for_upload(upload_path, filename, "chunks")

    service = DocumentService()
    chunked_docs: list[Document] = service.split_documents(documents)

    records_written = write_documents_to_jsonl(write_path, chunked_docs)
    activity.logger.info(f"Chunked {records_written} chunks to {write_path}")

    return {"write_path": str(write_path), "records_written": records_written, "stage": "chunked"}


@activity.defn(name="index_documents_activity")
async def index_documents_activity(chunk_dicts: list[dict]) -> int:
    if not chunk_dicts:
        return 0
    repo = VectorStoreRepository()
    ids = repo.add_documents(_from_dicts(chunk_dicts))
    activity.logger.info(f"Indexed {len(ids)} chunks")
    return len(ids)


@activity.defn(name="index_documents_from_jsonl_activity")
async def index_documents_from_jsonl_activity(chunks_path: str, offset: int, batch_size: int) -> int:
    chunked_path: Path = Path(chunks_path)

    batch = read_documents_from_jsonl_batch(chunked_path, offset, batch_size)

    if not batch:
        return 0

    ids = VectorStoreRepository().add_documents(batch)

    activity.heartbeat(f"Indexed {len(ids)} chunks from offset {offset}")
    activity.logger.info(f"Indexed {len(ids)} chunks from {chunks_path} at offset {offset}")

    return len(ids)
