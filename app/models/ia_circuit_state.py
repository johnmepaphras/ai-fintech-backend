from enum import Enum
# Circuit breaker configuration
class CircuitState(Enum):
    """Circuit breaker states for API resilience"""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failures exceeded threshold
    HALF_OPEN = "half_open"  # Testing recovery
