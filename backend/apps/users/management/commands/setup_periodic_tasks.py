from django.core.management.base import BaseCommand
from django_celery_beat.models import PeriodicTask, IntervalSchedule
from apps.users.tasks import cleanup_expired_invitations


class Command(BaseCommand):
    help = "Set up periodic tasks for user invitation system"

    def handle(self, *args, **options):
        self.stdout.write("Setting up periodic tasks...")

        # Create interval schedule for daily cleanup
        schedule, created = IntervalSchedule.objects.get_or_create(
            every=1,
            period=IntervalSchedule.DAYS,
        )

        if created:
            self.stdout.write("Created daily interval schedule")
        else:
            self.stdout.write("Daily interval schedule already exists")

        # Create periodic task for cleaning up expired invitations
        task, created = PeriodicTask.objects.get_or_create(
            name="Cleanup Expired Invitations",
            defaults={
                "task": "apps.users.tasks.cleanup_expired_invitations",
                "interval": schedule,
                "enabled": True,
            },
        )

        if created:
            self.stdout.write(
                self.style.SUCCESS("Created periodic task: Cleanup Expired Invitations")
            )
        else:
            self.stdout.write(
                "Periodic task already exists: Cleanup Expired Invitations"
            )

        self.stdout.write(
            self.style.SUCCESS("Periodic tasks setup completed successfully!")
        )
