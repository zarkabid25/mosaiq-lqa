import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def send_password_reset_email(self, user_name, reset_url, recipient_email):
    """Send branded password reset email via Celery worker."""
    from apps.common.email_utils import send_branded_email

    try:
        subject = "Reset your MosAIQ password"

        context = {
            "user_name": user_name,
            "intro_text": "We received a request to reset your password. Click the button below to choose a new password.",
            "cta_url": reset_url,
            "cta_text": "Reset Password",
            "cta_subtext": "If you did not request a password reset, you can safely ignore this email.",
        }

        send_branded_email(
            subject=subject,
            context=context,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        logger.info(f"Password reset email sent to {recipient_email}")
    except Exception as exc:
        logger.error(f"Failed to send password reset email to {recipient_email}: {exc}")
        try:
            self.retry(countdown=60 * (2 ** self.request.retries))
        except self.MaxRetriesExceededError:
            logger.error(f"Max retries exceeded for password reset email to {recipient_email}")
