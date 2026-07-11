import threading
import time
from typing import Dict, List, Any
from queue import Queue
from dataclasses import dataclass
from apps.common.utils.response import StandardResponse, ResponseBuilder


@dataclass
class BatchRequest:
    """Batch request item"""

    request_id: str
    data: Any
    callback: callable
    timestamp: float


class ResponseBatchProcessor:
    """
    Batch multiple similar requests for efficiency
    """

    def __init__(self, batch_size: int = 10, max_wait_time: float = 0.1):
        self.batch_size = batch_size
        self.max_wait_time = max_wait_time
        self.request_queue = Queue()
        self.results = {}
        self.lock = threading.Lock()
        self.processor_thread = threading.Thread(
            target=self._process_batches, daemon=True
        )
        self.processor_thread.start()

    def add_request(self, request_id: str, data: Any, processor_func: callable) -> Any:
        """Add request to batch processing queue"""
        result_event = threading.Event()
        result_container = {}

        def callback(result):
            result_container["result"] = result
            result_event.set()

        batch_request = BatchRequest(
            request_id=request_id, data=data, callback=callback, timestamp=time.time()
        )

        self.request_queue.put((batch_request, processor_func))

        # Wait for result
        if result_event.wait(timeout=5.0):  # 5 second timeout
            return result_container.get("result")
        else:
            return ResponseBuilder.error(
                message="Request timeout", error_details={"request_id": request_id}
            )

    def _process_batches(self):
        """Process batched requests"""
        while True:
            batch = []
            start_time = time.time()

            # Collect batch
            while (
                len(batch) < self.batch_size
                and (time.time() - start_time) < self.max_wait_time
            ):

                try:
                    item = self.request_queue.get(timeout=0.01)
                    batch.append(item)
                except:
                    break

            # Process batch if not empty
            if batch:
                self._process_batch(batch)

    def _process_batch(self, batch: List[tuple]):
        """Process a batch of requests"""
        # Group by processor function
        processor_groups = {}
        for request, processor_func in batch:
            func_name = processor_func.__name__
            if func_name not in processor_groups:
                processor_groups[func_name] = []
            processor_groups[func_name].append((request, processor_func))

        # Process each group
        for func_name, requests in processor_groups.items():
            try:
                # Extract data for batch processing
                batch_data = [req[0].data for req in requests]
                processor_func = requests[0][1]

                # Process batch
                results = processor_func(batch_data)

                # Return results to callbacks
                for i, (request, _) in enumerate(requests):
                    if i < len(results):
                        request.callback(results[i])
                    else:
                        request.callback(
                            ResponseBuilder.error(
                                message="Batch processing error",
                                error_details={"request_id": request.request_id},
                            )
                        )

            except Exception as e:
                # Return error to all requests in failed batch
                for request, _ in requests:
                    request.callback(
                        ResponseBuilder.error(
                            message="Batch processing failed",
                            error_details={
                                "error": str(e),
                                "request_id": request.request_id,
                            },
                        )
                    )


# Global batch processor
batch_processor = ResponseBatchProcessor()
