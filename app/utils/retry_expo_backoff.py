import time
from functools import wraps
import structlog
logger = structlog.get_logger()

# Retry configuration
MAX_RETRIES = 3
INITIAL_RETRY_DELAY = 1.0  # seconds
MAX_RETRY_DELAY = 10.0     # seconds
BACKOFF_MULTIPLIER = 2.0

# Timeouts
LLM_TIMEOUT_SECONDS = 60
EXECUTION_TIMEOUT_SECONDS = 30

# ============================================================
# RETRY LOGIC WITH EXPONENTIAL BACKOFF
# ============================================================

def retry_with_backoff(
    max_retries: int = MAX_RETRIES,
    initial_delay: float = INITIAL_RETRY_DELAY,
    max_delay: float = MAX_RETRY_DELAY,
    backoff_multiplier: float = BACKOFF_MULTIPLIER,
    exceptions: tuple = (Exception,)
):
    """
    Decorator for retry logic with exponential backoff.
    
    Args:
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds
        max_delay: Maximum delay between retries
        backoff_multiplier: Multiplier for delay on each retry
        exceptions: Tuple of exceptions to catch
    
    Example:
        @retry_with_backoff(max_retries=3)
        def unstable_api_call():
            # Code that might fail temporarily
            pass
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            delay = initial_delay
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        logger.error(
                            "retry_exhausted",
                            function=func.__name__,
                            attempts=attempt + 1,
                            error=str(e)
                        )
                        raise
                    
                    logger.warning(
                        "retry_attempt",
                        function=func.__name__,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=delay,
                        error=str(e)
                    )
                    
                    time.sleep(delay)
                    delay = min(delay * backoff_multiplier, max_delay)
            
            raise last_exception
        
        return wrapper
    return decorator
