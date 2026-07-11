import asyncio
import concurrent.futures
from typing import Any, Callable, Dict
from apps.common.utils.response import StandardResponse, ResponseBuilder
from django.conf import settings


class AsyncResponseProcessor:
    """
    Async processing for heavy response operations
    """

    def __init__(self, max_workers: int = None):
        self.max_workers = max_workers or getattr(settings, "ASYNC_RESPONSE_WORKERS", 4)
        self.executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=self.max_workers
        )

    async def process_async_response(
        self, async_function: Callable, *args, **kwargs
    ) -> StandardResponse:
        """Process response asynchronously"""
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.executor, async_function, *args, **kwargs
            )

            return ResponseBuilder.success(
                data=result, message="Data processed successfully"
            )

        except Exception as e:
            return ResponseBuilder.error(
                message="Async processing failed", error_details={"error": str(e)}
            )

    def __del__(self):
        """Cleanup executor"""
        if hasattr(self, "executor"):
            self.executor.shutdown(wait=False)


# Global async processor
async_processor = AsyncResponseProcessor()
