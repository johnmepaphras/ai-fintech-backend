"""Load Blob Files Node - Load files from Azure Blob Storage at runtime"""

import io
from typing import Dict, List, Optional

import pandas as pd

from app.services.blob_storage_service import get_blob_storage_service
from app.core.logging import get_logger

logger = get_logger(__name__)


def load_files_from_blob(
    session_id: str,
    file_ids: Optional[List[str]] = None,
    file_patterns: Optional[List[str]] = None,
) -> Dict[str, pd.DataFrame]:
    """
    Load files from Azure Blob Storage for a session.

    Args:
        session_id: Session ID to load files for
        file_ids: Optional list of specific file URIs to load
        file_patterns: Optional list of file name patterns to match

    Returns:
        Dictionary of DataFrames with file names as keys
    """
    blob_service = get_blob_storage_service()
    dataframes: Dict[str, pd.DataFrame] = {}

    try:
        # Get all files for the session
        all_blobs = blob_service.get_session_files(session_id)
        logger.info(f"Found {len(all_blobs)} files for session {session_id}")

        # Filter files based on provided criteria
        if file_ids:
            # Load specific files by URI
            file_uris = set(file_ids)
            blobs_to_load = [
                b
                for b in all_blobs
                if blob_service._extract_blob_path(b.name) in file_uris
                or any(uri in b.name for uri in file_uris)
            ]
        elif file_patterns:
            # Load files matching patterns
            blobs_to_load = [
                b
                for b in all_blobs
                if any(pattern.lower() in b.name.lower() for pattern in file_patterns)
            ]
        else:
            # Load all files for session
            blobs_to_load = all_blobs

        logger.info(f"Loading {len(blobs_to_load)} files from blob storage")

        # Load each file
        for blob in blobs_to_load:
            try:
                blob_client = blob_service.blob_service_client.get_blob_client(
                    container=blob_service.container_name, blob=blob.name
                )

                # Download file content
                blob_data = blob_client.download_blob().readall()
                file_name = blob.name.split("/")[-1]  # Get filename from path

                # Determine file type and load accordingly
                if file_name.endswith(".xlsx"):
                    df = pd.read_excel(io.BytesIO(blob_data))
                elif file_name.endswith(".csv"):
                    df = pd.read_csv(io.BytesIO(blob_data))
                elif file_name.endswith(".xls"):
                    df = pd.read_excel(io.BytesIO(blob_data))
                else:
                    logger.warning(f"Unsupported file type: {file_name}")
                    continue

                # Use file stem as key
                key = file_name.rsplit(".", 1)[0]
                dataframes[key] = df
                logger.info(
                    f"Loaded {file_name}: {df.shape[0]} rows, {df.shape[1]} columns"
                )

            except Exception as e:
                logger.error(f"Error loading blob {blob.name}: {e}")
                continue

        return dataframes

    except Exception as e:
        logger.error(f"Error loading files from blob: {e}")
        return {}


def list_session_files(session_id: str) -> List[dict]:
    """
    List available files for a session.

    Args:
        session_id: Session ID

    Returns:
        List of file metadata dictionaries
    """
    blob_service = get_blob_storage_service()

    try:
        blobs = blob_service.get_session_files(session_id)
        files = []

        for blob in blobs:
            file_name = blob.name.split("/")[-1]
            files.append(
                {
                    "name": file_name,
                    "path": blob.name,
                    "size": blob.size,
                    "last_modified": blob.last_modified.isoformat()
                    if blob.last_modified
                    else None,
                    "uri": f"{blob_service.blob_service_client.url}/{blob_service.container_name}/{blob.name}",
                }
            )

        return files

    except Exception as e:
        logger.error(f"Error listing session files: {e}")
        return []


def create_file_selection_prompt(files: List[dict]) -> str:
    """
    Create a prompt asking user to select files for analysis.

    Args:
        files: List of available file metadata

    Returns:
        Formatted prompt string
    """
    if not files:
        return "No files available for analysis in this session."

    file_list = "\n".join(
        [f"- {f['name']} ({f.get('size', 0) / 1024:.1f} KB)" for f in files]
    )

    return f"""I found the following files available for analysis in your session:

{file_list}

Please let me know which file(s) you'd like to analyze, or specify what kind of analysis you'd like to perform and I can recommend the appropriate file(s)."""


# Node function for LangGraph
def load_blob_files_node(state: dict) -> dict:
    """
    LangGraph node to load files from blob storage.

    Args:
        state: Graph state containing session_id, file_ids, etc.

    Returns:
        Updated state with dataframes
    """
    session_id = state.get("session_id")
    file_ids = state.get("file_ids")
    file_patterns = state.get("file_patterns")

    if not session_id:
        logger.warning("No session_id provided to load_blob_files_node")
        state["error"] = "No session_id provided"
        return state

    # Load files from blob storage
    dataframes = load_files_from_blob(
        session_id=session_id,
        file_ids=file_ids,
        file_patterns=file_patterns,
    )

    state["dataframes"] = dataframes

    if not dataframes:
        # List available files for user to choose
        available_files = list_session_files(session_id)
        state["available_files"] = available_files
        state["needs_file_selection"] = True
        logger.info(f"No files loaded, available files: {len(available_files)}")
    else:
        state["needs_file_selection"] = False

    return state
