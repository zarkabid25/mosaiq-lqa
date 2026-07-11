"""
Seed the ContentQuo system user.

This user owns every row created by the ContentQuo public API
(``Job.user``, ``FileUpload.created_by``, and the user side of the
``ClientProfile`` an admin pre-provisions for a ContentQuo tenant). One
owning user lets operators audit all ContentQuo activity with a single
filter: ``User(email='contentquo_system@aurix.local')`` — mirrors the
M-Editor system-user pattern (``apps/mqm_editor/migrations/0001``).

The password is ``'!'`` — Django's sentinel for an unusable password — so
the account can never log in.

Reversibility: the reverse deletes the user by email (mirrors M-Editor).
Runtime: instant (one ``get_or_create``). Idempotent — re-running is a
no-op when the user already exists. No snapshot required (data migration,
single row, fully reversible).
"""
from django.db import migrations


SYSTEM_USER_EMAIL = "contentquo_system@aurix.local"


def create_system_user(apps, schema_editor):
    CustomUser = apps.get_model("users", "CustomUser")
    CustomUser.objects.get_or_create(
        email=SYSTEM_USER_EMAIL,
        defaults={
            "display_name": "ContentQuo System",
            "role": "admin",
            "status": "active",
            "is_active": True,
            "is_staff": False,
            "password": "!",
        },
    )


def remove_system_user(apps, schema_editor):
    CustomUser = apps.get_model("users", "CustomUser")
    CustomUser.objects.filter(email=SYSTEM_USER_EMAIL).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("contentquo", "0001_initial"),
        ("users", "0003_customuser_uuid"),
    ]

    operations = [
        migrations.RunPython(create_system_user, reverse_code=remove_system_user),
    ]
