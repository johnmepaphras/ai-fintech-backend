import time
import structlog
from app.models.ia_circuit_state import CircuitState

logger = structlog.get_logger()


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
