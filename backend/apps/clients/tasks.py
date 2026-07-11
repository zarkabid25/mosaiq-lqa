import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def send_customer_invitation_email(
    self, customer_user_id, invitation_url, inviter_name="System Administrator"
):
    """Send customer user invitation email via Celery worker."""
    from apps.clients.models import CustomerUser
    from apps.clients.services.customer_user_email_service import (
        CustomerUserEmailService,
    )

    try:
        customer_user = CustomerUser.objects.select_related("client").get(
            id=customer_user_id
        )
        CustomerUserEmailService.send_invitation_email(
            customer_user=customer_user,
            invitation_url=invitation_url,
            inviter_name=inviter_name,
        )
        logger.info(
            f"Customer invitation email sent to {customer_user.email}"
        )
    except Exception as exc:
        logger.error(
            f"Failed to send customer invitation email for user {customer_user_id}: {exc}"
        )
        try:
            self.retry(countdown=60 * (2 ** self.request.retries))
        except self.MaxRetriesExceededError:
            logger.error(
                f"Max retries exceeded for customer invitation email to user {customer_user_id}"
            )


@shared_task(bind=True, max_retries=3)
def send_customer_welcome_email(self, customer_user_id):
    """Send customer user welcome email via Celery worker."""
    from apps.clients.models import CustomerUser
    from apps.clients.services.customer_user_email_service import (
        CustomerUserEmailService,
    )

    try:
        customer_user = CustomerUser.objects.select_related("client").get(
            id=customer_user_id
        )
        CustomerUserEmailService.send_welcome_email(customer_user)
        logger.info(f"Customer welcome email sent to {customer_user.email}")
    except Exception as exc:
        logger.error(
            f"Failed to send customer welcome email for user {customer_user_id}: {exc}"
        )
        try:
            self.retry(countdown=60 * (2 ** self.request.retries))
        except self.MaxRetriesExceededError:
            logger.error(
                f"Max retries exceeded for customer welcome email to user {customer_user_id}"
            )
