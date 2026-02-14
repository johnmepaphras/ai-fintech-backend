uv run python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

uv run uvicorn main:main --reload

uv run .\main.py --reload

{
  "input" : {
  "content": {
    "msg": "perform the following : Background : A Purchase Order (PO) is created by the Purchase Team for the procurement of materials or services. Once the vendor is finalized and commercial terms, including pricing, are agreed upon, the Purchase Order is prepared, reviewed, and approved by the Purchase Team. Upon approval, the PO is released to the selected vendor. The Purchase Order contains key details such as item description, quantity, rate, total amount, delivery date, delivery terms, and other relevant commercial conditions. Observation : As part of this review process, the rate mentioned in the released Purchase Order is compared with the prevailing market price of the respective item. If the market price is found to be significantly lower than the Purchase Order rate, the variance is highlighted and reported as an observation.",
    "uId" : "user-1",
    "rId" : "room-1",
    "mId" : "msg-1",
    "tId" : "thread-1",
    "utype" : "utype-1",
    "persona" : "temp"
  }
}
}




## Azure Blob Storage File Management

The project now includes `file_helper.py` - a production-ready Azure Blob Storage helper module for file management operations.

### Features

- **File Upload**: Upload local files or binary data to Azure Blob Storage
- **URI Retrieval**: Get the public URI for files in storage
- **File Update**: Update existing files with new content
- **File Deletion**: Delete files using their URI
- **File Download**: Download files from Azure to local storage
- **Blob Listing**: List blobs in a container with optional prefix filtering
- **Error Handling**: Comprehensive error handling and logging
- **Production Ready**: Environment-based configuration and robust error handling

### Installation

The `azure-storage-blob` package has been added to `pyproject.toml` dependencies. Install with:

```bash
uv sync  # or pip install azure-storage-blob>=12.22.0
```

### Configuration

Add these environment variables to your `.env` file:

```bash
# Azure Blob Storage Configuration
AZURE_STORAGE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=your_account;AccountKey=your_key;EndpointSuffix=core.windows.net
AZURE_STORAGE_CONTAINER_NAME=default-container
```

### Quick Start

```python
from file_helper import upload_file, get_file_uri, delete_file, update_file

# Upload a file
uri = upload_file("local.txt", "folder/remote.txt")

# Get file URI
file_uri = get_file_uri("folder/remote.txt")

# Update a file
success = update_file(uri, "updated.txt")

# Delete a file
delete_file(uri)
```

### Example Usage

See `example_usage.py` for a comprehensive demonstration of all available functions.

### Testing

Run the basic test to verify installation:
```bash
python test_file_helper.py
```

TODO

1. ~~add blob storage apis~~ ✅ COMPLETED
2. ~~add session based file mapping for live analysis~~ ✅ COMPLETED
   1. ~~get files for a session~~ ✅ 
   2. ~~load them dynamically~~ ✅ 
   3. ~~plan the analytics correctly~~ ✅ 
   4. ~~send update at every step -> via streams~~ ✅ 
3. ~~background process for analytics (in prod)~~ ✅ COMPLETED
4. template based reporting (prod) - PENDING
 
