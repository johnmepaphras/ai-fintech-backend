"""Data Aggregator"""

from typing import Dict, List
import pandas as pd


class Aggregator:
    """Data aggregation utilities."""

    @staticmethod
    def aggregate(
        df: pd.DataFrame,
        group_by: List[str],
        agg_config: Dict[str, str],
    ) -> pd.DataFrame:
        """Aggregate data with multiple functions."""
        return df.groupby(group_by).agg(agg_config).reset_index()

    @staticmethod
    def pivot_table(
        df: pd.DataFrame,
        index: str,
        columns: str,
        values: str,
        aggfunc: str = "sum",
    ) -> pd.DataFrame:
        """Create pivot table."""
        return pd.pivot_table(
            df,
            index=index,
            columns=columns,
            values=values,
            aggfunc=aggfunc,
        )
