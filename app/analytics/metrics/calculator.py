"""
Metrics Calculator
"""

from typing import Dict, List, Optional
import pandas as pd


class MetricsCalculator:
    """Calculate various metrics from data."""

    @staticmethod
    def calculate_basic_stats(
        df: pd.DataFrame,
        column: str,
    ) -> Dict[str, float]:
        """Calculate basic statistics for a column."""
        if column not in df.columns:
            return {}

        return {
            "mean": float(df[column].mean()),
            "median": float(df[column].median()),
            "std": float(df[column].std()),
            "min": float(df[column].min()),
            "max": float(df[column].max()),
            "count": int(df[column].count()),
        }

    @staticmethod
    def calculate_aggregation(
        df: pd.DataFrame,
        group_by: str,
        agg_column: str,
        agg_func: str = "sum",
    ) -> pd.DataFrame:
        """Calculate grouped aggregation."""
        if group_by not in df.columns or agg_column not in df.columns:
            return pd.DataFrame()

        return df.groupby(group_by)[agg_column].agg(agg_func).reset_index()

    @staticmethod
    def calculate_correlation(
        df: pd.DataFrame,
        columns: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """Calculate correlation matrix."""
        if columns:
            df = df[columns]
        return df.corr()
