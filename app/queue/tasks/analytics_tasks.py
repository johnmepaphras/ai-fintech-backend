"""Analytics Background Tasks"""

import tempfile
import os
from typing import Dict, Any, List


from app.db.base import SessionLocal
from app.services.session_service import SessionService
from app.services.streaming_service import get_streaming_service
from app.services.blob_storage_service import get_blob_storage_service
from app.core.logging import get_logger
from app.analytics.df_query_system import DataFrameQuerySystem

logger = get_logger(__name__)


class AnalyticsProcessor:
    """Process analytics runs in the background."""

    def __init__(self):
        self.streaming = get_streaming_service()
        self.blob_service = get_blob_storage_service()
        self._running = False

    async def process_analytics_run(
        self,
        run_id: str,
        session_id: str,
        query: str,
        files: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Process an analytics run with streaming updates.

        Args:
            run_id: The analytics run ID
            session_id: The session ID
            query: The analytics query
            files: List of files to analyze

        Returns:
            The analysis result
        """
        db = SessionLocal()
        try:
            service = SessionService(db)

            # Update status to running
            service.update_run_status(run_id, "running")
            await self._broadcast_step(
                run_id, 1, "initialization", "running", "Starting analysis..."
            )

            # Step 1: Download files from blob storage
            await self._broadcast_step(
                run_id, 2, "download", "running", "Downloading files..."
            )

            downloaded_files = []
            for i, file_info in enumerate(files):
                try:
                    file_data = self.blob_service.download_file_bytes(
                        file_info["blob_uri"]
                    )
                    if file_data:
                        # Save to temp file
                        temp_path = self._save_temp_file(
                            file_data, file_info["file_name"]
                        )
                        downloaded_files.append(
                            {
                                "path": temp_path,
                                "name": file_info["file_name"],
                                "type": file_info["file_type"],
                                "extra_metadata": file_info.get("extra_metadata", {}),
                            }
                        )
                        await self._broadcast_progress(
                            run_id, (i + 1) / len(files) * 20, "Downloading files..."
                        )
                except Exception as e:
                    logger.error(f"Error downloading file {file_info}: {e}")
                    await self._broadcast_error(run_id, f"Failed to download file: {e}")
                    raise

            if not downloaded_files:
                raise ValueError("No files could be downloaded for analysis")

            await self._broadcast_step(
                run_id,
                2,
                "download",
                "completed",
                f"Downloaded {len(downloaded_files)} files",
            )

            # Step 2: Load and analyze data
            await self._broadcast_step(
                run_id, 3, "analysis", "running", "Loading and analyzing data..."
            )

            # Initialize query system
            query_system = DataFrameQuerySystem()

            # Load files into query system
            for i, file_info in enumerate(downloaded_files):
                try:
                    if file_info["type"] in [
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.ms-excel",
                    ]:
                        query_system.load_excel(file_info["path"])
                    elif file_info["type"] == "text/csv":
                        query_system.load_csv(file_info["path"])

                    await self._broadcast_progress(
                        run_id,
                        20 + (i + 1) / len(downloaded_files) * 30,
                        "Loading data...",
                    )
                except Exception as e:
                    logger.error(f"Error loading file {file_info}: {e}")
                    await self._broadcast_error(run_id, f"Failed to load file: {e}")
                    raise

            await self._broadcast_step(
                run_id, 3, "analysis", "running", "Processing query..."
            )

            # Execute the query
            try:
                result = query_system.process_user_query(query)
                await self._broadcast_progress(run_id, 80, "Processing complete")
            except Exception as e:
                logger.error(f"Error processing query: {e}")
                await self._broadcast_error(run_id, f"Query processing failed: {e}")
                raise

            await self._broadcast_step(
                run_id, 3, "analysis", "completed", "Analysis complete"
            )

            # Step 3: Generate insights
            await self._broadcast_step(
                run_id, 4, "insights", "running", "Generating insights..."
            )

            # Format result
            formatted_result = self._format_result(result)

            await self._broadcast_step(
                run_id, 4, "insights", "completed", "Insights generated"
            )

            # Update run status to completed
            steps = [
                {"step": 1, "name": "initialization", "status": "completed"},
                {"step": 2, "name": "download", "status": "completed"},
                {"step": 3, "name": "analysis", "status": "completed"},
                {"step": 4, "name": "insights", "status": "completed"},
            ]

            service.update_run_status(
                run_id, "completed", result=formatted_result, steps=steps
            )

            # Broadcast final result
            await self._broadcast_result(run_id, formatted_result)
            await self._broadcast_complete(run_id)

            return formatted_result

        except Exception as e:
            logger.error(f"Error processing analytics run {run_id}: {e}")

            # Update status to error
            service.update_run_status(run_id, "error", result={"error": str(e)})
            await self._broadcast_error(run_id, str(e))

            raise

        finally:
            db.close()
            # Cleanup temp files
            self._cleanup_temp_files(downloaded_files)

    def _save_temp_file(self, file_data: bytes, file_name: str) -> str:
        """Save file data to a temporary file."""
        temp_dir = tempfile.gettempdir()
        temp_path = os.path.join(temp_dir, file_name)

        with open(temp_path, "wb") as f:
            f.write(file_data)

        return temp_path

    def _cleanup_temp_files(self, files: List[Dict[str, Any]]) -> None:
        """Clean up temporary files."""
        for file_info in files:
            try:
                if os.path.exists(file_info["path"]):
                    os.remove(file_info["path"])
            except Exception as e:
                logger.warning(f"Error cleaning up temp file: {e}")

    def _format_result(self, result: Any) -> Dict[str, Any]:
        """Format the analysis result for API response."""
        if isinstance(result, dict):
            return result
        elif isinstance(result, str):
            return {"response": result, "type": "text"}
        else:
            return {"response": str(result), "type": "text"}

    async def _broadcast_step(
        self,
        run_id: str,
        step_number: int,
        step_name: str,
        status: str,
        message: str,
    ) -> None:
        """Broadcast a step update."""
        await self.streaming.broadcast_step(
            run_id, step_number, step_name, status, message
        )

    async def _broadcast_progress(
        self, run_id: str, progress: float, message: str
    ) -> None:
        """Broadcast a progress update."""
        await self.streaming.broadcast_progress(run_id, progress, message)

    async def _broadcast_result(self, run_id: str, result: Dict[str, Any]) -> None:
        """Broadcast the final result."""
        await self.streaming.broadcast_result(run_id, result)

    async def _broadcast_error(self, run_id: str, error_message: str) -> None:
        """Broadcast an error."""
        await self.streaming.broadcast_error(run_id, error_message)

    async def _broadcast_complete(self, run_id: str) -> None:
        """Broadcast completion."""
        await self.streaming.broadcast_complete(run_id)


# Singleton instance
_analytics_processor: AnalyticsProcessor = None


def get_analytics_processor() -> AnalyticsProcessor:
    """Get singleton AnalyticsProcessor instance."""
    global _analytics_processor
    if _analytics_processor is None:
        _analytics_processor = AnalyticsProcessor()
    return _analytics_processor


async def process_analytics_run_task(
    run_id: str,
    session_id: str,
    query: str,
    files: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Celery-compatible task wrapper for processing analytics runs."""
    processor = get_analytics_processor()
    return await processor.process_analytics_run(run_id, session_id, query, files)
