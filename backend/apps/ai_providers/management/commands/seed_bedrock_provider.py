"""
Idempotent one-shot: ensure an AIProvider(provider="bedrock") row exists
with the AWS Bedrock bearer token stored Fernet-encrypted.

Bedrock stores its credential the same way every other provider does:
encrypted in AIProvider.encrypted_api_key, decrypted at task runtime via
the .api_key property.

Sources for the token (in priority order):
  1. --bearer-token CLI argument
  2. AWS_BEARER_TOKEN_BEDROCK environment variable (used for first-deploy
     bootstrap; safe to unset afterwards)

If neither is set, the row is still created (or left alone if it exists)
but with encrypted_api_key=NULL — the calling code will then raise the
same "no API key supplied for provider 'bedrock'" error as it would for
the other providers.
"""

import os

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.ai_providers.models import AIProvider, AIProviderChoices


class Command(BaseCommand):
    help = "Ensure an AIProvider row exists for AWS Bedrock, with bearer token encrypted at rest."

    def add_arguments(self, parser):
        parser.add_argument(
            "--bearer-token",
            dest="bearer_token",
            default=None,
            help=(
                "Bedrock long-term bearer token. If omitted, the command "
                "reads AWS_BEARER_TOKEN_BEDROCK from the environment."
            ),
        )

    def handle(self, *args, **options):
        cli_token = options.get("bearer_token") or None
        env_token = (
            getattr(settings, "AWS_BEARER_TOKEN_BEDROCK", "")
            or os.environ.get("AWS_BEARER_TOKEN_BEDROCK", "")
            or None
        )

        obj, created = AIProvider.objects.get_or_create(
            provider=AIProviderChoices.BEDROCK,
            defaults={
                "api_base_url": "",
                "is_exceeded": False,
            },
        )

        # Token-write policy:
        #   1. --bearer-token always wins (explicit operator action).
        #   2. AWS_BEARER_TOKEN_BEDROCK env is bootstrap-only — it writes
        #      ONLY when the row currently has no token (created OR existing
        #      with NULL encrypted_api_key). This prevents env drift from
        #      silently overwriting whatever's already in the DB.
        token_to_write = cli_token
        if token_to_write is None and not obj.encrypted_api_key and env_token:
            token_to_write = env_token

        if token_to_write:
            obj.set_api_key(token_to_write)
            obj.save(update_fields=["encrypted_api_key"])
            status = "Created" if created else "Updated"
            self.stdout.write(
                self.style.SUCCESS(
                    f"{status} AIProvider row for Bedrock (id={obj.id}) "
                    f"with encrypted bearer token ({len(token_to_write)} chars)."
                )
            )
        else:
            if created:
                self.stdout.write(
                    self.style.WARNING(
                        f"Created AIProvider row for Bedrock (id={obj.id}) but "
                        f"NO bearer token was supplied. Set one via --bearer-token "
                        f"or AWS_BEARER_TOKEN_BEDROCK env, then re-run this command."
                    )
                )
            else:
                self.stdout.write(
                    f"AIProvider row for Bedrock already exists (id={obj.id}); "
                    f"no token supplied this run, leaving existing one in place."
                )
