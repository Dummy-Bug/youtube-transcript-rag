import json
from pathlib import Path

from langchain_core.documents import Document


def staging_directory_for_upload(upload_path: Path) -> Path:
    directory: Path = upload_path.parent / "staging"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def spill_path_for_upload(upload_path: Path, file_name: str, stage: str) -> Path:
    stem = Path(file_name).stem
    directory: Path = staging_directory_for_upload(upload_path)
    return directory / f"{stage}.{stem}.jsonl"


def write_documents_to_jsonl(path: Path, documents: list[Document]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with path.open(mode="w", encoding="utf-8") as writer:
        for doc in documents:
            record = {"page_content": doc.page_content, "metadata": doc.metadata}
            writer.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1

    return count


def read_documents_from_jsonl_batch(path: Path, offset: int, limit: int) -> list[Document]:
    documents: list[Document] = []

    if limit <= 0:
        limit = 10

    with path.open(mode="r", encoding="utf-8") as reader:

        for line_number, line in enumerate(reader):

            if line_number < offset:
                continue
            if len(documents) >= limit:
                break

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

    return documents

