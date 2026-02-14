"""Analytics-related schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field
from enum import Enum


class QueryType(str, Enum):
    """Query type enum."""

    METRICS = "metrics"
    INSIGHTS = "insights"
    PREDICTION = "prediction"
    COMPARISON = "comparison"
    TREND = "trend"


class TimeRange(str, Enum):
    """Time range enum."""

    LAST_HOUR = "1h"
    LAST_DAY = "1d"
    LAST_WEEK = "7d"
    LAST_MONTH = "30d"
    LAST_QUARTER = "90d"
    LAST_YEAR = "365d"
    CUSTOM = "custom"


class QueryRequest(BaseModel):
    """Schema for analytics query requests."""

    query: str = Field(..., min_length=1, max_length=1000)
    query_type: QueryType = QueryType.METRICS
    time_range: TimeRange = TimeRange.LAST_DAY
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    filters: Dict[str, Any] = Field(default_factory=dict)
    group_by: Optional[List[str]] = None
    workflow_ids: Optional[List[str]] = None


class MetricValue(BaseModel):
    """Schema for metric values."""

    name: str
    value: Union[float, int, str]
    unit: Optional[str] = None
    change_percent: Optional[float] = None
    trend: Optional[str] = None  # "up", "down", "stable"


class MetricsResponse(BaseModel):
    """Schema for metrics responses."""

    workflow_id: Optional[str] = None
    time_range: str
    date_from: datetime
    date_to: datetime
    metrics: List[MetricValue]
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class InsightData(BaseModel):
    """Schema for insight data."""

    type: str
    title: str
    description: str
    severity: str  # "info", "warning", "critical"
    confidence: float = Field(..., ge=0, le=1)
    related_metrics: List[str] = Field(default_factory=list)
    recommendation: Optional[str] = None


class InsightResponse(BaseModel):
    """Schema for insights responses."""

    workflow_id: Optional[str] = None
    insights: List[InsightData]
    summary: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class ChartType(str, Enum):
    """Chart type enum."""

    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    AREA = "area"
    SCATTER = "scatter"
    TABLE = "table"


class DataPoint(BaseModel):
    """Schema for data points."""

    label: str
    value: Union[float, int]
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class SeriesData(BaseModel):
    """Schema for series data."""

    name: str
    data: List[DataPoint]
    color: Optional[str] = None


class VisualizationResponse(BaseModel):
    """Schema for visualization responses."""

    chart_type: ChartType
    title: str
    subtitle: Optional[str] = None
    series: List[SeriesData]
    x_axis_label: Optional[str] = None
    y_axis_label: Optional[str] = None
    generated_at: datetime = Field(default_factory=datetime.utcnow)


class DashboardWidget(BaseModel):
    """Schema for dashboard widgets."""

    id: str
    type: str
    title: str
    config: Dict[str, Any]
    position: Dict[str, int]
    size: Dict[str, int]


class DashboardResponse(BaseModel):
    """Schema for dashboard responses."""

    id: str
    name: str
    description: Optional[str] = None
    widgets: List[DashboardWidget]
    created_by: str
    created_at: datetime
    updated_at: Optional[datetime] = None
