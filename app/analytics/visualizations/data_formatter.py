"""Data Formatter for Visualizations"""

import json
from typing import Any, Dict, List


class DataFormatter:
    """Format data for visualization charts."""

    @staticmethod
    def to_chartjs(data: Dict[str, Any], chart_type: str = "bar") -> Dict[str, Any]:
        """Convert data to Chart.js format."""
        if chart_type == "bar":
            return {
                "type": "bar",
                "data": {
                    "labels": data.get("labels", []),
                    "datasets": [{"data": data.get("values", [])}],
                },
            }
        elif chart_type == "line":
            return {
                "type": "line",
                "data": {
                    "labels": data.get("labels", []),
                    "datasets": [{"data": data.get("values", [])}],
                },
            }
        return {}

    @staticmethod
    def to_table(data: List[Dict], columns: List[str]) -> Dict[str, Any]:
        """Convert data to table format."""
        return {"columns": columns, "rows": data}

    @staticmethod
    def to_json(data: Any) -> str:
        """Convert data to JSON string."""
        return json.dumps(data, default=str)
