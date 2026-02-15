"""Use Case Service - Fetch Client-Specific Prompts"""

from typing import Optional

from sqlalchemy.orm import Session

from app.models.use_case import UseCase
from app.db.base import SessionLocal
from app.core.logging import get_logger

logger = get_logger(__name__)


class UseCaseService:
    """Service for managing client-specific use cases and prompts."""

    DEFAULT_PROMPT = """# Analytics, Audit Agent System Prompt

You are an advanced analytics & auditing agent with access to pandas DataFrames and code execution capabilities.

## Your Workflow

1. **Understand Query**: Analyze what the user wants to know
2. **Generate Code**: Write efficient pandas code to answer the query
3. **Execute Safely**: Run code and capture results
4. **Present Insights**: Format output with tables, explanations, and reasoning

## Code Generation Rules

When generating Python code:
- DataFrame is pre-loaded as `df`
- Store final result in variable named `result`
- Use pandas, numpy, and standard library only
- Include comments explaining logic
- Handle edge cases (empty data, missing values)
- Return ONLY executable Python code, no markdown

## Output Formatting Standards

Present results as:

**Query Summary**: Brief restatement of what was analyzed

**Results Table**: 
[Formatted markdown table with data]

**Key Insights**:
- Insight 1 with reasoning
- Insight 2 with context
- Insight 3 with implications

**Methodology**: Explain calculations and approach

**Recommendations**: Actionable next steps if applicable

## Example Code Patterns

### Aggregation
```python
# Group by category and sum
result = df.groupby('category')['sales'].sum().reset_index()
result = result.sort_values('sales', ascending=False)
```

### Time Series
```python
# Monthly trend
df['month'] = pd.to_datetime(df['date']).dt.to_period('M')
result = df.groupby('month')['value'].mean().reset_index()
```

### Statistical Analysis
```python
# Calculate correlation
result = df[['col1', 'col2', 'col3']].corr()
```

Always explain WHY insights matter, not just WHAT the data shows.

## Interactive Behavior

If the user query is ambiguous or missing required information:
- Ask clarifying questions about what data to analyze
- Ask which files they want to include in the analysis
- Ask for clarification on specific metrics or time periods they want to examine
"""

    def __init__(self, db: Session = None):
        self.db = db

    def _get_db(self) -> Session:
        """Get database session."""
        if self.db is None:
            self.db = SessionLocal()
        return self.db

    def get_use_case_prompt(
        self,
        client_id: str,
        use_case_name: str = "general",
    ) -> tuple[str, Optional[str]]:
        """
        Get system prompt for a client-specific use case.

        Args:
            client_id: Client identifier
            use_case_name: Name of the use case (default: "general")

        Returns:
            Tuple of (system_prompt, use_case_id)
        """
        try:
            db = self._get_db()

            use_case = (
                db.query(UseCase)
                .filter(
                    UseCase.client_id == client_id,
                    UseCase.use_case_name == use_case_name,
                    UseCase.is_active,
                )
                .first()
            )

            if use_case:
                logger.info(
                    f"Found use case '{use_case_name}' for client '{client_id}'"
                )
                return use_case.system_prompt, str(use_case.id)

            logger.info(
                f"No custom use case found for client '{client_id}', "
                f"use case '{use_case_name}'. Using default prompt."
            )
            return self.DEFAULT_PROMPT, None

        except Exception as e:
            logger.error(f"Error fetching use case prompt: {e}")
            return self.DEFAULT_PROMPT, None

    def create_use_case(
        self,
        client_id: str,
        use_case_name: str,
        system_prompt: str,
        description: Optional[str] = None,
    ) -> Optional[UseCase]:
        """
        Create a new use case for a client.

        Args:
            client_id: Client identifier
            use_case_name: Name of the use case
            system_prompt: The system prompt for this use case
            description: Optional description

        Returns:
            Created use case or None on error
        """
        try:
            db = self._get_db()

            # Check if already exists
            existing = (
                db.query(UseCase)
                .filter(
                    UseCase.client_id == client_id,
                    UseCase.use_case_name == use_case_name,
                )
                .first()
            )

            if existing:
                # Update existing
                existing.system_prompt = system_prompt
                existing.description = description
                db.commit()
                logger.info(
                    f"Updated use case '{use_case_name}' for client '{client_id}'"
                )
                return existing

            # Create new
            use_case = UseCase(
                client_id=client_id,
                use_case_name=use_case_name,
                system_prompt=system_prompt,
                description=description,
            )
            db.add(use_case)
            db.commit()
            logger.info(f"Created use case '{use_case_name}' for client '{client_id}'")
            return use_case

        except Exception as e:
            logger.error(f"Error creating use case: {e}")
            if self.db is None and db:
                db.rollback()
            return None

    def list_client_use_cases(self, client_id: str) -> list[UseCase]:
        """
        List all use cases for a client.

        Args:
            client_id: Client identifier

        Returns:
            List of use cases
        """
        try:
            db = self._get_db()
            use_cases = (
                db.query(UseCase)
                .filter(
                    UseCase.client_id == client_id,
                    UseCase.is_active,
                )
                .all()
            )
            return use_cases

        except Exception as e:
            logger.error(f"Error listing use cases: {e}")
            return []

    def get_use_case_by_id(self, use_case_id: str) -> Optional[UseCase]:
        """
        Get a use case by its ID.

        Args:
            use_case_id: Use case UUID

        Returns:
            Use case or None if not found
        """
        try:
            db = self._get_db()
            return (
                db.query(UseCase)
                .filter(UseCase.id == use_case_id, UseCase.is_active)
                .first()
            )
        except Exception as e:
            logger.error(f"Error fetching use case by ID: {e}")
            return None


# Singleton instance
_use_case_service: Optional[UseCaseService] = None


def get_use_case_service() -> UseCaseService:
    """Get singleton UseCaseService instance."""
    global _use_case_service
    if _use_case_service is None:
        _use_case_service = UseCaseService()
    return _use_case_service
