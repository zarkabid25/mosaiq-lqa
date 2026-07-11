from django.contrib.auth import get_user_model
import logging

User = get_user_model()
logger = logging.getLogger(__name__)


class UserInvitationService:
    """Service class for handling user invitation operations"""

    @staticmethod
    def create_invited_user(name, email, role, requester=None):
        """
        Create a new user for invitation

        Args:
            name (str): Display name of the user
            email (str): Email address of the user
            role (str): Role to assign to the user
            requester (User): User who is sending the invitation

        Returns:
            User: Created user object
        """
        try:
            # Create user without password (they'll set it via invitation)
            user = User.objects.create_user(
                email=email, password=None, display_name=name, role=role,
                is_active=True, status="invited",
            )

            # Set a temporary unusable password
            user.set_unusable_password()
            user.save()

            logger.info(f"Created invited user: {user.email} with role: {user.role}")
            return user

        except Exception as e:
            logger.error(f"Failed to create invited user {email}: {str(e)}")
            raise e

    @staticmethod
    def send_invitation_email_async(user, requester):
        """
        Send invitation email asynchronously using Celery

        Args:
            user (User): The invited user
            requester (User): User who sent the invitation
        """
        try:
            # Import here to avoid circular import
            from apps.users.tasks import send_user_invitation_email

            # Prepare data for the Celery task
            user_name = user.display_name or user.email
            inviter_name = (
                requester.display_name or requester.email if requester else "System"
            )
            inviter_id = requester.id if requester else None

            # Queue the email task
            send_user_invitation_email.delay(
                user_id=user.id,
                user_email=user.email,
                user_name=user_name,
                inviter_name=inviter_name,
                inviter_id=inviter_id,
                role=user.get_role_display(),
            )

            logger.info(f"Queued invitation email for user: {user.email}")

        except Exception as e:
            logger.error(
                f"Failed to queue invitation email for user {user.email}: {str(e)}"
            )
            # Don't raise the exception to avoid failing the user creation
            # The email can be sent later or handled by admin
