"""
Azure Blob Storage File Management Helper

This module provides production-ready functions for managing files in Azure Blob Storage.
It includes operations for upload, get URI, delete, and update based on input URI.

Environment Variables Required:
- AZURE_STORAGE_CONNECTION_STRING: Connection string for Azure Blob Storage
- AZURE_STORAGE_CONTAINER_NAME: Default container name (optional, can be passed as parameter)

Usage:
    from file_helper import upload_file, get_file_uri, delete_file, update_file

    # Upload a file
    uri = upload_file(file_path="path/to/file.txt", blob_name="folder/file.txt")

    # Get URI for a file
    uri = get_file_uri(blob_name="folder/file.txt")

    # Delete a file
    delete_file(uri="https://account.blob.core.windows.net/container/folder/file.txt")

    # Update a file
    update_file(uri="https://account.blob.core.windows.net/container/folder/file.txt",
                new_file_path="path/to/new_file.txt")
"""

import os
import logging
from typing import Optional, Union, BinaryIO
from urllib.parse import urlparse

from azure.storage.blob import BlobServiceClient, BlobClient
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError

# Configure logging
logger = logging.getLogger(__name__)

# Default configuration from environment variables
DEFAULT_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
DEFAULT_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "default-container")


def _get_blob_client_from_uri(uri: str) -> Optional[BlobClient]:
    """
    Extract Azure Blob client from URI.

    Args:
        uri: Azure Blob Storage URI (e.g., https://account.blob.core.windows.net/container/blob)

    Returns:
        BlobClient instance or None if URI is invalid
    """
    try:
        parsed = urlparse(uri)
        if not parsed.netloc or not parsed.path:
            logger.error(f"Invalid URI format: {uri}")
            return None

        # Extract account name from hostname
        hostname = parsed.netloc
        if ".blob.core.windows.net" not in hostname:
            logger.error(f"Not an Azure Blob Storage URI: {uri}")
            return None

        # Get connection string from environment
        connection_string = DEFAULT_CONNECTION_STRING
        if not connection_string:
            logger.error("AZURE_STORAGE_CONNECTION_STRING environment variable not set")
            return None

        # Extract container and blob name from path
        path_parts = parsed.path.lstrip("/").split("/", 1)
        if len(path_parts) < 2:
            logger.error(f"Invalid blob path in URI: {uri}")
            return None

        container_name, blob_name = path_parts

        # Create blob client
        blob_service_client = BlobServiceClient.from_connection_string(
            connection_string
        )
        return blob_service_client.get_blob_client(
            container=container_name, blob=blob_name
        )

    except Exception as e:
        logger.error(f"Error parsing URI {uri}: {str(e)}")
        return None


def _get_blob_client(
    container_name: Optional[str] = None, blob_name: Optional[str] = None
) -> Optional[BlobClient]:
    """
    Get Azure Blob client using container and blob names.

    Args:
        container_name: Container name (uses default if not provided)
        blob_name: Blob name/path within container

    Returns:
        BlobClient instance or None if connection fails
    """
    try:
        connection_string = DEFAULT_CONNECTION_STRING
        if not connection_string:
            logger.error("AZURE_STORAGE_CONNECTION_STRING environment variable not set")
            return None

        container = container_name or DEFAULT_CONTAINER_NAME
        if not blob_name:
            logger.error("Blob name is required")
            return None

        blob_service_client = BlobServiceClient.from_connection_string(
            connection_string
        )
        return blob_service_client.get_blob_client(container=container, blob=blob_name)

    except Exception as e:
        logger.error(f"Error creating blob client: {str(e)}")
        return None


def upload_file(
    file_path: str,
    blob_name: str,
    container_name: Optional[str] = None,
    overwrite: bool = False,
) -> Optional[str]:
    """
    Upload a file to Azure Blob Storage.

    Args:
        file_path: Local path to the file to upload
        blob_name: Name/path for the blob in storage
        container_name: Container name (uses default if not provided)
        overwrite: Whether to overwrite if blob already exists

    Returns:
        URI of the uploaded file or None if upload fails
    """
    try:
        blob_client = _get_blob_client(container_name, blob_name)
        if not blob_client:
            return None

        # Check if file exists locally
        if not os.path.exists(file_path):
            logger.error(f"File not found: {file_path}")
            return None

        # Upload the file
        with open(file_path, "rb") as data:
            blob_client.upload_blob(data, overwrite=overwrite)

        # Get the URI
        uri = blob_client.url
        logger.info(f"File uploaded successfully: {uri}")
        return uri

    except ResourceExistsError:
        logger.error(
            f"Blob already exists: {blob_name}. Use overwrite=True to replace."
        )
        return None
    except Exception as e:
        logger.error(f"Error uploading file {file_path}: {str(e)}")
        return None


def upload_bytes(
    data: bytes,
    blob_name: str,
    container_name: Optional[str] = None,
    overwrite: bool = False,
) -> Optional[str]:
    """
    Upload bytes data to Azure Blob Storage.

    Args:
        data: Bytes data to upload
        blob_name: Name/path for the blob in storage
        container_name: Container name (uses default if not provided)
        overwrite: Whether to overwrite if blob already exists

    Returns:
        URI of the uploaded file or None if upload fails
    """
    try:
        blob_client = _get_blob_client(container_name, blob_name)
        if not blob_client:
            return None

        # Upload the bytes
        blob_client.upload_blob(data, overwrite=overwrite)

        # Get the URI
        uri = blob_client.url
        logger.info(f"Data uploaded successfully: {uri}")
        return uri

    except ResourceExistsError:
        logger.error(
            f"Blob already exists: {blob_name}. Use overwrite=True to replace."
        )
        return None
    except Exception as e:
        logger.error(f"Error uploading data: {str(e)}")
        return None


def get_file_uri(blob_name: str, container_name: Optional[str] = None) -> Optional[str]:
    """
    Get the URI for a file in Azure Blob Storage.

    Args:
        blob_name: Name/path of the blob in storage
        container_name: Container name (uses default if not provided)

    Returns:
        URI of the file or None if not found
    """
    try:
        blob_client = _get_blob_client(container_name, blob_name)
        if not blob_client:
            return None

        # Check if blob exists
        try:
            blob_client.get_blob_properties()
            uri = blob_client.url
            logger.info(f"File URI retrieved: {uri}")
            return uri
        except ResourceNotFoundError:
            logger.error(f"Blob not found: {blob_name}")
            return None

    except Exception as e:
        logger.error(f"Error getting file URI for {blob_name}: {str(e)}")
        return None


def delete_file(uri: str) -> bool:
    """
    Delete a file from Azure Blob Storage using its URI.

    Args:
        uri: Azure Blob Storage URI of the file to delete

    Returns:
        True if deletion successful, False otherwise
    """
    try:
        blob_client = _get_blob_client_from_uri(uri)
        if not blob_client:
            return False

        # Delete the blob
        blob_client.delete_blob()
        logger.info(f"File deleted successfully: {uri}")
        return True

    except ResourceNotFoundError:
        logger.error(f"File not found for deletion: {uri}")
        return False
    except Exception as e:
        logger.error(f"Error deleting file {uri}: {str(e)}")
        return False


def update_file(
    uri: str,
    new_file_path: Optional[str] = None,
    new_data: Optional[Union[bytes, BinaryIO]] = None,
) -> bool:
    """
    Update a file in Azure Blob Storage.

    Args:
        uri: Azure Blob Storage URI of the file to update
        new_file_path: Path to new file (mutually exclusive with new_data)
        new_data: New data as bytes or file-like object (mutually exclusive with new_file_path)

    Returns:
        True if update successful, False otherwise

    Note:
        Either new_file_path or new_data must be provided, but not both.
    """
    try:
        if not new_file_path and not new_data:
            logger.error("Either new_file_path or new_data must be provided")
            return False

        if new_file_path and new_data:
            logger.error("Only one of new_file_path or new_data can be provided")
            return False

        blob_client = _get_blob_client_from_uri(uri)
        if not blob_client:
            return False

        # Check if blob exists
        try:
            blob_client.get_blob_properties()
        except ResourceNotFoundError:
            logger.error(f"File not found for update: {uri}")
            return False

        # Upload new content
        if new_file_path:
            if not os.path.exists(new_file_path):
                logger.error(f"New file not found: {new_file_path}")
                return False

            with open(new_file_path, "rb") as data:
                blob_client.upload_blob(data, overwrite=True)
        else:
            blob_client.upload_blob(new_data, overwrite=True)

        logger.info(f"File updated successfully: {uri}")
        return True

    except Exception as e:
        logger.error(f"Error updating file {uri}: {str(e)}")
        return False


def download_file(uri: str, destination_path: str) -> bool:
    """
    Download a file from Azure Blob Storage to local path.

    Args:
        uri: Azure Blob Storage URI of the file to download
        destination_path: Local path where to save the file

    Returns:
        True if download successful, False otherwise
    """
    try:
        blob_client = _get_blob_client_from_uri(uri)
        if not blob_client:
            return False

        # Download the blob
        with open(destination_path, "wb") as download_file:
            download_stream = blob_client.download_blob()
            download_stream.readinto(download_file)

        logger.info(f"File downloaded successfully from {uri} to {destination_path}")
        return True

    except ResourceNotFoundError:
        logger.error(f"File not found for download: {uri}")
        return False
    except Exception as e:
        logger.error(f"Error downloading file {uri}: {str(e)}")
        return False


def list_blobs(
    container_name: Optional[str] = None, prefix: Optional[str] = None
) -> Optional[list]:
    """
    List blobs in a container.

    Args:
        container_name: Container name (uses default if not provided)
        prefix: Optional prefix to filter blobs

    Returns:
        List of blob names or None if operation fails
    """
    try:
        connection_string = DEFAULT_CONNECTION_STRING
        if not connection_string:
            logger.error("AZURE_STORAGE_CONNECTION_STRING environment variable not set")
            return None

        container = container_name or DEFAULT_CONTAINER_NAME
        blob_service_client = BlobServiceClient.from_connection_string(
            connection_string
        )
        container_client = blob_service_client.get_container_client(container)

        blobs = []
        blob_list = container_client.list_blobs(name_starts_with=prefix)
        for blob in blob_list:
            blobs.append(blob.name)

        logger.info(f"Listed {len(blobs)} blobs from container {container}")
        return blobs

    except Exception as e:
        logger.error(f"Error listing blobs: {str(e)}")
        return None


# Convenience aliases for backward compatibility
upload = upload_file
get_uri = get_file_uri
delete = delete_file
update = update_file
