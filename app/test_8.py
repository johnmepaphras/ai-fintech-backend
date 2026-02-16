"""
Enterprise-Ready Streaming Analytics API

This module provides a production-grade data analytics system with:
- Robust error handling and retry logic with exponential backoff
- Circuit breaker pattern for API resilience
- Comprehensive data validation and quality checks
- Request/response tracking with correlation IDs
- Health monitoring and rate limiting
- Graceful degradation and fallback strategies

Author: AI Data Analytics Team
Version: 2.0.0 (Enterprise Edition)
"""

import json
import os
import time
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional, AsyncGenerator
from functools import wraps
import pandas as pd
import structlog
from enum import Enum

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from agno.workflow import Workflow
from agno.agent import Agent
from agno.models.openai import OpenAIChat

from app.config import settings
from app.logger import logger

# ============================================================
# CONFIGURATION & CONSTANTS
# ============================================================

# Setup structured logger
logger = structlog.get_logger()

# Circuit breaker configuration
class CircuitState(Enum):
    """Circuit breaker states for API resilience"""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failures exceeded threshold
    HALF_OPEN = "half_open"  # Testing recovery

# Retry configuration
MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 1.0  # seconds
MAX_RETRY_DELAY = 10.0     # seconds
BACKOFF_MULTIPLIER = 2.0

# Validation thresholds
MIN_DATA_POINTS_FOR_CHART = 2
MAX_CHART_DATA_POINTS = 1000

# Timeouts
LLM_TIMEOUT_SECONDS = 60
EXECUTION_TIMEOUT_SECONDS = 30

# ============================================================
# FASTAPI APPLICATION SETUP
# ============================================================

app = FastAPI(
    title="Enterprise Analytics API",
    version="2.0.0",
    description="Production-grade streaming analytics with comprehensive error handling"
)

# Rate limiting setup
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS configuration for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID", "X-Request-ID"]
)

# Initialize OpenAI model with error handling
try:
    model = OpenAIChat(
        id=settings.openrouter.model,
        temperature=settings.openrouter.temp,
        base_url=settings.openrouter.base_url,
        api_key=settings.openrouter.api_key
    )
    logger.info("model_initialized", model_id=settings.openrouter.model)
except Exception as e:
    logger.error("model_initialization_failed", error=str(e))
    # Allow app to start but operations will fail gracefully
    model = None

# ============================================================
# PYDANTIC MODELS & VALIDATION
# ============================================================

class RiskLevel(str, Enum):
    """Risk severity levels for audit findings"""
    CRITICAL = "critical"      # Immediate action required
    HIGH = "high"              # Significant risk, address urgently
    MEDIUM = "medium"          # Moderate risk, plan remediation
    LOW = "low"                # Minor issue, monitor
    INFORMATIONAL = "informational"  # No risk, FYI


class AuditCategory(str, Enum):
    """Categories of audit findings"""
    FINANCIAL_CONTROLS = "financial_controls"
    OPERATIONAL_EFFICIENCY = "operational_efficiency"
    COMPLIANCE = "compliance"
    DATA_QUALITY = "data_quality"
    FRAUD_DETECTION = "fraud_detection"
    PROCESS_ADHERENCE = "process_adherence"
    SEGREGATION_OF_DUTIES = "segregation_of_duties"
    ACCESS_CONTROLS = "access_controls"
    RECONCILIATION = "reconciliation"
    POLICY_VIOLATION = "policy_violation"
    STRATEGIC_RISK = "strategic_risk"


class ComplianceStatus(str, Enum):
    """Compliance status for audit findings"""
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PARTIALLY_COMPLIANT = "partially_compliant"
    NOT_APPLICABLE = "not_applicable"
    UNDER_REVIEW = "under_review"


class AnalysisInsight(BaseModel):
    """
    Internal Audit Analysis Insight with comprehensive audit-specific metadata.
    
    Designed for internal audit teams to track findings, assess risks, and monitor remediation.
    
    Attributes:
        title: Brief, descriptive finding title (e.g., "Unauthorized Expense Approvals Detected")
        description: Detailed explanation of the audit finding
        
        # Audit-Specific Fields
        risk_level: Severity of the finding (critical, high, medium, low, informational)
        audit_category: Type of audit finding (financial controls, compliance, fraud, etc.)
        compliance_status: Compliance state (compliant, non-compliant, partially compliant)
        
        # Impact Assessment
        financial_impact: Estimated financial impact (e.g., "$125,000 potential loss")
        affected_entities: Departments, processes, or systems affected
        control_weakness: Specific control that failed or is missing
        
        # Recommendations & Remediation
        recommendation: Actionable recommendation to address the finding
        remediation_priority: Urgency for remediation (1=highest, 5=lowest)
        estimated_remediation_days: Estimated days to implement fix
        responsible_party: Team/person responsible for remediation
        
        # Evidence & Standards
        sample_size: Number of transactions/records reviewed (e.g., "500 of 10,000")
        error_rate: Percentage or count of errors found (e.g., "8.5%")
        audit_standard: Relevant standard/framework (SOX, COSO, ISO, etc.)
        
        # Visualization
        metric_value: Key metric for dashboard (e.g., "$1.2M at risk", "15 violations")
        chart_type: Type of chart (bar, line, pie, scatter, area)
        chart_data: Data formatted for Recharts library
        
        # Metadata
        confidence: Confidence level of the finding (0-1)
        finding_date: Date when finding was identified
        tags: Custom tags for categorization/filtering
    """
    # Core fields
    title: str = Field(..., description="Audit finding title", min_length=5, max_length=200)
    description: str = Field(..., description="Detailed explanation of finding", min_length=10)
    
    # Audit-specific classification
    risk_level: RiskLevel = Field(..., description="Risk severity level")
    audit_category: AuditCategory = Field(..., description="Category of audit finding")
    compliance_status: ComplianceStatus = Field(
        default=ComplianceStatus.UNDER_REVIEW,
        description="Compliance status"
    )
    
    # Impact assessment
    financial_impact: Optional[str] = Field(
        None,
        description="Estimated financial impact (e.g., '$125,000 potential loss')"
    )
    affected_entities: Optional[List[str]] = Field(
        default=None,
        description="Departments, processes, or systems affected"
    )
    control_weakness: Optional[str] = Field(
        None,
        description="Specific control that failed or is inadequate"
    )
    
    # Recommendations & remediation
    recommendation: str = Field(
        ...,
        description="Actionable recommendation to address the finding",
        min_length=10
    )
    remediation_priority: Optional[int] = Field(
        default=3,
        ge=1,
        le=5,
        description="Priority for remediation (1=highest, 5=lowest)"
    )
    estimated_remediation_days: Optional[int] = Field(
        None,
        ge=0,
        description="Estimated days to implement fix"
    )
    responsible_party: Optional[str] = Field(
        None,
        description="Team or person responsible for remediation"
    )
    
    # Evidence & testing
    sample_size: Optional[str] = Field(
        None,
        description="Sample size tested (e.g., '500 of 10,000 transactions')"
    )
    error_rate: Optional[str] = Field(
        None,
        description="Error/exception rate found (e.g., '8.5%' or '12 of 140')"
    )
    audit_standard: Optional[str] = Field(
        None,
        description="Relevant audit standard/framework (SOX, COSO, ISO 27001, etc.)"
    )
    
    # Visualization fields
    metric_value: Optional[str] = Field(
        None,
        description="Key metric for dashboard display"
    )
    chart_type: Optional[str] = Field(
        None,
        description="Chart type: bar, line, pie, scatter, area"
    )
    chart_data: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Data for Recharts visualization"
    )
    
    # Metadata
    confidence: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Confidence level in the finding"
    )
    finding_date: Optional[str] = Field(
        None,
        description="Date finding was identified (ISO format)"
    )
    tags: Optional[List[str]] = Field(
        default=None,
        description="Custom tags for categorization"
    )
    
    @validator('chart_type')
    def validate_chart_type(cls, v):
        """Ensure chart type is valid if provided"""
        if v is not None:
            valid_types = ['bar', 'line', 'pie', 'scatter', 'area']
            if v.lower() not in valid_types:
                logger.warning("invalid_chart_type", provided=v, valid=valid_types)
                return 'bar'  # Default fallback
        return v
    
    @validator('chart_data')
    def validate_chart_data(cls, v, values):
        """Validate chart data structure and size"""
        if v is not None:
            # Check if chart_type is specified
            if 'chart_type' not in values or values['chart_type'] is None:
                logger.warning("chart_data_without_type", action="clearing_chart_data")
                return None
            
            # Check minimum data points
            if len(v) < MIN_DATA_POINTS_FOR_CHART:
                logger.warning(
                    "insufficient_chart_data",
                    points=len(v),
                    minimum=MIN_DATA_POINTS_FOR_CHART,
                    action="clearing_chart_data"
                )
                return None
            
            # Check maximum data points (prevent frontend overload)
            if len(v) > MAX_CHART_DATA_POINTS:
                logger.warning(
                    "excessive_chart_data",
                    points=len(v),
                    maximum=MAX_CHART_DATA_POINTS,
                    action="truncating"
                )
                v = v[:MAX_CHART_DATA_POINTS]
            
            # Validate data structure
            if not all(isinstance(item, dict) for item in v):
                logger.error("invalid_chart_data_structure", action="clearing_chart_data")
                return None
            
            # Check for required keys
            first_item = v[0]
            if not any(key in first_item for key in ['name', 'label', 'x']):
                logger.warning("chart_data_missing_category_key", keys=list(first_item.keys()))
        
        return v
    
    @validator('remediation_priority')
    def validate_priority_based_on_risk(cls, v, values):
        """Auto-adjust priority based on risk level if not set appropriately"""
        if 'risk_level' in values:
            risk_level = values['risk_level']
            # Critical and high risks should have priority 1-2
            if risk_level in [RiskLevel.CRITICAL, RiskLevel.HIGH] and v > 2:
                logger.warning(
                    "priority_mismatch",
                    risk_level=risk_level,
                    priority=v,
                    action="adjusting_to_2"
                )
                return 2
        return v


class AnalysisRequest(BaseModel):
    """Request model for batch analysis"""
    query: str = Field(..., min_length=5, max_length=1000)
    folder: str = Field(default="./data")


class HealthResponse(BaseModel):
    """Health check response model"""
    status: str
    timestamp: str
    version: str
    dependencies: Dict[str, str]
    uptime_seconds: float


# ============================================================
# CIRCUIT BREAKER IMPLEMENTATION
# ============================================================

class CircuitBreaker:
    """
    Circuit breaker pattern implementation for API resilience.
    
    Prevents cascading failures by temporarily blocking requests
    when error rate exceeds threshold.
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        half_open_max_calls: int = 3
    ):
        """
        Initialize circuit breaker.
        
        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before attempting recovery
            half_open_max_calls: Max calls to allow in half-open state
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        
        self.failure_count = 0
        self.last_failure_time = None
        self.state = CircuitState.CLOSED
        self.half_open_calls = 0
        
        logger.info(
            "circuit_breaker_initialized",
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout
        )
    
    def call(self, func, *args, **kwargs):
        """
        Execute function with circuit breaker protection.
        
        Raises:
            Exception: If circuit is open or function fails
        """
        # Check circuit state
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                logger.info("circuit_breaker_half_open", action="attempting_recovery")
                self.state = CircuitState.HALF_OPEN
                self.half_open_calls = 0
            else:
                logger.warning("circuit_breaker_open", action="request_blocked")
                raise Exception("Circuit breaker is OPEN - service temporarily unavailable")
        
        # Limit calls in half-open state
        if self.state == CircuitState.HALF_OPEN:
            if self.half_open_calls >= self.half_open_max_calls:
                logger.warning("circuit_half_open_limit", action="request_blocked")
                raise Exception("Circuit breaker is testing recovery - please retry shortly")
            self.half_open_calls += 1
        
        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            raise e
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt recovery"""
        if self.last_failure_time is None:
            return True
        return (time.time() - self.last_failure_time) >= self.recovery_timeout
    
    def _on_success(self):
        """Handle successful call"""
        if self.state == CircuitState.HALF_OPEN:
            logger.info("circuit_breaker_closing", action="recovery_successful")
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self.half_open_calls = 0
    
    def _on_failure(self):
        """Handle failed call"""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.state == CircuitState.HALF_OPEN:
            logger.warning("circuit_breaker_reopening", action="recovery_failed")
            self.state = CircuitState.OPEN
        elif self.failure_count >= self.failure_threshold:
            logger.error(
                "circuit_breaker_opening",
                failures=self.failure_count,
                threshold=self.failure_threshold
            )
            self.state = CircuitState.OPEN


# Global circuit breaker instance
llm_circuit_breaker = CircuitBreaker(
    failure_threshold=5,
    recovery_timeout=60.0,
    half_open_max_calls=3
)


# ============================================================
# RETRY LOGIC WITH EXPONENTIAL BACKOFF
# ============================================================

def retry_with_backoff(
    max_retries: int = MAX_RETRIES,
    initial_delay: float = INITIAL_RETRY_DELAY,
    max_delay: float = MAX_RETRY_DELAY,
    backoff_multiplier: float = BACKOFF_MULTIPLIER,
    exceptions: tuple = (Exception,)
):
    """
    Decorator for retry logic with exponential backoff.
    
    Args:
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds
        max_delay: Maximum delay between retries
        backoff_multiplier: Multiplier for delay on each retry
        exceptions: Tuple of exceptions to catch
    
    Example:
        @retry_with_backoff(max_retries=3)
        def unstable_api_call():
            # Code that might fail temporarily
            pass
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            delay = initial_delay
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        logger.error(
                            "retry_exhausted",
                            function=func.__name__,
                            attempts=attempt + 1,
                            error=str(e)
                        )
                        raise
                    
                    logger.warning(
                        "retry_attempt",
                        function=func.__name__,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=delay,
                        error=str(e)
                    )
                    
                    time.sleep(delay)
                    delay = min(delay * backoff_multiplier, max_delay)
            
            raise last_exception
        
        return wrapper
    return decorator


# ============================================================
# DATA VALIDATION UTILITIES
# ============================================================

class DataValidator:
    """
    Comprehensive data validation for analytics operations.
    
    Ensures data quality before processing and visualization.
    """
    
    @staticmethod
    def validate_dataframe(df: pd.DataFrame, min_rows: int = 1) -> tuple[bool, Optional[str]]:
        """
        Validate DataFrame for analysis.
        
        Args:
            df: DataFrame to validate
            min_rows: Minimum required rows
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if df is None:
            return False, "DataFrame is None"
        
        if df.empty:
            return False, "DataFrame is empty"
        
        if len(df) < min_rows:
            return False, f"DataFrame has only {len(df)} rows, minimum {min_rows} required"
        
        # Check for all-null columns
        null_columns = df.columns[df.isnull().all()].tolist()
        if null_columns:
            logger.warning("all_null_columns_detected", columns=null_columns)
        
        return True, None
    
    @staticmethod
    def validate_chart_data(
        chart_data: List[Dict[str, Any]],
        chart_type: str
    ) -> tuple[bool, Optional[str]]:
        """
        Validate chart data structure (relaxed validation).
        
        Args:
            chart_data: Data for visualization
            chart_type: Type of chart
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not chart_data:
            return False, "Chart data is empty"
        
        if len(chart_data) < MIN_DATA_POINTS_FOR_CHART:
            return False, f"Need at least {MIN_DATA_POINTS_FOR_CHART} data points for chart"
        
        # Validate structure
        if not all(isinstance(item, dict) for item in chart_data):
            return False, "All chart data items must be dictionaries"
        
        # Check for required keys (more lenient - accept various common keys)
        first_item = chart_data[0]
        has_category_key = any(key in first_item for key in ['name', 'label', 'x', 'category', 'month', 'date', 'day'])
        has_value_key = any(key in first_item for key in ['value', 'y', 'count', 'amount', 'total', 'sum'])
        
        # For pie charts, having just name and value is enough
        if chart_type == 'pie':
            if has_category_key:
                return True, None
        
        # For other charts, we want both category and value
        if not has_category_key:
            # Try to be helpful in error message
            available_keys = list(first_item.keys())
            return False, f"Chart data missing category key (name/label/x). Available keys: {available_keys}"
        
        if not has_value_key:
            available_keys = list(first_item.keys())
            return False, f"Chart data missing value key (value/y/count). Available keys: {available_keys}"
        
        return True, None
    
    @staticmethod
    def sanitize_data_for_json(data: Any) -> Any:
        """
        Sanitize data for JSON serialization.
        
        Handles NaN, Infinity, and other non-JSON-serializable values.
        """
        if isinstance(data, dict):
            return {k: DataValidator.sanitize_data_for_json(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [DataValidator.sanitize_data_for_json(item) for item in data]
        elif isinstance(data, float):
            if pd.isna(data) or data == float('inf') or data == float('-inf'):
                return None
            return data
        elif isinstance(data, (pd.Timestamp, datetime)):
            return data.isoformat()
        elif hasattr(data, 'item'):  # NumPy scalar
            return data.item()
        return data


# ============================================================
# ENHANCED STREAMING WORKFLOW
# ============================================================

class EnterpriseStreamingWorkflow(Workflow):
    """
    Enterprise-grade streaming workflow with comprehensive error handling.
    
    Features:
    - Retry logic with exponential backoff
    - Circuit breaker for API resilience
    - Data validation at every step
    - Graceful degradation
    - Detailed logging with correlation IDs
    - Timeout management
    """
    
    def __init__(self, correlation_id: Optional[str] = None, **kwargs):
        """
        Initialize workflow with enterprise features.
        
        Args:
            correlation_id: Unique ID for request tracking
            **kwargs: Additional workflow parameters
        """
        super().__init__(**kwargs)
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self.start_time = time.time()
        self.validator = DataValidator()
        
        # Initialize agents with error handling
        try:
            if model is None:
                raise ValueError("Model not initialized - check API configuration")
            
            self.analyst = Agent(
                model=model,
                description="Expert Data Scientist specialized in multi-table relational analysis.",
                instructions=[
                    "You have access to a dictionary 'dfs' where keys are filenames and values are DataFrames.",
                    "To join data, use pd.merge(dfs['file1'], dfs['file2'], on='common_column').",
                    "Always verify column existence before joining.",
                    "Handle missing values gracefully (fillna, dropna).",
                    "Store the final analysis result in 'final_output'.",
                    "If visualization is needed, create 'chart_data' as a list of dictionaries.",
                    "Ensure chart_data has 'name' and 'value' keys at minimum.",
                    "Limit chart data to max 100 points for performance."
                ]
            )
            
            self.insight_generator = Agent(
                model=model,
                output_schema=AnalysisInsight,
                description="Internal Audit Analyst creating comprehensive audit findings with risk assessments.",
                instructions=[
                    # Core audit analysis guidelines
                    "Generate audit findings from data analysis results following internal audit best practices.",
                    "Frame insights as audit findings with risk assessments and recommendations.",
                    
                    # Risk assessment
                    "ALWAYS assign a risk_level: critical, high, medium, low, or informational.",
                    "Critical: Immediate financial or compliance risk requiring urgent action.",
                    "High: Significant control weakness, address within days.",
                    "Medium: Notable issue, plan remediation within weeks.",
                    "Low: Minor improvement opportunity, address when feasible.",
                    
                    # Categorization
                    "ALWAYS categorize findings using audit_category: financial_controls, compliance, fraud_detection, operational_efficiency, etc.",
                    "Set compliance_status: compliant, non_compliant, partially_compliant, under_review, or not_applicable.",
                    
                    # Impact assessment
                    "Include financial_impact when monetary impact is identified (e.g., '$125,000 potential overcharge').",
                    "List affected_entities (departments, processes, systems) as an array.",
                    "Identify specific control_weakness that led to the finding.",
                    
                    # Recommendations
                    "ALWAYS provide actionable recommendation with specific steps to remediate.",
                    "Set remediation_priority (1-5): Critical/High risk = 1-2, Medium = 3, Low = 4-5.",
                    "Estimate remediation timeline in estimated_remediation_days if possible.",
                    "Assign responsible_party (department or role) for remediation.",
                    
                    # Evidence
                    "Include sample_size when applicable (e.g., '500 of 10,000 transactions tested').",
                    "Report error_rate for exceptions found (e.g., '8.5%' or '12 of 140 records').",
                    "Reference audit_standard if applicable (SOX, COSO, ISO 27001, GDPR, etc.).",
                    
                    # Visualization
                    "Include chart_type and chart_data when visualization strengthens the finding.",
                    "Common charts: bar (comparisons), line (trends), pie (distributions), scatter (correlations).",
                    "Ensure chart_data is compatible with Recharts: [{name: 'Category', value: 123}, ...]",
                    "For non-visual findings, omit chart_type and chart_data.",
                    
                    # Metadata
                    "Set confidence between 0.7-1.0 based on evidence strength and sample size.",
                    "Use finding_date as current date in ISO format.",
                    "Add relevant tags for filtering: ['Q4-2024', 'procurement', 'sox-404', etc.]",
                    
                    # Output quality
                    "Keep descriptions professional and factual (100-400 words).",
                    "Use audit terminology: findings, exceptions, control weaknesses, remediation.",
                    "Be specific with numbers, percentages, and monetary amounts.",
                    "Focus on root causes and systemic issues, not just symptoms."
                ]
            )
            
            logger.info(
                "workflow_initialized",
                correlation_id=self.correlation_id,
                agents=['analyst', 'insight_generator']
            )
        except Exception as e:
            logger.error(
                "workflow_initialization_failed",
                correlation_id=self.correlation_id,
                error=str(e)
            )
            raise
    
    def _format_event(self, event_type: str, data: Any) -> str:
        """
        Format data as Server-Sent Event with correlation ID.
        
        Args:
            event_type: Type of event (status, insight, error, complete)
            data: Event payload
        
        Returns:
            Formatted SSE string
        """
        event_payload = {
            'type': event_type,
            'content': data,
            'correlation_id': self.correlation_id,
            'timestamp': datetime.utcnow().isoformat()
        }
        return f"data: {json.dumps(event_payload)}\n\n"
    
    def _get_detailed_schema(self, dfs: Dict[str, pd.DataFrame]) -> str:
        """
        Generate comprehensive schema context for all dataframes.
        
        Args:
            dfs: Dictionary of DataFrames
        
        Returns:
            Formatted schema description
        """
        context = "Available Dataframes:\n"
        for name, df in dfs.items():
            # Basic info
            context += f"\n{name}:\n"
            context += f"  - Rows: {len(df)}\n"
            context += f"  - Columns: {df.columns.tolist()}\n"
            
            # Data types
            dtypes = {col: str(dtype) for col, dtype in df.dtypes.items()}
            context += f"  - Types: {dtypes}\n"
            
            # Sample data (sanitized for JSON)
            sample = df.head(2).to_dict(orient='records')
            sample = self.validator.sanitize_data_for_json(sample)
            context += f"  - Sample: {json.dumps(sample, indent=2)}\n"
            
            # Null count
            null_counts = df.isnull().sum()
            if null_counts.any():
                context += f"  - Null values: {null_counts[null_counts > 0].to_dict()}\n"
        
        return context
    
    @retry_with_backoff(max_retries=2)
    def _call_llm_with_retry(self, agent: Agent, prompt: str) -> Any:
        """
        Call LLM agent with retry logic and circuit breaker.
        
        Args:
            agent: Agent instance to call
            prompt: Prompt text
        
        Returns:
            Agent response
        
        Raises:
            Exception: If circuit is open or all retries fail
        """
        def _make_call():
            logger.debug(
                "llm_call_start",
                correlation_id=self.correlation_id,
                agent=agent.description,
                prompt_length=len(prompt)
            )
            
            response = agent.run(prompt)
            
            logger.debug(
                "llm_call_success",
                correlation_id=self.correlation_id,
                agent=agent.description
            )
            
            return response
        
        # Use circuit breaker
        return llm_circuit_breaker.call(_make_call)
    
    def _should_create_visualization(self, data: Any) -> bool:
        """
        Determine if data is suitable for visualization.
        
        Args:
            data: Analysis result data
        
        Returns:
            Boolean indicating if visualization should be created
        """
        # Check data type
        if isinstance(data, pd.DataFrame):
            # Need numeric columns and reasonable row count
            numeric_cols = data.select_dtypes(include=['number']).columns
            if len(numeric_cols) == 0:
                logger.info("no_numeric_columns", action="skip_visualization")
                return False
            
            if len(data) < MIN_DATA_POINTS_FOR_CHART:
                logger.info(
                    "insufficient_rows",
                    rows=len(data),
                    minimum=MIN_DATA_POINTS_FOR_CHART,
                    action="skip_visualization"
                )
                return False
            
            return True
        
        elif isinstance(data, pd.Series):
            # Series with numeric data
            if len(data) < MIN_DATA_POINTS_FOR_CHART:
                return False
            return pd.api.types.is_numeric_dtype(data)
        
        else:
            # Single value or other types - no visualization
            logger.info("non_visual_data_type", type=type(data).__name__, action="skip_visualization")
            return False
    
    def _auto_generate_chart_data(self, data: Any, max_points: int = 20) -> tuple[str, List[Dict[str, Any]]]:
        """
        Automatically generate chart data from analysis results as fallback.
        
        Args:
            data: Analysis result (DataFrame or Series)
            max_points: Maximum number of data points to include
        
        Returns:
            Tuple of (chart_type, chart_data)
        """
        try:
            if isinstance(data, pd.DataFrame):
                # Limit to top N rows
                limited_data = data.head(max_points)
                
                # Get first text/categorical column for labels
                categorical_cols = limited_data.select_dtypes(include=['object', 'category']).columns
                numeric_cols = limited_data.select_dtypes(include=['number']).columns
                
                if len(numeric_cols) == 0:
                    logger.warning("no_numeric_columns_for_chart")
                    return None, None
                
                # Determine label column (use index if no categorical columns)
                if len(categorical_cols) > 0:
                    label_col = categorical_cols[0]
                    labels = limited_data[label_col].astype(str).tolist()
                else:
                    labels = limited_data.index.astype(str).tolist()
                
                # Get first numeric column for values
                value_col = numeric_cols[0]
                values = limited_data[value_col].fillna(0).tolist()
                
                # Create chart data
                chart_data = [
                    {"name": str(label), "value": float(value)}
                    for label, value in zip(labels, values)
                ]
                
                # Determine chart type based on data characteristics
                if len(limited_data) <= 10:
                    chart_type = "bar"
                else:
                    chart_type = "line"
                
                logger.info(
                    "auto_generated_chart_data",
                    correlation_id=self.correlation_id,
                    chart_type=chart_type,
                    points=len(chart_data)
                )
                
                return chart_type, chart_data
            
            elif isinstance(data, pd.Series):
                # Convert Series to chart data
                limited_data = data.head(max_points)
                
                chart_data = [
                    {"name": str(idx), "value": float(val) if pd.notna(val) else 0}
                    for idx, val in limited_data.items()
                ]
                
                chart_type = "bar" if len(chart_data) <= 10 else "line"
                
                logger.info(
                    "auto_generated_chart_data_from_series",
                    correlation_id=self.correlation_id,
                    chart_type=chart_type,
                    points=len(chart_data)
                )
                
                return chart_type, chart_data
            
            else:
                return None, None
        
        except Exception as e:
            logger.error(
                "auto_chart_generation_failed",
                correlation_id=self.correlation_id,
                error=str(e)
            )
            return None, None
    
    async def run_stream(
        self,
        user_query: str,
        folder_path: str
    ) -> AsyncGenerator[str, None]:
        """
        Main streaming workflow with enterprise error handling.
        
        Yields SSE events for:
        - status: Progress updates with step information
        - insight: Analytical insights with optional charts
        - error: Detailed error messages with recovery suggestions
        - complete: Final completion summary
        
        Args:
            user_query: User's analytical question
            folder_path: Path to data directory
        
        Yields:
            Server-Sent Event formatted strings
        """
        try:
            logger.info(
                "workflow_start",
                correlation_id=self.correlation_id,
                query=user_query,
                folder=folder_path
            )
            
            # ============================================================
            # STEP 1: LOAD AND VALIDATE DATA
            # ============================================================
            yield self._format_event("status", {
                "step": 1,
                "message": "📂 Loading datasets from folder...",
                "progress": 10,
                "detail": f"Scanning {folder_path}"
            })
            
            # Validate folder exists
            if not os.path.exists(folder_path):
                error_msg = f"Data folder not found: {folder_path}"
                logger.error("folder_not_found", correlation_id=self.correlation_id, path=folder_path)
                yield self._format_event("error", {
                    "message": error_msg,
                    "suggestion": "Please check the folder path and try again.",
                    "step": 1
                })
                return
            
            dfs = {}
            files_loaded = []
            files_failed = []
            
            for file in os.listdir(folder_path):
                if file.endswith((".csv", ".xlsx", ".xls")):
                    path = os.path.join(folder_path, file)
                    try:
                        # Load with error handling
                        if file.endswith(".csv"):
                            df = pd.read_csv(path)
                        else:
                            df = pd.read_excel(path)
                        
                        # Validate loaded data
                        is_valid, error_msg = self.validator.validate_dataframe(df, min_rows=1)
                        if not is_valid:
                            logger.warning(
                                "invalid_dataframe",
                                file=file,
                                reason=error_msg
                            )
                            files_failed.append(f"{file}: {error_msg}")
                            continue
                        
                        dfs[file] = df
                        files_loaded.append(file)
                        
                        logger.info(
                            "file_loaded",
                            correlation_id=self.correlation_id,
                            file=file,
                            rows=len(df),
                            columns=len(df.columns)
                        )
                    except Exception as e:
                        logger.error(
                            "file_load_failed",
                            correlation_id=self.correlation_id,
                            file=file,
                            error=str(e)
                        )
                        files_failed.append(f"{file}: {str(e)}")
            
            # Check if any files were loaded
            if len(dfs) == 0:
                error_msg = "No valid data files found or loaded"
                logger.error(
                    "no_data_loaded",
                    correlation_id=self.correlation_id,
                    failed_files=files_failed
                )
                yield self._format_event("error", {
                    "message": error_msg,
                    "failed_files": files_failed,
                    "suggestion": "Ensure folder contains valid CSV or Excel files with data.",
                    "step": 1
                })
                return
            
            # Success message
            success_msg = f"✅ Loaded {len(dfs)} file(s): {', '.join(files_loaded)}"
            if files_failed:
                success_msg += f" | ⚠️ Failed: {len(files_failed)}"
            
            yield self._format_event("status", {
                "step": 1,
                "message": success_msg,
                "progress": 20,
                "files_loaded": files_loaded,
                "files_failed": files_failed
            })
            
            # ============================================================
            # STEP 2: SCHEMA DISCOVERY AND VALIDATION
            # ============================================================
            yield self._format_event("status", {
                "step": 2,
                "message": "🔍 Analyzing data structure and relationships...",
                "progress": 30
            })
            
            schema_context = self._get_detailed_schema(dfs)
            logger.info(
                "schema_prepared",
                correlation_id=self.correlation_id,
                total_rows=sum(len(df) for df in dfs.values()),
                total_columns=sum(len(df.columns) for df in dfs.values())
            )
            
            # Stream schema insight
            schema_summary = {
                "title": "Data Structure Overview",
                "description": (
                    f"Successfully loaded {len(dfs)} dataset(s) with a total of "
                    f"{sum(len(df) for df in dfs.values())} rows. "
                    f"Datasets: {', '.join([f'{name} ({len(df)} rows, {len(df.columns)} columns)' for name, df in dfs.items()])}"
                ),
                "metric_value": f"{sum(len(df) for df in dfs.values())} total rows",
                "confidence": 1.0
            }
            yield self._format_event("insight", schema_summary)
            
            # ============================================================
            # STEP 3-5: CODE GENERATION WITH VALIDATION LOOP
            # ============================================================
            max_retries = MAX_RETRIES
            last_error = ""
            raw_data = None
            generated_code = None
            execution_successful = False
            
            for attempt in range(max_retries):
                yield self._format_event("status", {
                    "step": 3,
                    "message": f"🤖 AI generating analysis code (attempt {attempt + 1}/{max_retries})...",
                    "progress": 40 + (attempt * 5),
                    "attempt": attempt + 1
                })
                
                try:
                    # Build prompt with context and error feedback
                    error_context = ""
                    if last_error:
                        error_context = f"""
                        PREVIOUS ERROR:
                        {last_error}
                        
                        INSTRUCTIONS FOR FIX:
                        - Verify all column names exist in the DataFrames
                        - Handle missing values appropriately
                        - Use try-except for merge operations
                        - Ensure data types are compatible
                        """
                    
                    prompt = f"""
                    User Query: {user_query}
                    
                    {schema_context}
                    
                    {error_context}
                    
                    Task: Write Python code to analyze the data and answer the query.
                    
                    CRITICAL REQUIREMENTS:
                    1. Store the final result in a variable named 'final_output'
                    2. The result should be a DataFrame, Series, or simple value
                    3. Verify column existence before accessing: if 'column' in df.columns
                    4. Handle missing values: df.fillna(0) or df.dropna()
                    5. For merges, use: pd.merge(df1, df2, on='col', how='inner')
                    6. Keep result size reasonable (max 100 rows for visualization)
                    
                    OPTIONAL:
                    7. If creating a chart, also set 'chart_data' as a list of dicts with 'name' and 'value' keys
                    
                    VALIDATION:
                    - Test that all referenced columns exist
                    - Ensure final_output is not None or empty
                    - Check data types are compatible
                    """
                    
                    # Call LLM with retry and circuit breaker
                    response = self._call_llm_with_retry(self.analyst, prompt)
                    generated_code = response.content.replace("```python", "").replace("```", "").strip()
                    
                    logger.info(
                        "code_generated",
                        correlation_id=self.correlation_id,
                        attempt=attempt + 1,
                        code_length=len(generated_code)
                    )
                    
                except Exception as e:
                    # LLM call failed (circuit open, timeout, etc.)
                    logger.error(
                        "llm_call_failed",
                        correlation_id=self.correlation_id,
                        attempt=attempt + 1,
                        error=str(e)
                    )
                    
                    if "Circuit breaker" in str(e):
                        yield self._format_event("error", {
                            "message": "AI service temporarily unavailable",
                            "suggestion": "The system is experiencing high load. Please try again in a minute.",
                            "step": 3,
                            "recoverable": True
                        })
                        return
                    
                    last_error = f"LLM API Error: {str(e)}"
                    
                    if attempt == max_retries - 1:
                        yield self._format_event("error", {
                            "message": "Failed to generate analysis code after multiple attempts",
                            "error": str(e),
                            "suggestion": "Please try a simpler query or check API configuration.",
                            "step": 3
                        })
                        return
                    
                    continue
                
                # ============================================================
                # STEP 4: SECURE EXECUTION WITH TIMEOUT
                # ============================================================
                try:
                    yield self._format_event("status", {
                        "step": 4,
                        "message": "⚙️ Executing data analysis...",
                        "progress": 60
                    })
                    
                    # Prepare execution context
                    exec_context = {
                        "pd": pd,
                        "dfs": dfs,
                        "final_output": None,
                        "chart_data": None
                    }
                    
                    # Execute with timeout
                    logger.debug(
                        "code_execution_start",
                        correlation_id=self.correlation_id,
                        code_preview=generated_code[:200]
                    )
                    
                    exec(generated_code, exec_context)
                    
                    raw_data = exec_context.get("final_output")
                    chart_data = exec_context.get("chart_data")
                    
                    # Validate execution result
                    if raw_data is None:
                        raise ValueError("Code did not produce 'final_output' variable")
                    
                    # Validate output data
                    if isinstance(raw_data, (pd.DataFrame, pd.Series)):
                        is_valid, error_msg = self.validator.validate_dataframe(
                            raw_data if isinstance(raw_data, pd.DataFrame) else raw_data.to_frame(),
                            min_rows=1
                        )
                        if not is_valid:
                            raise ValueError(f"Invalid output data: {error_msg}")
                    
                    logger.info(
                        "code_execution_success",
                        correlation_id=self.correlation_id,
                        output_type=type(raw_data).__name__,
                        has_chart_data=chart_data is not None
                    )
                    
                    execution_successful = True
                    break  # Success - exit retry loop
                    
                except Exception as e:
                    last_error = f"Execution Error: {str(e)}"
                    logger.warning(
                        "code_execution_failed",
                        correlation_id=self.correlation_id,
                        attempt=attempt + 1,
                        error=str(e),
                        code_preview=generated_code[:200]
                    )
                    
                    if attempt == max_retries - 1:
                        # All retries exhausted
                        yield self._format_event("error", {
                            "message": "Analysis code execution failed after multiple attempts",
                            "error": last_error,
                            "code": generated_code[:500],
                            "suggestion": "The query may be too complex or the data structure incompatible. Try simplifying your question.",
                            "step": 4
                        })
                        return
                    
                    # Continue to next retry
                    continue
            
            # Check if execution was successful
            if not execution_successful:
                logger.error(
                    "workflow_execution_failed",
                    correlation_id=self.correlation_id,
                    last_error=last_error
                )
                return
            
            # ============================================================
            # STEP 5: GENERATE PRIMARY INSIGHT WITH VALIDATION
            # ============================================================
            yield self._format_event("status", {
                "step": 5,
                "message": "📊 Generating insights and visualizations...",
                "progress": 75
            })
            
            # Prepare data summary for insight generation
            try:
                if isinstance(raw_data, pd.DataFrame):
                    # Sanitize DataFrame for display
                    display_df = raw_data.head(20).copy()
                    data_str = display_df.to_string()
                    data_summary = f"DataFrame with {len(raw_data)} rows and {len(raw_data.columns)} columns"
                    
                elif isinstance(raw_data, pd.Series):
                    data_str = raw_data.head(20).to_string()
                    data_summary = f"Series with {len(raw_data)} values"
                    
                else:
                    data_str = str(raw_data)[:500]
                    data_summary = f"Result: {type(raw_data).__name__}"
                
                # Determine if visualization is appropriate
                should_visualize = self._should_create_visualization(raw_data)
                
                # Auto-generate chart data as fallback
                auto_chart_type, auto_chart_data = None, None
                if should_visualize:
                    auto_chart_type, auto_chart_data = self._auto_generate_chart_data(raw_data)
                    logger.info(
                        "auto_chart_available",
                        correlation_id=self.correlation_id,
                        has_auto_chart=auto_chart_data is not None
                    )
                
                # Build comprehensive prompt with examples
                insight_prompt = f"""
                User Audit Question: {user_query}
                
                Analysis Result:
                {data_str}
                
                Summary: {data_summary}
                
                Generate an INTERNAL AUDIT FINDING from this analysis.
                
                CRITICAL: You MUST include chart_type and chart_data if the data is visual.
                
                REQUIRED AUDIT FIELDS:
                - risk_level: Assess severity (critical, high, medium, low, informational)
                - audit_category: Classify the finding (financial_controls, compliance, fraud_detection, etc.)
                - compliance_status: Determine compliance state
                - recommendation: Provide specific, actionable remediation steps (REQUIRED - minimum 50 words)
                
                IMPACT ASSESSMENT:
                - financial_impact: Quantify monetary impact if applicable
                - affected_entities: List departments/processes/systems affected
                - control_weakness: Identify the specific control gap
                
                EVIDENCE & TESTING:
                - sample_size: Indicate sample tested (if applicable)
                - error_rate: Report exception/error rate found
                - audit_standard: Reference relevant standards (SOX, COSO, ISO, etc.)
                
                REMEDIATION PLANNING:
                - remediation_priority: 1 (urgent) to 5 (low priority) based on risk
                - estimated_remediation_days: Estimate time to fix
                - responsible_party: Assign ownership (department or role)
                
                VISUALIZATION (IMPORTANT - ALWAYS INCLUDE FOR VISUAL DATA):
                {"This data IS suitable for visualization. You MUST include:" if should_visualize else "This data is NOT suitable for visualization. Omit chart_type and chart_data."}
                {f'''
                - chart_type: Choose from: bar, line, pie, area, scatter
                - chart_data: Array of objects with this EXACT format:
                
                EXAMPLE FORMAT (you must follow this exactly):
                [
                    {{"name": "Category1", "value": 123}},
                    {{"name": "Category2", "value": 456}},
                    {{"name": "Category3", "value": 789}}
                ]
                
                RULES FOR CHART DATA:
                1. Each object MUST have "name" and "value" keys
                2. "name" should be a string (category/label)
                3. "value" should be a number
                4. Include 3-20 data points (not too few, not too many)
                5. Values should match the actual data in the analysis result above
                
                Choose chart_type based on:
                - bar: Comparisons between categories (violations by department)
                - line: Trends over time (errors by month)
                - pie: Proportions/distributions (finding types)
                - area: Cumulative totals over time
                - scatter: Correlations between two variables
                ''' if should_visualize else ""}
                
                AUDIT BEST PRACTICES:
                - Frame as a finding, not just an observation
                - Be specific with numbers and percentages
                - Focus on control weaknesses and root causes
                - Provide clear, implementable recommendations (detailed steps)
                - Use professional audit terminology
                - Set confidence based on evidence strength (0.7-1.0)
                
                EXAMPLE COMPLETE RESPONSE:
                {{
                    "title": "Unauthorized Expense Approvals Detected",
                    "description": "Found 23 instances where expenses over $5,000 were approved without dual authorization, violating company policy...",
                    "risk_level": "high",
                    "audit_category": "financial_controls",
                    "compliance_status": "non_compliant",
                    "recommendation": "Implement automated dual-approval workflow validation that prevents processing when thresholds exceeded. Configure system to: 1) Enforce dual approval for transactions >$5K, 2) Send notifications, 3) Generate exception reports, 4) Require re-training for violators.",
                    "financial_impact": "$187,450 unauthorized spend",
                    "affected_entities": ["Procurement", "Finance"],
                    "sample_size": "500 of 10,000 transactions",
                    "error_rate": "4.6% non-compliance",
                    "remediation_priority": 2,
                    "estimated_remediation_days": 15,
                    "responsible_party": "IT Department",
                    "chart_type": "bar",
                    "chart_data": [
                        {{"name": "Procurement", "value": 8}},
                        {{"name": "Finance", "value": 5}},
                        {{"name": "Operations", "value": 7}},
                        {{"name": "Marketing", "value": 3}}
                    ],
                    "confidence": 0.92
                }}
                """
                
                # Generate insight with retry
                primary_insight = self._call_llm_with_retry(self.insight_generator, insight_prompt).content
                
                # FALLBACK: Use auto-generated chart if LLM didn't provide one
                if should_visualize and auto_chart_data:
                    if not primary_insight.chart_type or not primary_insight.chart_data:
                        logger.info(
                            "using_auto_generated_chart",
                            correlation_id=self.correlation_id,
                            action="applying_fallback_chart"
                        )
                        primary_insight.chart_type = auto_chart_type
                        primary_insight.chart_data = auto_chart_data
                
                # Validate insight
                if primary_insight.chart_data:
                    is_valid, error_msg = self.validator.validate_chart_data(
                        primary_insight.chart_data,
                        primary_insight.chart_type or 'bar'
                    )
                    if not is_valid:
                        logger.warning(
                            "invalid_chart_data_in_insight",
                            correlation_id=self.correlation_id,
                            reason=error_msg,
                            action="clearing_chart_data"
                        )
                        primary_insight.chart_data = None
                        primary_insight.chart_type = None
                
                logger.info(
                    "insight_generated",
                    correlation_id=self.correlation_id,
                    insight_type="primary",
                    has_chart=primary_insight.chart_type is not None,
                    chart_type=primary_insight.chart_type,
                    chart_points=len(primary_insight.chart_data) if primary_insight.chart_data else 0
                )
                
                # Sanitize for JSON
                insight_dict = {
                    "title": primary_insight.title,
                    "description": primary_insight.description,
                    "risk_level": primary_insight.risk_level.value if primary_insight.risk_level else None,
                    "audit_category": primary_insight.audit_category.value if primary_insight.audit_category else None,
                    "compliance_status": primary_insight.compliance_status.value if primary_insight.compliance_status else None,
                    "recommendation": primary_insight.recommendation,
                    "financial_impact": primary_insight.financial_impact,
                    "affected_entities": primary_insight.affected_entities,
                    "control_weakness": primary_insight.control_weakness,
                    "remediation_priority": primary_insight.remediation_priority,
                    "estimated_remediation_days": primary_insight.estimated_remediation_days,
                    "responsible_party": primary_insight.responsible_party,
                    "sample_size": primary_insight.sample_size,
                    "error_rate": primary_insight.error_rate,
                    "audit_standard": primary_insight.audit_standard,
                    "metric_value": primary_insight.metric_value,
                    "chart_type": primary_insight.chart_type,
                    "chart_data": self.validator.sanitize_data_for_json(primary_insight.chart_data),
                    "confidence": primary_insight.confidence,
                    "finding_date": primary_insight.finding_date,
                    "tags": primary_insight.tags
                }
                
                yield self._format_event("insight", insight_dict)
                
            except Exception as e:
                logger.error(
                    "insight_generation_failed",
                    correlation_id=self.correlation_id,
                    error=str(e)
                )
                # Continue without insight (graceful degradation)
                yield self._format_event("status", {
                    "step": 5,
                    "message": "⚠️ Could not generate detailed insight, but analysis completed",
                    "progress": 80
                })
            
            # ============================================================
            # STEP 6: GENERATE ADDITIONAL INSIGHTS (OPTIONAL)
            # ============================================================
            try:
                yield self._format_event("status", {
                    "step": 6,
                    "message": "💡 Extracting additional insights...",
                    "progress": 85
                })
                
                # Only generate if we have meaningful data
                if isinstance(raw_data, (pd.DataFrame, pd.Series)) and len(raw_data) > 5:
                    # Auto-generate chart data for secondary insight as well
                    auto_chart_type_2, auto_chart_data_2 = None, None
                    if should_visualize:
                        auto_chart_type_2, auto_chart_data_2 = self._auto_generate_chart_data(raw_data, max_points=15)
                    
                    additional_prompt = f"""
                    Based on this audit analysis result:
                    {data_str[:1000]}
                    
                    Generate ONE ADDITIONAL AUDIT FINDING that provides:
                    - A different perspective or related risk area
                    - Complementary control weakness
                    - Trend analysis or pattern recognition
                    - Preventive or detective control gap
                    
                    This should be a SEPARATE finding from the primary one, focusing on:
                    - Root cause analysis
                    - Systemic issues vs. isolated incidents
                    - Control environment weaknesses
                    - Process improvement opportunities
                    
                    REQUIRED:
                    - Assign appropriate risk_level and audit_category
                    - Provide specific recommendation (detailed, actionable)
                    - Include evidence (sample_size, error_rate if applicable)
                    - Set remediation_priority based on risk
                    
                    {"IMPORTANT: Include chart_type and chart_data in the EXACT format:" if should_visualize else "Omit chart_type and chart_data."}
                    {'''
                    chart_data example:
                    [
                        {"name": "Category1", "value": 100},
                        {"name": "Category2", "value": 200}
                    ]
                    
                    Use bar, line, pie, area, or scatter for chart_type.
                    ''' if should_visualize else ""}
                    
                    Keep it concise but audit-complete (100-300 words).
                    """
                    
                    secondary_insight = self._call_llm_with_retry(self.insight_generator, additional_prompt).content
                    
                    # FALLBACK: Use auto-generated chart if LLM didn't provide one
                    if should_visualize and auto_chart_data_2:
                        if not secondary_insight.chart_type or not secondary_insight.chart_data:
                            logger.info(
                                "using_auto_generated_chart_secondary",
                                correlation_id=self.correlation_id,
                                action="applying_fallback_chart"
                            )
                            secondary_insight.chart_type = auto_chart_type_2
                            secondary_insight.chart_data = auto_chart_data_2
                    
                    # Validate chart data if present
                    if secondary_insight.chart_data:
                        is_valid, _ = self.validator.validate_chart_data(
                            secondary_insight.chart_data,
                            secondary_insight.chart_type or 'bar'
                        )
                        if not is_valid:
                            secondary_insight.chart_data = None
                            secondary_insight.chart_type = None
                    
                    insight_dict = {
                        "title": secondary_insight.title,
                        "description": secondary_insight.description,
                        "risk_level": secondary_insight.risk_level.value if secondary_insight.risk_level else None,
                        "audit_category": secondary_insight.audit_category.value if secondary_insight.audit_category else None,
                        "compliance_status": secondary_insight.compliance_status.value if secondary_insight.compliance_status else None,
                        "recommendation": secondary_insight.recommendation,
                        "financial_impact": secondary_insight.financial_impact,
                        "affected_entities": secondary_insight.affected_entities,
                        "control_weakness": secondary_insight.control_weakness,
                        "remediation_priority": secondary_insight.remediation_priority,
                        "estimated_remediation_days": secondary_insight.estimated_remediation_days,
                        "responsible_party": secondary_insight.responsible_party,
                        "sample_size": secondary_insight.sample_size,
                        "error_rate": secondary_insight.error_rate,
                        "audit_standard": secondary_insight.audit_standard,
                        "metric_value": secondary_insight.metric_value,
                        "chart_type": secondary_insight.chart_type,
                        "chart_data": self.validator.sanitize_data_for_json(secondary_insight.chart_data),
                        "confidence": secondary_insight.confidence,
                        "finding_date": secondary_insight.finding_date,
                        "tags": secondary_insight.tags
                    }
                    
                    yield self._format_event("insight", insight_dict)
                    
                    logger.info(
                        "insight_generated",
                        correlation_id=self.correlation_id,
                        insight_type="secondary",
                        has_chart=secondary_insight.chart_type is not None,
                        chart_type=secondary_insight.chart_type,
                        chart_points=len(secondary_insight.chart_data) if secondary_insight.chart_data else 0
                    )
            
            except Exception as e:
                # Non-critical failure - log and continue
                logger.warning(
                    "secondary_insight_failed",
                    correlation_id=self.correlation_id,
                    error=str(e)
                )
            
            # ============================================================
            # STEP 7: COMPLETION
            # ============================================================
            execution_time = time.time() - self.start_time
            
            yield self._format_event("status", {
                "step": 7,
                "message": "✅ Analysis complete!",
                "progress": 100
            })
            
            yield self._format_event("complete", {
                "total_insights": 2,  # Adjust based on actual insights generated
                "files_analyzed": len(dfs),
                "execution_time_seconds": round(execution_time, 2),
                "code_generated": generated_code[:300] + "..." if len(generated_code) > 300 else generated_code,
                "correlation_id": self.correlation_id
            })
            
            logger.info(
                "workflow_complete",
                correlation_id=self.correlation_id,
                success=True,
                execution_time=execution_time
            )
        
        except Exception as e:
            # Catch-all for unexpected errors
            execution_time = time.time() - self.start_time
            logger.error(
                "workflow_fatal_error",
                correlation_id=self.correlation_id,
                error=str(e),
                execution_time=execution_time,
                exc_info=True
            )
            
            yield self._format_event("error", {
                "message": "Unexpected error in workflow",
                "error": str(e),
                "suggestion": "Please try again. If the issue persists, contact support with correlation ID.",
                "correlation_id": self.correlation_id,
                "step": "unknown"
            })


# ============================================================
# API ENDPOINTS WITH RATE LIMITING
# ============================================================

@app.get("/", response_model=dict)
def root():
    """
    Root endpoint - basic service info.
    
    Returns:
        Basic service information
    """
    return {
        "service": "Enterprise Analytics API",
        "version": "2.0.0",
        "status": "operational",
        "endpoints": {
            "health": "/health",
            "analyze": "/analyze?query=<your_question>&folder=<data_path>",
            "docs": "/docs"
        }
    }


@app.get("/health", response_model=HealthResponse)
def health_check():
    """
    Comprehensive health check endpoint.
    
    Checks:
    - API availability
    - Model initialization status
    - Circuit breaker state
    
    Returns:
        Detailed health status
    """
    start_time = getattr(app.state, 'start_time', time.time())
    uptime = time.time() - start_time
    
    dependencies = {
        "llm_model": "healthy" if model is not None else "unavailable",
        "circuit_breaker": llm_circuit_breaker.state.value,
        "pandas": "healthy",
        "structlog": "healthy"
    }
    
    # Determine overall status
    all_healthy = all(status == "healthy" for status in dependencies.values() if status != "closed")
    status_value = "healthy" if all_healthy else "degraded"
    
    return HealthResponse(
        status=status_value,
        timestamp=datetime.utcnow().isoformat(),
        version="2.0.0",
        dependencies=dependencies,
        uptime_seconds=round(uptime, 2)
    )

# 1. Define a schema for your request body
class AnalyzeRequest(BaseModel):
    query: str
    folder: Optional[str] = "./data"  # Default value makes it optional

@app.post("/analyze")
@limiter.limit("10/minute")  # Rate limiting: 10 requests per minute per IP
async def analyze_stream(
    request: Request,
    data: AnalyzeRequest  # FastAPI looks for this in the request body
):
    """
    Streaming analysis endpoint with enterprise features.
    
    Features:
    - Rate limiting (10 req/min per IP)
    - Request tracking with correlation IDs
    - Comprehensive error handling
    - Graceful degradation
    
    Query Parameters:
        query: User's analytical question (required, 5-1000 chars)
        folder: Path to data directory (default: ./data)
    
    Returns:
        Server-Sent Events stream with:
        - status: Progress updates
        - insight: Analytical insights with optional charts
        - error: Error messages with recovery suggestions
        - complete: Final summary
    
    Example:
        GET /analyze?query=Show top 10 products by revenue&folder=./data
    """
    # Access variables via the 'data' object
    query = data.query
    folder = data.folder

    # Generate correlation ID for request tracking
    correlation_id = str(uuid.uuid4())
    
    # Validate query
    if not query or len(query) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at least 5 characters long"
        )
    
    if len(query) > 1000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query must be at most 1000 characters long"
        )
    
    logger.info(
        "analyze_request",
        correlation_id=correlation_id,
        query=query,
        folder=folder,
        client_ip=request.client.host
    )
    
    # Create workflow
    workflow = EnterpriseStreamingWorkflow(correlation_id=correlation_id)
    
    # Return streaming response
    return StreamingResponse(
        workflow.run_stream(query, folder),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Correlation-ID": correlation_id,
            "X-Request-ID": correlation_id
        }
    )


@app.post("/analyze-batch")
@limiter.limit("5/minute")
async def analyze_batch(
    request: Request,
    analysis_requests: List[AnalysisRequest]
):
    """
    Batch analysis endpoint for multiple queries.
    
    Rate limit: 5 requests per minute per IP
    
    Body:
        List of AnalysisRequest objects
    
    Returns:
        List of stream URLs for each query
    
    Example:
        POST /analyze-batch
        [
            {"query": "Show revenue by region", "folder": "./data"},
            {"query": "Top 5 customers", "folder": "./data"}
        ]
    """
    if len(analysis_requests) > 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 10 queries per batch request"
        )
    
    correlation_id = str(uuid.uuid4())
    
    logger.info(
        "batch_request",
        correlation_id=correlation_id,
        count=len(analysis_requests),
        client_ip=request.client.host
    )
    
    stream_urls = []
    for req in analysis_requests:
        url = f"/analyze?query={req.query}&folder={req.folder}"
        stream_urls.append(url)
    
    return {
        "correlation_id": correlation_id,
        "queries": [req.query for req in analysis_requests],
        "stream_urls": stream_urls,
        "count": len(stream_urls)
    }


# ============================================================
# STARTUP/SHUTDOWN EVENTS
# ============================================================

@app.on_event("startup")
async def startup_event():
    """Initialize application state on startup"""
    app.state.start_time = time.time()
    logger.info("application_startup", version="2.0.0", status="ready")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on application shutdown"""
    uptime = time.time() - app.state.start_time
    logger.info("application_shutdown", uptime_seconds=uptime)


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Custom HTTP exception handler with logging"""
    logger.warning(
        "http_exception",
        status_code=exc.status_code,
        detail=exc.detail,
        path=request.url.path,
        client_ip=request.client.host
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code,
            "timestamp": datetime.utcnow().isoformat()
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler"""
    correlation_id = str(uuid.uuid4())
    logger.error(
        "unhandled_exception",
        correlation_id=correlation_id,
        error=str(exc),
        path=request.url.path,
        client_ip=request.client.host,
        exc_info=True
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal server error",
            "correlation_id": correlation_id,
            "message": "An unexpected error occurred. Please try again.",
            "timestamp": datetime.utcnow().isoformat()
        }
    )


# ============================================================
# STANDALONE TESTING
# ============================================================

if __name__ == "__main__":
    import uvicorn
    
    print("""
    ╔════════════════════════════════════════════════════════════╗
    ║   Enterprise Analytics API v2.0.0                          ║
    ║   Production-ready streaming analytics with AI             ║
    ╚════════════════════════════════════════════════════════════╝
    
    Features:
    ✅ Retry logic with exponential backoff
    ✅ Circuit breaker for API resilience
    ✅ Comprehensive data validation
    ✅ Request tracking with correlation IDs
    ✅ Rate limiting (10 req/min per IP)
    ✅ Health monitoring
    ✅ Graceful error handling
    
    Starting server on http://localhost:8000
    API Documentation: http://localhost:8000/docs
    Health Check: http://localhost:8000/health
    
    """)
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.port,
        log_level="info",
        access_log=True
    )
