from enum import Enum
class RiskLevel(str, Enum):
    """Risk severity levels for audit findings"""
    CRITICAL = "critical"      # Immediate action required
    HIGH = "high"              # Significant risk, address urgently
    MEDIUM = "medium"          # Moderate risk, plan remediation
    LOW = "low"                # Minor issue, monitor
    INFORMATIONAL = "informational"  # No risk, FYI
