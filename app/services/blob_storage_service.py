"""Blob Storage Service - Azure Blob Storage Integration"""

import os
import uuid
from datetime import datetime
from typing import Optional

from azure.storage.blob import BlobServiceClient, ContentSettings

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class BlobStorageService:
    """Service for Azure Blob Storage file operations."""

    def __init__(self):
        self.connection_string = settings.AZURE_STORAGE_CONNECTION_STRING
        self.container_name = settings.AZURE_STORAGE_CONTAINER_NAME
        self._blob_service_client: Optional[BlobServiceClient] = None

    @property
    def blob_service_client(self) -> BlobServiceClient:
        """Get or create blob service client."""
        if self._blob_service_client is None:
            self._blob_service_client = BlobServiceClient.from_connection_string(
                self.connection_string
            )
        return self._blob_service_client

    def _get_blob_path(self, session_id: str, file_name: str) -> str:
        """Generate blob path for a file."""
        timestamp = datetime.utcnow().strftime("%Y%m%d")
        unique_id = str(uuid.uuid4())[:8]
        safe_filename = "".join(c for c in file_name if c.isalnum() or c in "._-")
        return f"sessions/{session_id}/{timestamp}/{unique_id}_{safe_filename}"

    def upload_file(
        self,
        session_id: str,
        file_data: bytes,
        file_name: str,
        content_type: Optional[str] = None,
    ) -> str:
        """Upload a file to Azure Blob Storage."""
        blob_path = self._get_blob_path(session_id, file_name)
        blob_client = self.blob_service_client.get_blob_client(
            container=self.container_name, blob=blob_path
        )

        content_settings = None
        if content_type:
            content_settings = ContentSettings(content_type=content_type)

        blob_client.upload_blob(
            file_data, overwrite=True, content_settings=content_settings
        )

        blob_uri = blob_client.url
        logger.info(f"Uploaded file to {blob_uri}")
        return blob_uri

    def _get_content_type(self, file_name: str) -> str:
        """Get content type based on file extension."""
        ext = os.path.splitext(file_name)[1].lower()
        content_types = {
            ".csv": "text/csv",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ".xls": "application/vnd.ms-excel",
            ".pdf": "application/pdf",
            ".json": "application/json",
            ".txt": "text/plain",
            ".md": "text/markdown",
        }
        return content_types.get(ext, "application/octet-stream")

    def delete_file(self, blob_uri: str) -> bool:
        """Delete a file from Azure Blob Storage."""
        try:
            blob_path = self._extract_blob_path(blob_uri)
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            blob_client.delete_blob()
            logger.info(f"Deleted file: {blob_uri}")
            return True
        except Exception as e:
            logger.error(f"Error deleting file: {e}")
            return False

    def _extract_blob_path(self, blob_uri: str) -> str:
        """Extract blob path from full URI."""
        if ".blob.core.windows.net" in blob_uri:
            parts = blob_uri.split(f"/{self.container_name}/")
            if len(parts) > 1:
                return parts[1]
        return blob_uri

    def get_session_files(self, session_id: str) -> list:
        """List all files for a session."""
        prefix = f"sessions/{session_id}/"
        container_client = self.blob_service_client.get_container_client(
            self.container_name
        )
        blobs = container_client.list_blobs(name_starts_with=prefix)
        return list(blobs)

    def delete_session_files(self, session_id: str) -> int:
        """Delete all files for a session."""
        blobs = self.get_session_files(session_id)
        count = 0

        for blob in blobs:
            blob_uri = (
                f"{self.blob_service_client.url}/{self.container_name}/{blob.name}"
            )
            if self.delete_file(blob_uri):
                count += 1

        logger.info(f"Deleted {count} files for session {session_id}")
        return count


# Singleton instance
_blob_storage_service: Optional[BlobStorageService] = None


def get_blob_storage_service() -> BlobStorageService:
    """Get singleton BlobStorageService instance."""
    global _blob_storage_service
    if _blob_storage_service is None:
        _blob_storage_service = BlobStorageService()
    return _blob_storage_service
