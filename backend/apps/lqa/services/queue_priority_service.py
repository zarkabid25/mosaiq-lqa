"""
Queue Order Management Service
Handles changing the order (position) of jobs in the AI processing queue
"""

import logging
from typing import Dict, Any
from apps.lqa.models import AIProcessingQueue

logger = logging.getLogger(__name__)


class QueuePriorityService:
    """
    Service for managing queue order (position)
    Note: Name kept as 'Priority' for backward compatibility, but now manages order only
    """

    @classmethod
    def change_multiple_job_orders(cls, jobs_data: list) -> Dict[str, Any]:
        """
        Change the order for multiple jobs at once

        Args:
            jobs_data: List of dicts with 'job_id' and 'order'
                      Example: [{'job_id': 123, 'order': 1}, {'job_id': 124, 'order': 2}]

        Returns:
            dict: Result with success status and updated jobs info
        """
        try:
            updated_jobs = []
            failed_jobs = []

            for job_data in jobs_data:
                job_id = job_data.get("job_id")
                new_order = job_data.get("order")

                if not job_id:
                    failed_jobs.append({"job_id": None, "error": "job_id is required"})
                    continue

                if new_order is None:
                    failed_jobs.append({"job_id": job_id, "error": "order is required"})
                    continue

                # Change order for this job
                result = cls.change_job_order(job_id, new_order)

                if result["success"]:
                    updated_jobs.append(
                        {
                            "job_id": job_id,
                            "old_order": result["data"]["old_order"],
                            "new_order": result["data"]["new_order"],
                            "message": "Order updated successfully",
                        }
                    )
                else:
                    failed_jobs.append(
                        {
                            "job_id": job_id,
                            "error": result.get("error", "Unknown error"),
                        }
                    )

            # Recalculate all positions after all changes
            if updated_jobs:
                cls._recalculate_queue_positions()

            return {
                "success": len(failed_jobs) == 0,
                "message": f"Updated order for {len(updated_jobs)} job(s)",
                "updated_jobs": updated_jobs,
                "failed_jobs": failed_jobs,
                "total_updated": len(updated_jobs),
                "total_failed": len(failed_jobs),
            }

        except Exception as e:
            logger.error(f"Error changing multiple job orders: {str(e)}")
            return {"success": False, "error": f"Failed to change job orders: {str(e)}"}

    @classmethod
    def change_job_order(cls, job_id: int, new_order: int) -> Dict[str, Any]:
        """
        Change the order (position) of a job in the queue

        Args:
            job_id: ID of the job to update
            new_order: New order/position number (1, 2, 3...)

        Returns:
            dict: Result with success status and updated queue info
        """
        try:
            # Validate order is a positive integer
            if not isinstance(new_order, int) or new_order < 1:
                return {
                    "success": False,
                    "error": "Order must be a positive integer (1, 2, 3...)",
                }

            # Find the queue entry for the job
            queue_entry = AIProcessingQueue.objects.filter(
                job_id=job_id, status="pending"  # Can only change order of pending jobs
            ).first()

            if not queue_entry:
                return {
                    "success": False,
                    "error": f"Job {job_id} is not in the pending queue. Only pending jobs can have their order changed.",
                }

            # Store old position for response
            old_order = queue_entry.position

            # Get total pending jobs
            total_pending = AIProcessingQueue.objects.filter(status="pending").count()

            # Validate new order is within range
            if new_order > total_pending:
                new_order = total_pending  # Set to last position if too high

            # Update position
            queue_entry.position = new_order
            queue_entry.save()

            # Recalculate positions for all pending jobs
            cls._recalculate_queue_positions()

            # Refresh the entry to get updated position
            queue_entry.refresh_from_db()

            logger.info(
                f"Changed order for job {job_id} from {old_order} to {new_order}"
            )

            return {
                "success": True,
                "message": f"Job order updated successfully",
                "data": {
                    "job_id": job_id,
                    "old_order": old_order,
                    "new_order": queue_entry.position,
                    "queue_entry_id": queue_entry.id,
                },
            }

        except Exception as e:
            logger.error(f"Error changing order for job {job_id}: {str(e)}")
            return {"success": False, "error": f"Failed to change order: {str(e)}"}

    @classmethod
    def _recalculate_queue_positions(cls):
        """
        Recalculate positions for all pending jobs to ensure sequential ordering
        Jobs are ordered by position, then by created_at
        """
        try:
            pending_jobs = AIProcessingQueue.objects.filter(status="pending").order_by(
                "position", "created_at"
            )

            for index, entry in enumerate(pending_jobs, start=1):
                if entry.position != index:
                    entry.position = index
                    entry.save(update_fields=["position"])

            logger.info(
                f"Recalculated positions for {pending_jobs.count()} pending jobs"
            )

        except Exception as e:
            logger.error(f"Error recalculating queue positions: {str(e)}")
