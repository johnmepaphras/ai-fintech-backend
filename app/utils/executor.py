import asyncio
import functools
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

# Create a global thread pool for CPU-bound tasks like Pandas operations
# This prevents blocking the FastAPI event loop
cpu_executor = ThreadPoolExecutor(
    max_workers=4,  # Adjust based on expected concurrency and CPU cores
    thread_name_prefix="cpu_task_"
)

async def run_in_threadpool(func: Callable[..., Any], *args, **kwargs) -> Any:
    """
    Run a CPU-bound function in the global thread pool.
    
    Example:
        df = await run_in_threadpool(pd.read_csv, "data.csv")
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        cpu_executor, 
        functools.partial(func, *args, **kwargs)
    )
