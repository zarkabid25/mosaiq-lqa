"""
Management command to register the daily model pricing update as a Celery Beat periodic task.

Usage:
    python manage.py setup_pricing_task
"""

from django.core.management.base import BaseCommand
from django_celery_beat.models import IntervalSchedule, PeriodicTask


class Command(BaseCommand):
    help = "Register the daily model pricing update periodic task"

    def handle(self, *args, **options):
        self.stdout.write("Setting up pricing update periodic task...")

        schedule, _ = IntervalSchedule.objects.get_or_create(
            every=1,
            period=IntervalSchedule.DAYS,
        )

        task, created = PeriodicTask.objects.get_or_create(
            name="Update AI Model Pricing",
            defaults={
                "task": "update_model_pricing",
                "interval": schedule,
                "enabled": True,
            },
        )

        if created:
            self.stdout.write(
                self.style.SUCCESS("Created periodic task: Update AI Model Pricing")
            )
        else:
            self.stdout.write("Periodic task already exists: Update AI Model Pricing")
