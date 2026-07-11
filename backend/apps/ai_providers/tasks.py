"""
Celery tasks for AI provider management.
"""

import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(
    name="update_model_pricing",
    queue="default",
    bind=True,
    max_retries=2,
    default_retry_delay=300,
)
def update_model_pricing_task(self):
    """
    Fetch latest model pricing from LiteLLM and update the database.

    Runs daily via Celery Beat. Falls back to seed data if fetch fails.
    Retries up to 2 times with 5-minute delay on failure.
    """
    from apps.ai_providers.services.pricing_service import PricingService

    try:
        logger.info("Starting model pricing update...")
        stats = PricingService.fetch_and_update_pricing()

        if stats["errors"]:
            logger.warning(
                "Pricing update completed with errors: %s", stats["errors"]
            )

        logger.info(
            "Pricing update finished: created=%d, updated=%d, skipped=%d, errors=%d",
            stats["created"],
            stats["updated"],
            stats["skipped"],
            len(stats["errors"]),
        )
        return stats

    except Exception as exc:
        logger.exception("Pricing update task failed: %s", exc)
        raise self.retry(exc=exc)
