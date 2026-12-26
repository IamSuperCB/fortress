"""The DICOM listener as the web server hosts it."""

import asyncio
import contextlib
from collections.abc import AsyncIterator

from starlette.concurrency import run_in_threadpool

from iamsupercb.dicom.scp.service import REFRESH_SECONDS, ScpService


async def _follow(service: ScpService) -> None:
    """Look at the document now and then."""
    while True:
        await asyncio.sleep(REFRESH_SECONDS)
        # All of the service can block.
        await run_in_threadpool(service.tend)


@contextlib.asynccontextmanager
async def host_scp(service: ScpService) -> AsyncIterator[None]:
    """Run the listener while the block runs, following its document. A listener that fails is
    logged, and the server carries on."""
    await run_in_threadpool(service.start)
    follower = asyncio.create_task(_follow(service))
    try:
        yield
    finally:
        follower.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await follower
        await run_in_threadpool(service.stop)
