# Agent Guidelines for ai-fintech-backend

## Project Overview

This is a FastAPI-based AI fintech backend using LangGraph/LangChain for analytics and audit workflows. The project uses `uv` for package management.

## Build/Lint/Test Commands

### Running the Application

```bash
# Development server with auto-reload
uv run python main.py

# Or using uvicorn directly
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Package Management

```bash
# Install dependencies
uv sync

# Add new dependency
uv add <package>

# Remove dependency
uv remove <package>
```

### Testing

**No tests currently exist in this project.** When adding tests:

```bash
# Run all tests (pytest)
uv run pytest

# Run a single test file
uv run pytest tests/test_file.py

# Run a single test function
uv run pytest tests/test_file.py::test_function_name

# Run with verbose output
uv run pytest -v
```

Create tests in a `tests/` directory following the pattern `test_*.py`.

### Linting/Formatting

```bash
# Run ruff linter
uv run ruff check .

# Auto-fix linting issues
uv run ruff check --fix .

# Run ruff formatter
uv run ruff format .
```

## Code Style Guidelines

### General

- Python 3.10+
- Use `uv` for all package management (add to pyproject.toml)
- No type annotations required but encouraged for public APIs

### Imports

Standard order (per PEP 8):
1. Standard library (`os`, `logging`, `asyncio`)
2. Third-party (`fastapi`, `langchain`, `pandas`)
3. Local application (`from .`, `from ..`)

```python
# Correct
import os
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException
from langchain_core.prompts import ChatPromptTemplate

from app.llms import get_llm
from app.workflows.workflows import get_internal_audit_agent
from app.validators.request_validator import validate_request
```

### Naming Conventions

- **Files**: snake_case (`request_validator.py`, `analytics_base.py`)
- **Classes**: PascalCase (`DataFrameQuerySystem`, `MessageRequest`)
- **Functions/variables**: snake_case (`get_llm`, `load_excel_files`)
- **Constants**: UPPER_SNAKE_CASE (`MAX_RETRIES`, `DEFAULT_TIMEOUT`)
- **Private functions**: prefix with underscore (`_internal_helper`)

### Error Handling

- Use `logging` module for logging (not print statements)
- Use structured logger: `logger = logging.getLogger(__name__)`
- Catch specific exceptions when possible
- Return meaningful error messages to callers

```python
# Good
logger = logging.getLogger(__name__)

try:
    result = query_system.process_user_query(query)
    return result
except Exception as err:
    logger.error('analytics error= %s', err)
    return f"Error processing query: {str(err)}"
```

### Type Hints

Use type hints for function parameters and return values:

```python
def get_llm(model: str = 'gpt-4.omini', temperature: float = 0.0) -> AzureChatOpenAI:
    ...

def validate_request(message: dict, local_development: bool = False) -> tuple[dict, bool]:
    ...
```

### FastAPI Patterns

- Use `APIRouter` with prefix for route organization
- Define request models in `validators/request_dto.py`
- Define response models in `validators/response_dto.py`
- Use dependency injection with `Depends`

```python
router = APIRouter(prefix="/workflows")

@router.post("/endpoint")
async def endpoint_handler(request: RequestModel):
    ...
```

### LangGraph/LangChain Patterns

- Define tools using the `@tool` decorator from `langchain_core.tools`
- Build graphs in `graphs.py`
- Define workflows in `workflows.py`
- Use `DataFrameQuerySystem` for pandas operations

```python
from langchain_core.tools import tool

@tool
def analytics_audit_tool(query: str) -> str:
    """Use this tool to answer financial analytics questions"""
    ...
```

### Configuration

- Use `.env` file for environment variables
- Use `python-dotenv` for loading
- Never commit secrets to version control

```python
from dotenv import load_dotenv
load_dotenv(override=True)
```

### Database

- Use PostgreSQL with `psycopg` (async via `psycopg-pool`)
- Use connection pooling via `psycopg-pool.Pool`
- Checkpoint storage via `langgraph-checkpoint-postgres`

### File Structure

```
ai-fintech-backend/
├── main.py              # FastAPI app entry point (wrapper)
├── app/                 # Main application package
│   ├── main.py          # FastAPI app factory
│   ├── llms.py          # LLM configuration
│   ├── graphs.py        # LangGraph graph builders
│   ├── workflows/       # Workflow definitions
│   │   ├── workflows.py
│   │   ├── engine.py
│   │   ├── nodes/       # LangGraph nodes
│   │   ├── builders/
│   │   └── state/
│   ├── analytics/       # Analytics tools and helpers
│   ├── db/              # Database helpers
│   ├── api/             # API routes
│   │   └── v1/
│   │       ├── router.py
│   │       └── endpoints/
│   ├── tools/           # Custom tools
│   ├── utils/           # Utility functions
│   ├── validators/      # Request/response validation
│   ├── core/            # Core configuration
│   ├── middleware/      # FastAPI middleware
│   ├── models/          # Database models
│   ├── schemas/         # Pydantic schemas
│   ├── services/        # Business logic services
│   └── queue/           # Background task queue
├── data/                # Excel data files
└── tests/               # Test files
```

### Code to Avoid

- **Never commit hardcoded API keys** (e.g., in `llms.py:47`)
- Avoid commented-out code in production
- Don't use `print()` for debugging (use `logger`)
- Avoid bare `except:` clauses

### Before Committing

1. Run lint: `uv run ruff check .`
2. Format code: `uv run ruff format .`
3. Check for hardcoded secrets
4. Remove any debug/test code

## Cursor/Copilot Rules

No custom Cursor or Copilot rules found in this repository.
