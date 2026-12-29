"""A small thread pool for slow and memory-hungry work.

The default pool of asyncio also hashes passwords: a burst of photos there would stop
every login.
"""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

# Also bounds the memory: at most two images are decoded at the same time.
PHOTO_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="photo")


async def run_in[**P, T](
    executor: ThreadPoolExecutor,
    function: Callable[P, T],
    *args: P.args,
    **kwargs: P.kwargs,
) -> T:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(executor, lambda: function(*args, **kwargs))
