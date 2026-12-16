from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from app.temporal.activities.ingestion import (
        chunk_documents_activity,
        index_documents_activity,
        parse_documents_activity, parse_documents_to_jsonl_activity, chunk_documents_from_jsonl_activity,
        index_documents_from_jsonl_activity,
    )

DEFAULT_INDEX_BATCH_SIZE = 100  # Ideally loaded from the environment


@dataclass
class FileIngestInput:
    filename: str
    local_path: str


@dataclass
class BatchIngestProgress:
    status: str = "RUNNING"
    files_total: int = 0
    files_completed: int = 0
    current_filename: str | None = None
    file_results: list[dict[str, Any]] = field(default_factory=list)


@workflow.defn(name="batch-ingestion-workflow")
class BatchIngestionWorkflow:
    """Workflow to ingest a batch of files into the vector store."""

    def __init__(self) -> None:
        self.progress = BatchIngestProgress()

    @workflow.query
    def get_progress(self) -> BatchIngestProgress:
        return self.progress

    @workflow.run
    async def run(self, files: list[FileIngestInput]) -> BatchIngestProgress:
        batch_size = DEFAULT_INDEX_BATCH_SIZE

        self.progress.files_total = len(files)
        self.progress.status = "RUNNING"

        for file in files:
            self.progress.current_filename = file.filename

            # doc_dicts = await workflow.execute_activity(
            #     parse_documents_activity,
            #     args=[file.local_path, file.filename],
            #     start_to_close_timeout=timedelta(minutes=30))

            parsed = await workflow.execute_activity(
                parse_documents_to_jsonl_activity,
                args=[file.local_path, file.filename],
                start_to_close_timeout=timedelta(minutes=30),
            )

            # chunk_dicts = await workflow.execute_activity(
            #     activity=chunk_documents_activity,
            #     args=[doc_dicts],
            #     start_to_close_timeout=timedelta(minutes=30))

            chunks = await workflow.execute_activity(
                chunk_documents_from_jsonl_activity,
                args=[parsed["write_path"], file.filename],
                start_to_close_timeout=timedelta(minutes=30),
            )

            # indexed = 0
            # for start in range(0, len(chunk_dicts), batch_size):
            #     batch = chunk_dicts[start:start + batch_size]
            #     count = await workflow.execute_activity(
            #         index_documents_activity,
            #         args=[batch],
            #         start_to_close_timeout=timedelta(minutes=30),
            #         heartbeat_timeout=timedelta(minutes=5),
            #     )
            #     indexed += count

            indexed = 0
            for start in range(0, chunks["records_written"], batch_size):
                count = await workflow.execute_activity(
                    index_documents_from_jsonl_activity,
                    args=[chunks["write_path"], start, batch_size],
                    start_to_close_timeout=timedelta(minutes=30),
                    heartbeat_timeout=timedelta(minutes=5),
                )
                indexed += count

            # TODO: a clean-up activity that deletes the parsed and chunks files

            self.progress.files_completed += 1

            file_result: dict[str, Any] = {
                "filename": file.filename,
                "chunks_created": indexed,
                "document_ids": []
            }
            self.progress.file_results.append(file_result)

        self.progress.status = "COMPLETED"
        self.progress.current_filename = None
        return self.progress
