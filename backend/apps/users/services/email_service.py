import logging

from apps.common.email_utils import send_branded_email

logger = logging.getLogger(__name__)


class EmailService:
    """Service class for handling email operations"""

    @staticmethod
    def send_invitation_email(
        user_email, user_name, inviter_name, invitation_url, expiry_date, role
    ):
        """
        Send invitation email to a new user

        Args:
            user_email (str): Email address of the invited user
            user_name (str): Display name of the invited user
            inviter_name (str): Name of the user who sent the invitation
            invitation_url (str): URL for setting password
            expiry_date (str): Expiry date of the invitation
            role (str): Role assigned to the user
        """
        try:
            subject = "Welcome to MosAIQ LQA - Set Your Password"

            context = {
                "user_name": user_name,
                "intro_text": f"You have been invited to join MosAIQ LQA as a {role} by {inviter_name}. Please set your password to complete your account setup.",
                "info_title": "Invitation Details",
                "info_rows": [
                    ("Role", role),
                    ("Invited By", inviter_name),
                    ("Expires On", expiry_date),
                ],
                "cta_url": invitation_url,
                "cta_text": "Set Your Password",
                "cta_subtext": "Click the button above to set your password and activate your account.",
                "note_text": "If you have any questions, please contact your administrator.",
            }

            send_branded_email(
                subject=subject,
                context=context,
                recipient_list=[user_email],
                fail_silently=True,
            )

            logger.info(f"Invitation email sent successfully to {user_email}")

        except Exception as e:
            logger.error(f"Failed to send invitation email to {user_email}: {str(e)}")
            raise e
