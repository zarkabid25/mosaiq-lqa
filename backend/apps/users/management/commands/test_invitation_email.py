from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from apps.users.tasks import send_user_invitation_email, cleanup_expired_invitations

User = get_user_model()


class Command(BaseCommand):
    help = "Test user invitation email functionality"

    def add_arguments(self, parser):
        parser.add_argument(
            "--user-id", type=int, help="User ID to send invitation email to"
        )
        parser.add_argument(
            "--cleanup", action="store_true", help="Run cleanup of expired invitations"
        )

    def handle(self, *args, **options):
        if options["cleanup"]:
            self.stdout.write("Running cleanup of expired invitations...")
            result = cleanup_expired_invitations.delay()
            self.stdout.write(
                self.style.SUCCESS(f"Cleanup task queued with ID: {result.id}")
            )
            return

        user_id = options["user_id"]
        if not user_id:
            self.stdout.write(
                self.style.ERROR("Please provide a user ID with --user-id")
            )
            return

        try:
            user = User.objects.get(id=user_id)
            self.stdout.write(f"Found user: {user.email}")

            # Test the invitation email task
            result = send_user_invitation_email.delay(
                user_id=user.id,
                user_email=user.email,
                user_name=user.display_name or user.email,
                inviter_name="Test Inviter",
                inviter_id=1,
                role=user.get_role_display(),
            )

            self.stdout.write(
                self.style.SUCCESS(f"Invitation email task queued with ID: {result.id}")
            )

        except User.DoesNotExist:
            self.stdout.write(
                self.style.ERROR(f"User with ID {user_id} does not exist")
            )
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error: {str(e)}"))
