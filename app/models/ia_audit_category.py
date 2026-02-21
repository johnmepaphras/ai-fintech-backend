from enum import Enum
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
