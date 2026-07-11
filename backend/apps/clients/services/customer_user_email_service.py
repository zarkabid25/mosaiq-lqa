import logging

from django.conf import settings
from django.utils import timezone
from datetime import timedelta

from apps.common.email_utils import send_branded_email

logger = logging.getLogger(__name__)


class CustomerUserEmailService:
    """Service for sending customer user invitation emails"""

    @staticmethod
    def send_invitation_email(
        customer_user, invitation_url, inviter_name="System Administrator"
    ):
        """
        Send invitation email to customer user

        Args:
            customer_user: CustomerUser instance
            invitation_url: Full URL for password setup
            inviter_name: Name of the person sending the invitation
        """
        try:
            user_name = customer_user.get_name() or customer_user.email
            client_name = customer_user.client.name
            expiry_date = (
                customer_user.invitation_expires_at
                or timezone.now() + timedelta(days=7)
            ).strftime("%B %d, %Y")

            subject = f"Welcome to {client_name} - Set Your Password"

            context = {
                "user_name": user_name,
                "intro_text": f"You have been invited to join {client_name} on MosAIQ LQA by {inviter_name}. Please set your password to complete your account setup.",
                "info_title": "Invitation Details",
                "info_rows": [
                    ("Organization", client_name),
                    ("Invited By", inviter_name),
                    ("Expires On", expiry_date),
                ],
                "cta_url": invitation_url,
                "cta_text": "Set Your Password",
                "cta_subtext": "Click the button above to set your password and activate your account.",
            }

            send_branded_email(
                subject=subject,
                context=context,
                recipient_list=[customer_user.email],
                fail_silently=False,
            )

            # Update invitation sent timestamp
            customer_user.invitation_sent_at = timezone.now()
            customer_user.save(update_fields=["invitation_sent_at"])

            return True

        except Exception:
            raise

    @staticmethod
    def send_welcome_email(customer_user):
        """
        Send welcome email after password setup

        Args:
            customer_user: CustomerUser instance
        """
        try:
            user_name = customer_user.get_name() or customer_user.email
            client_name = customer_user.client.name
            login_url = "https://mosaiq-lqa.argosmultilingual.com/login"

            subject = f"Welcome to {client_name} - Account Activated"

            context = {
                "user_name": user_name,
                "intro_text": f"Welcome to {client_name}! Your account has been successfully activated. You can now log in using your email and password.",
                "info_title": "Account Details",
                "info_rows": [
                    ("Organization", client_name),
                    ("Email", customer_user.email),
                ],
                "cta_url": login_url,
                "cta_text": "Log In to MosAIQ LQA",
                "cta_subtext": "Click the button above to access your account.",
            }

            send_branded_email(
                subject=subject,
                context=context,
                recipient_list=[customer_user.email],
                fail_silently=True,
            )

            return True

        except Exception as e:
            logger.error(
                f"Failed to send welcome email to {customer_user.email}: {str(e)}"
            )
            return False
