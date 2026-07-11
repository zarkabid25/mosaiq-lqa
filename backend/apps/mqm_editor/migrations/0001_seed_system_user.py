"""
Seed the M-Editor system user.

This is the user that owns every row created by the public M-Editor API
(Job.user, FileUpload.created_by, etc.). It is also used as the user side
of a ClientProfile when an admin pre-provisions an M-Editor tenant. Having
a single owning user lets operators audit M-Editor activity with one
filter: User(email='m_editor_system@aurix.local').

The password is set to '!' which is Django's sentinel for an unusable
password (see contrib.auth.models.AbstractBaseUser.set_unusable_password).
This user cannot log in, by construction.

Idempotent: re-running this migration is a no-op when the user already
exists.
"""

from django.db import migrations


SYSTEM_USER_EMAIL = "m_editor_system@aurix.local"


def create_system_user(apps, schema_editor):
    CustomUser = apps.get_model("users", "CustomUser")
    CustomUser.objects.get_or_create(
        email=SYSTEM_USER_EMAIL,
        defaults={
            "display_name": "M-Editor System",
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
        ("users", "0003_customuser_uuid"),
    ]

    operations = [
        migrations.RunPython(create_system_user, reverse_code=remove_system_user),
    ]
