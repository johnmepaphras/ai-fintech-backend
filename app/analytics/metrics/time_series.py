"""Time Series Analytics"""

import pandas as pd


class TimeSeriesAnalyzer:
    """Time series analysis utilities."""

    @staticmethod
    def resample(
        df: pd.DataFrame,
        date_column: str,
        freq: str = "M",
        agg_column: str = None,
    ) -> pd.DataFrame:
        """Resample time series data."""
        df = df.copy()
        df[date_column] = pd.to_datetime(df[date_column])
        df = df.set_index(date_column)

        if agg_column:
            return df[agg_column].resample(freq).sum().reset_index()
        return df.resample(freq).sum().reset_index()

    @staticmethod
    def rolling_average(
        df: pd.DataFrame,
        column: str,
        window: int = 7,
    ) -> pd.DataFrame:
        """Calculate rolling average."""
        df = df.copy()
        df[f"{column}_rolling_{window}"] = df[column].rolling(window=window).mean()
        return df

    @staticmethod
    def trend_analysis(
        df: pd.DataFrame,
        date_column: str,
        value_column: str,
    ) -> dict:
        """Analyze trend."""
        df = df.copy()
        df[date_column] = pd.to_datetime(df[date_column])
        df = df.sort_values(date_column)

        slope = (df[value_column].iloc[-1] - df[value_column].iloc[0]) / len(df)

        return {
            "trend": "increasing" if slope > 0 else "decreasing",
            "slope": slope,
        }
