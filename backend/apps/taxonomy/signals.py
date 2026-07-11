from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.clients.models import Client
from apps.taxonomy.services.seeding_service import TaxonomySeedingService


@receiver(post_save, sender=Client)
def seed_taxonomy_on_client_create(sender, instance, created, **kwargs):
    if not created:
        return
    TaxonomySeedingService.seed_for_client(instance)
