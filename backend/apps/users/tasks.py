from celery import shared_task
from django.utils.crypto import get_random_string
from django.utils import timezone
from datetime import timedelta
from django.core.cache import cache
from django.conf import settings
from apps.users.services.email_service import EmailService
import logging

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def send_user_invitation_email(
    self, user_id, user_email, user_name, inviter_name, inviter_id, role
):
    """
    Celery task to send invitation email to a new user

    Args:
        user_id (int): ID of the invited user
        user_email (str): Email address of the invited user
        user_name (str): Display name of the invited user
        inviter_name (str): Name of the user who sent the invitation
        inviter_id (int): ID of the user who sent the invitation
        role (str): Role assigned to the user
    """
    try:
        # Generate invitation token
        token = get_random_string(64)
        expiry = timezone.now() + timedelta(days=7)

        # Store invitation token in cache with error handling
        cache_key = f"user_invitation_{token}"
        try:
            cache.set(
                cache_key,
                {
                    "user_id": user_id,
                    "email": user_email,
                    "expires_at": expiry.isoformat(),
                    "invited_by": inviter_id,
                },
                timeout=7 * 24 * 60 * 60,
            )  # 7 days
        except Exception as cache_error:
            logger.warning(f"Failed to store invitation token in cache: {cache_error}")
            # Continue without cache - the invitation can still work

        frontend_url = settings.FRONTEND_URL.rstrip("/")
        vendor_frontend_url = settings.VENDOR_FRONTEND_URL.rstrip("/")

        # Create invitation URL based on role
        if role in ("Project Manager", "project_manager", "Admin", "admin"):
            invitation_url = f"{frontend_url}/client-setup-password?token={token}"
        else:
            invitation_url = f"{vendor_frontend_url}/vendor/setup-password?token={token}"

        # Send email
        EmailService.send_invitation_email(
            user_email=user_email,
            user_name=user_name,
            inviter_name=inviter_name,
            invitation_url=invitation_url,
            expiry_date=expiry.strftime("%B %d, %Y"),
            role=role,
        )

        logger.info(f"Invitation email task completed successfully for user {user_id}")

    except Exception as exc:
        logger.error(f"Failed to send invitation email to user {user_id}: {str(exc)}")

        # Retry the task
        try:
            self.retry(countdown=60 * (2**self.request.retries))  # Exponential backoff
        except self.MaxRetriesExceededError:
            logger.error(f"Max retries exceeded for invitation email to user {user_id}")
            # You might want to notify admins or store in a failed emails table
            raise


@shared_task
def cleanup_expired_invitations():
    """
    Celery task to clean up expired invitation tokens
    This can be scheduled to run periodically
    """
    try:
        # Get all invitation keys from cache
        keys = cache.keys("user_invitation_*")
        cleaned_count = 0

        for key in keys:
            invitation_data = cache.get(key)
            if invitation_data:
                expiry_str = invitation_data.get("expires_at")
                if expiry_str:
                    expiry = timezone.datetime.fromisoformat(
                        expiry_str.replace("Z", "+00:00")
                    )
                    if timezone.now() > expiry:
                        cache.delete(key)
                        cleaned_count += 1

        logger.info(f"Cleaned up {cleaned_count} expired invitation tokens")

    except Exception as e:
        logger.error(f"Error cleaning up expired invitations: {str(e)}")
        raise
