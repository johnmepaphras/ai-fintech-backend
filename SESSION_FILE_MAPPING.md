# Session-Based File Mapping Implementation

## Overview

This implementation adds session-based file mapping for live analysis, enabling users to:
- Create sessions for organizing analytics work
- Upload files to sessions (stored in Azure Blob Storage)
- Execute analytics queries on session files
- Receive real-time streaming updates during analysis
- Track analysis progress step-by-step

## Features Implemented

### 1. Database Models

**Session** (`app/models/session.py`)
- `id`: Unique session identifier
- `user_id`: User who owns the session
- `room_id`, `thread_id`: Optional chat/room associations
- `status`: active, paused, completed
- `metadata`: Flexible JSON metadata
- Timestamps for created_at and updated_at

**SessionFile** (`app/models/session.py`)
- `id`: Unique file identifier
- `session_id`: Associated session
- `blob_uri`: Azure Blob Storage URI
- `file_name`, `file_type`, `file_size`: File metadata
- `status`: uploaded, processing, ready, error
- `description`: Optional file description
- Timestamps for uploaded_at and processed_at

**AnalyticsRun** (`app/models/session.py`)
- `id`: Unique run identifier
- `session_id`: Associated session
- `query`: The analytics query being executed
- `status`: pending, running, completed, error
- `result`: JSON result data
- `steps`: List of execution steps with progress
- Timestamps for started_at, completed_at, created_at

### 2. Services

**SessionService** (`app/services/session_service.py`)
- Create and manage sessions
- Add/remove files from sessions
- Track file processing status
- Create and manage analytics runs
- Update run status and progress
- Prepare files for analysis

**BlobStorageService** (`app/services/blob_storage_service.py`)
- Upload files to Azure Blob Storage
- Download files from blob storage
- Delete files and session folders
- Generate blob paths and URIs
- Handle content types automatically

**StreamingService** (`app/services/streaming_service.py`)
- Manage streaming connections
- Broadcast step updates
- Broadcast progress updates
- Broadcast results and errors
- Handle multiple subscribers per run

### 3. API Endpoints

**Session Management** (`app/api/v1/endpoints/sessions.py`)

```
POST   /api/v1/sessions/                 - Create new session
GET    /api/v1/sessions/user/{user_id}   - Get user's sessions
GET    /api/v1/sessions/{session_id}      - Get session by ID
GET    /api/v1/sessions/{session_id}/with-files  - Get session with files
PATCH  /api/v1/sessions/{session_id}      - Update session
DELETE /api/v1/sessions/{session_id}      - Delete session
```

**File Management**

```
POST   /api/v1/sessions/{session_id}/files         - Upload file to session
GET    /api/v1/sessions/{session_id}/files         - List session files
GET    /api/v1/sessions/{session_id}/files/ready   - Get ready files
PATCH  /api/v1/sessions/files/{file_id}            - Update file status
DELETE /api/v1/sessions/files/{file_id}            - Delete file
```

**Analytics Execution**

```
POST   /api/v1/sessions/{session_id}/analytics         - Create analytics run
GET    /api/v1/sessions/{session_id}/analytics         - List session runs
GET    /api/v1/sessions/analytics/{run_id}             - Get run details
POST   /api/v1/sessions/{session_id}/analytics/execute - Execute analysis (background)
GET    /api/v1/sessions/analytics/{run_id}/stream      - Stream progress (SSE)
```

### 4. Background Processing

**AnalyticsProcessor** (`app/queue/tasks/analytics_tasks.py`)

Processes analytics runs in the background with streaming updates:

1. **Initialization**: Set up and validate run
2. **Download**: Download files from Azure Blob Storage
3. **Analysis**: Load data and execute query using DataFrameQuerySystem
4. **Insights**: Generate and format results
5. **Completion**: Save results and notify subscribers

Each step broadcasts updates via StreamingService for real-time progress tracking.

### 5. Streaming Updates

Server-Sent Events (SSE) endpoint for real-time updates:

```
GET /api/v1/sessions/analytics/{run_id}/stream
```

**Event Types:**
- `step`: Step completion/failure updates
- `progress`: Progress percentage (0-100)
- `result`: Final analysis result
- `error`: Error messages
- `complete`: Analysis completion
- `keepalive`: Connection keepalive

**Example Event:**
```json
{
  "event_type": "step",
  "run_id": "run-uuid",
  "step": {
    "step_number": 2,
    "name": "download",
    "status": "completed",
    "message": "Downloaded 3 files",
    "timestamp": "2024-01-15T10:30:00Z"
  },
  "timestamp": "2024-01-15T10:30:00Z"
}
```

## Configuration

Add to your `.env` file:

```bash
# Azure Blob Storage
AZURE_STORAGE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=your_account;AccountKey=your_key;EndpointSuffix=core.windows.net
AZURE_STORAGE_CONTAINER_NAME=your-container

# Database (already configured)
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/ai_analytics
```

## Usage Examples

### Create a Session

```bash
curl -X POST "http://localhost:8000/api/v1/sessions/" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "user-123",
    "room_id": "room-456",
    "metadata": {"project": "audit-analysis"}
  }'
```

### Upload a File

```bash
curl -X POST "http://localhost:8000/api/v1/sessions/{session_id}/files" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@data.xlsx" \
  -F "description=Purchase order data"
```

### Execute Analytics

```bash
curl -X POST "http://localhost:8000/api/v1/sessions/{session_id}/analytics/execute?query=Analyze purchase order trends" \
  -H "Content-Type: application/json"
```

### Stream Progress (JavaScript)

```javascript
const eventSource = new EventSource(
  `http://localhost:8000/api/v1/sessions/analytics/${run_id}/stream`
);

eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Event:', data.event_type, data);
  
  if (data.event_type === 'step') {
    updateStepUI(data.step);
  } else if (data.event_type === 'progress') {
    updateProgressBar(data.data.progress);
  } else if (data.event_type === 'complete') {
    eventSource.close();
  }
};

eventSource.onerror = (error) => {
  console.error('Stream error:', error);
  eventSource.close();
};
```

## Database Migration

To create the database tables, run:

```python
from app.db.base import Base, engine
from app.models.session import Session, SessionFile, AnalyticsRun

# Create tables
Base.metadata.create_all(bind=engine)
```

Or using Alembic (if configured):

```bash
alembic revision --autogenerate -m "Add session file mapping tables"
alembic upgrade head
```

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   Client        │────▶│  API Endpoints   │────▶│  SessionService │
│  (Browser/CLI)  │     │  (FastAPI)       │     │                 │
└─────────────────┘     └──────────────────┘     └────────┬────────┘
         │                                                │
         │                                                ▼
         │                                       ┌──────────────────┐
         │                                       │  BlobStorageSvc  │
         │                                       │  (Azure Storage) │
         │                                       └────────┬─────────┘
         │                                                │
         │         ┌──────────────────┐                   │
         └────────▶│  SSE Stream      │◀──────────────────┘
                   │  /analytics/{id} │
                   │  /stream         │
                   └──────────────────┘
                            │
                            ▼
                   ┌──────────────────┐
                   │  StreamingService│
                   │  (asyncio.Queue) │
                   └──────────────────┘
                            │
                            ▼
                   ┌──────────────────┐
                   │ AnalyticsProcessor│
                   │ (Background Task) │
                   └──────────────────┘
```

## Next Steps (TODO #3 & #4)

### 3. Background Process for Analytics (Production)
- [ ] Integrate with Azure Queue Storage for durable task queuing
- [ ] Add retry logic for failed tasks
- [ ] Implement task prioritization
- [ ] Add monitoring and alerting
- [ ] Scale workers horizontally

### 4. Template-Based Reporting
- [ ] Create report templates (Jinja2/HTML)
- [ ] Add PDF generation capability
- [ ] Implement scheduled report generation
- [ ] Add report sharing features
- [ ] Create report versioning

## Testing

Run the tests:

```bash
# Unit tests
uv run pytest tests/test_sessions.py -v

# Integration tests
uv run pytest tests/test_sessions_integration.py -v

# Run server
uv run python main.py
```

## Notes

- Files are automatically organized in Azure Blob Storage under `sessions/{session_id}/`
- File processing status transitions: uploaded → processing → ready → (error)
- Analytics runs track progress through steps array
- Streaming connections auto-cleanup after completion/error
- All operations are logged for debugging
