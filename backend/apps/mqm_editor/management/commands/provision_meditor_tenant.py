"""
List or provision an M-Editor tenant (Client + Project tagged with the
external `tms_client_id` / `tms_project_id` strings that the M-Editor
public API uses to resolve incoming requests).

Always lists every existing tms_*-tagged Client and Project first so you
can confirm whether a tenant already exists before creating one.

Examples:

    # Just inspect what's already in the env (no writes)
    python manage.py provision_meditor_tenant --list

    # Idempotently ensure the Argos tenant exists; prints the IDs at the end
    python manage.py provision_meditor_tenant \\
        --tms-client-id argos_client_1 \\
        --tms-project-id argos_meditor_proj_1

    # Preview what would be created without writing anything
    python manage.py provision_meditor_tenant --dry-run
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.clients.models import Client, ClientProfile
from apps.projects.models import Project

User = get_user_model()

SYSTEM_USER_EMAIL = "m_editor_system@aurix.local"
DEFAULT_TMS_CLIENT_ID = "argos_client_1"
DEFAULT_TMS_PROJECT_ID = "argos_meditor_proj_1"
DEFAULT_CLIENT_NAME = "Argos M-Editor"
DEFAULT_PROJECT_NAME = "Argos M-Editor Project"


class Command(BaseCommand):
    help = (
        "Inspect or provision an M-Editor tenant. Prints the integer ids and "
        "the tms_client_id / tms_project_id strings the external client should "
        "use against the public /api/m-editor/* endpoints."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--tms-client-id",
            type=str,
            default=DEFAULT_TMS_CLIENT_ID,
            help=f"External TMS client id string. Default: {DEFAULT_TMS_CLIENT_ID}",
        )
        parser.add_argument(
            "--tms-project-id",
            type=str,
            default=DEFAULT_TMS_PROJECT_ID,
            help=f"External TMS project id string. Default: {DEFAULT_TMS_PROJECT_ID}",
        )
        parser.add_argument(
            "--client-name",
            type=str,
            default=DEFAULT_CLIENT_NAME,
            help=f"Client.name used only when creating. Default: {DEFAULT_CLIENT_NAME!r}",
        )
        parser.add_argument(
            "--project-name",
            type=str,
            default=DEFAULT_PROJECT_NAME,
            help=f"Project.project_name used only when creating. Default: {DEFAULT_PROJECT_NAME!r}",
        )
        parser.add_argument(
            "--list",
            action="store_true",
            help="List every tms_*-tagged Client and Project and exit (no writes).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be created without writing.",
        )

    def handle(self, *args, **opts):
        tms_client_id = opts["tms_client_id"]
        tms_project_id = opts["tms_project_id"]
        client_name = opts["client_name"]
        project_name = opts["project_name"]
        list_only = opts["list"]
        dry_run = opts["dry_run"]

        self._print_existing()

        if list_only:
            return

        try:
            sys_user = User.objects.get(email=SYSTEM_USER_EMAIL)
        except User.DoesNotExist as exc:
            raise CommandError(
                f"System user {SYSTEM_USER_EMAIL!r} is missing. The "
                "mqm_editor app's 0001_seed_system_user migration creates "
                "it — run `python manage.py migrate` first."
            ) from exc

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Target tenant"))
        self.stdout.write(f"  tms_client_id  = {tms_client_id!r}")
        self.stdout.write(f"  tms_project_id = {tms_project_id!r}")
        if dry_run:
            self.stdout.write(self.style.WARNING("  (dry run — no writes)"))

        existing_client = Client.objects.filter(tms_client_id=tms_client_id).first()
        existing_project = Project.objects.filter(tms_project_id=tms_project_id).first()

        if dry_run:
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING("Would do"))
            self.stdout.write(
                "  client : "
                + (
                    f"reuse id={existing_client.id} name={existing_client.name!r}"
                    if existing_client
                    else f"CREATE name={client_name!r} tms_client_id={tms_client_id!r}"
                )
            )
            self.stdout.write(
                "  project: "
                + (
                    f"reuse id={existing_project.id} name={existing_project.project_name!r}"
                    if existing_project
                    else f"CREATE name={project_name!r} tms_project_id={tms_project_id!r}"
                )
            )
            return

        with transaction.atomic():
            client, client_created = Client.objects.get_or_create(
                tms_client_id=tms_client_id,
                defaults={"name": client_name},
            )
            profile, _ = ClientProfile.objects.get_or_create(
                user=sys_user,
                client=client,
                defaults={"is_primary": True},
            )
            project, project_created = Project.objects.get_or_create(
                tms_project_id=tms_project_id,
                defaults={
                    "project_name": project_name,
                    "client": profile,
                    "user": sys_user,
                },
            )

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Result"))
        self.stdout.write(
            "  client : "
            + self.style.SUCCESS("CREATED" if client_created else "reused")
            + f"  id={client.id}  name={client.name!r}  tms_client_id={client.tms_client_id!r}"
        )
        self.stdout.write(
            "  project: "
            + self.style.SUCCESS("CREATED" if project_created else "reused")
            + f"  id={project.id}  name={project.project_name!r}  tms_project_id={project.tms_project_id!r}"
        )

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Share with the external caller"))
        self.stdout.write(f"  tms_client_id  = {client.tms_client_id}")
        self.stdout.write(f"  tms_project_id = {project.tms_project_id}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _print_existing(self) -> None:
        self.stdout.write(self.style.MIGRATE_HEADING("Existing M-Editor-tagged Clients"))
        clients = (
            Client.objects.filter(tms_client_id__isnull=False)
            .order_by("id")
            .values("id", "name", "tms_client_id", "is_deleted")
        )
        if not clients:
            self.stdout.write("  (none)")
        else:
            for row in clients:
                tag = " [deleted]" if row["is_deleted"] else ""
                self.stdout.write(
                    f"  id={row['id']:<6} tms_client_id={row['tms_client_id']!r:<28} "
                    f"name={row['name']!r}{tag}"
                )

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Existing M-Editor-tagged Projects"))
        projects = (
            Project.objects.filter(tms_project_id__isnull=False)
            .order_by("id")
            .values("id", "project_name", "tms_project_id", "is_deleted")
        )
        if not projects:
            self.stdout.write("  (none)")
        else:
            for row in projects:
                tag = " [deleted]" if row["is_deleted"] else ""
                self.stdout.write(
                    f"  id={row['id']:<6} tms_project_id={row['tms_project_id']!r:<28} "
                    f"name={row['project_name']!r}{tag}"
                )
