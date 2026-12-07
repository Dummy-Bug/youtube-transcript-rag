from dataclasses import asdict

from app.configs.settings import get_settings
from app.services.ingestion_service import IngestionService
from app.temporal.client import get_temporal_client
from app.temporal.workflows.ingestion import BatchIngestProgress, BatchIngestionWorkflow, FileIngestInput
from app.utils.logger import get_logger

logger = get_logger(__name__)


class TemporalIngestionService:
    """Service for ingesting documents into the vector store using Temporal."""

    def __init__(self):
        self.settings = get_settings()
        self.ingestion_service = IngestionService()

    async def start_batch_ingestion(self, file_pairs: list[tuple[str, bytes]]) -> dict:
        batch_id, paths = self.ingestion_service.save_upload_batch(file_pairs)

        files = [
            FileIngestInput(filename=path.name, local_path=str(path)) for path in paths
        ]

        client = await get_temporal_client()

        handle = await client.start_workflow(
            BatchIngestionWorkflow.run,
            files,
            id=f"batch-ingestion-{batch_id}",
            task_queue=self.settings.temporal_task_queue,
        )

        logger.info(f"Started batch ingestion workflow with ID: {handle.id}")

        return {
            "message": "Batch ingestion workflow started",
            "workflow_id": handle.id,
            "batch_id": batch_id,
            "run_id": handle.result_run_id,
            "files_total": len(files),
            "filenames": [file.filename for file in files],
        }

    async def get_ingestion_status(self, workflow_id: str) -> dict:
        client = await get_temporal_client()
        handle = client.get_workflow_handle(workflow_id)

        try:
            progress = await handle.query(BatchIngestionWorkflow.get_progress)
        except Exception as err:
            logger.warning(f"Could not query workflow {workflow_id}: {err}")
            progress = BatchIngestProgress(status="UNKNOWN")

        return {"workflow_id": workflow_id, **asdict(progress)}
