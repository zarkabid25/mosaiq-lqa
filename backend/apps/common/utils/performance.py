import time
import psutil
from typing import Dict, Any
from django.conf import settings
from apps.common.utils.response import StandardResponse


class PerformanceMonitor:
    """
    Monitor API performance for scalability insights
    """

    def __init__(self):
        self.metrics = {}
        self.enabled = getattr(settings, "PERFORMANCE_MONITORING", True)

    def measure_response_time(self, func):
        """Measure response time"""

        def wrapper(*args, **kwargs):
            if not self.enabled:
                return func(*args, **kwargs)

            start_time = time.time()
            result = func(*args, **kwargs)
            end_time = time.time()

            # Add timing to response meta
            if isinstance(result, StandardResponse):
                result.meta["response_time"] = f"{(end_time - start_time):.3f}s"
                result.meta["memory_usage"] = (
                    f"{psutil.Process().memory_info().rss / 1024 / 1024:.1f}MB"
                )

            return result

        return wrapper

    def get_system_metrics(self) -> Dict[str, Any]:
        """Get current system metrics"""
        return {
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_usage": psutil.disk_usage("/").percent,
            "active_connections": len(psutil.net_connections()),
        }


# Global performance monitor
performance_monitor = PerformanceMonitor()
