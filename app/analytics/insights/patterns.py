"""Pattern Detection"""

from typing import List


class PatternDetector:
    """Detect patterns in data."""

    def detect_anomalies(self, data: List[float], threshold: float = 2.0) -> List[int]:
        """Detect anomalies using standard deviation."""
        if not data:
            return []

        mean = sum(data) / len(data)
        std = (sum((x - mean) ** 2 for x in data) / len(data)) ** 0.5

        anomalies = []
        for i, val in enumerate(data):
            if abs(val - mean) > threshold * std:
                anomalies.append(i)

        return anomalies

    def detect_outliers(self, data: List[float]) -> List[float]:
        """Detect outliers using IQR method."""
        if len(data) < 4:
            return []

        sorted_data = sorted(data)
        n = len(sorted_data)
        q1 = sorted_data[n // 4]
        q3 = sorted_data[3 * n // 4]
        iqr = q3 - q1

        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr

        return [x for x in data if x < lower or x > upper]
