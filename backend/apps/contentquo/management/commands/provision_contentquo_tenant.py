"""
List or provision a ContentQuo tenant, and optionally issue the API
credential (key + secret) ContentQuo uses against the public
``/api/contentquo/*`` endpoints.

A ContentQuo tenant is a ``Client`` + ``Project`` tagged with
``tms_source="content_quo"`` and the external ``tms_client_id`` /
``tms_project_id`` strings (that scoping is how
``ContentQuoService.resolve_tenant`` finds them — it MUST be
``content_quo`` or the public API returns ``UNKNOWN_TMS_*``). The command
also ensures the client has at least one ``QualityFramework`` (required by
``/review/start/``), all attributed to the seeded ContentQuo system user.

Idempotent for the tenant (get_or_create). ``--issue-token`` mints a NEW
credential every run and prints the secret exactly once.

Examples:

    # Inspect what already exists (no writes)
    python manage.py provision_contentquo_tenant --list

    # Ensure the tenant exists AND issue a credential to hand to ContentQuo
    python manage.py provision_contentquo_tenant \\
        --tms-client-id skyscanner_client \\
        --tms-project-id skyscanner_proj \\
        --client-name "Skyscanner" \\
        --issue-token

    # Preview without writing
    python manage.py provision_contentquo_tenant --tms-client-id x --tms-project-id y --dry-run
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.clients.models import Client, ClientProfile
from apps.contentquo.services import SYSTEM_USER_EMAIL
from apps.projects.models import Project
from apps.quality.models import QualityFramework

User = get_user_model()

TMS_SOURCE = "content_quo"
DEFAULT_TMS_CLIENT_ID = "contentquo_client_1"
DEFAULT_TMS_PROJECT_ID = "contentquo_project_1"
DEFAULT_CLIENT_NAME = "ContentQuo Client"
DEFAULT_PROJECT_NAME = "ContentQuo Project"
DEFAULT_QF_NAME = "ContentQuo Default QF"


class Command(BaseCommand):
    help = (
        "Inspect or provision a ContentQuo tenant (Client + Project tagged "
        "tms_source=content_quo + a QualityFramework), and optionally issue the "
        "contentquo:read/write API credential to hand to ContentQuo."
    )

    def add_arguments(self, parser):
        parser.add_argument("--tms-client-id", default=DEFAULT_TMS_CLIENT_ID,
                            help=f"External TMS client id. Default: {DEFAULT_TMS_CLIENT_ID}")
        parser.add_argument("--tms-project-id", default=DEFAULT_TMS_PROJECT_ID,
                            help=f"External TMS project id. Default: {DEFAULT_TMS_PROJECT_ID}")
        parser.add_argument("--client-name", default=DEFAULT_CLIENT_NAME,
                            help="Client.name used only when creating.")
        parser.add_argument("--project-name", default=DEFAULT_PROJECT_NAME,
                            help="Project.project_name used only when creating.")
        parser.add_argument("--quality-framework-name", default=DEFAULT_QF_NAME,
                            help="Name for the default QualityFramework, created only if the client has none.")
        parser.add_argument("--pass-threshold", type=int, default=85,
                            help="pass_threshold for the default QualityFramework. Default: 85")
        parser.add_argument("--issue-token", action="store_true",
                            help="Also mint a NEW contentquo:read/write credential and print key+secret once.")
        parser.add_argument("--token-label", default="",
                            help="Label for the issued credential. Default: 'ContentQuo (<client-name>)'.")
        parser.add_argument("--list", action="store_true",
                            help="List existing ContentQuo-tagged tenants and exit (no writes).")
        parser.add_argument("--dry-run", action="store_true",
                            help="Show what would be created without writing.")

    def handle(self, *args, **opts):
        tms_client_id = opts["tms_client_id"]
        tms_project_id = opts["tms_project_id"]
        client_name = opts["client_name"]
        project_name = opts["project_name"]
        qf_name = opts["quality_framework_name"]
        pass_threshold = opts["pass_threshold"]
        issue_token = opts["issue_token"]
        token_label = opts["token_label"] or f"ContentQuo ({client_name})"
        dry_run = opts["dry_run"]

        self._print_existing()

        if opts["list"]:
            return

        try:
            sys_user = User.objects.get(email=SYSTEM_USER_EMAIL)
        except User.DoesNotExist as exc:
            raise CommandError(
                f"System user {SYSTEM_USER_EMAIL!r} is missing. The contentquo "
                "app's seed migration creates it — run `python manage.py migrate` first."
            ) from exc

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Target ContentQuo tenant"))
        self.stdout.write(f"  tms_client_id  = {tms_client_id!r}")
        self.stdout.write(f"  tms_project_id = {tms_project_id!r}")
        self.stdout.write(f"  tms_source     = {TMS_SOURCE!r}")

        if dry_run:
            existing_c = Client.objects.filter(tms_client_id=tms_client_id, tms_source=TMS_SOURCE).first()
            existing_p = Project.objects.filter(tms_project_id=tms_project_id, tms_source=TMS_SOURCE).first()
            self.stdout.write("")
            self.stdout.write(self.style.WARNING("  (dry run — no writes)"))
            self.stdout.write(self.style.MIGRATE_HEADING("Would do"))
            self.stdout.write("  client : " + (f"reuse id={existing_c.id}" if existing_c
                              else f"CREATE name={client_name!r} tms_client_id={tms_client_id!r}"))
            self.stdout.write("  project: " + (f"reuse id={existing_p.id}" if existing_p
                              else f"CREATE name={project_name!r} tms_project_id={tms_project_id!r}"))
            if existing_c:
                has_qf = QualityFramework.objects.filter(client=existing_c).exists()
                self.stdout.write("  quality framework: " + ("reuse existing" if has_qf
                                  else f"CREATE {qf_name!r}"))
            else:
                self.stdout.write(f"  quality framework: CREATE {qf_name!r}")
            if issue_token:
                self.stdout.write(f"  credential: WOULD ISSUE contentquo:read+write (label {token_label!r})")
            return

        with transaction.atomic():
            client, c_created = Client.objects.get_or_create(
                tms_client_id=tms_client_id, tms_source=TMS_SOURCE,
                defaults={"name": client_name},
            )
            profile, _ = ClientProfile.objects.get_or_create(
                user=sys_user, client=client, defaults={"is_primary": True},
            )
            project, p_created = Project.objects.get_or_create(
                tms_project_id=tms_project_id, tms_source=TMS_SOURCE,
                defaults={"project_name": project_name, "client": profile, "user": sys_user},
            )
            qf = QualityFramework.objects.filter(client=client).order_by("-is_default", "id").first()
            qf_created = False
            if qf is None:
                qf = QualityFramework.objects.create(
                    client=client, name=qf_name, is_default=True, pass_threshold=pass_threshold,
                )
                qf_created = True

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Result"))
        self.stdout.write("  client : " + self.style.SUCCESS("CREATED" if c_created else "reused")
                          + f"  id={client.id}  name={client.name!r}  tms_client_id={client.tms_client_id!r}")
        self.stdout.write("  project: " + self.style.SUCCESS("CREATED" if p_created else "reused")
                          + f"  id={project.id}  name={project.project_name!r}  tms_project_id={project.tms_project_id!r}")
        self.stdout.write("  qualfw : " + self.style.SUCCESS("CREATED" if qf_created else "reused")
                          + f"  id={qf.id}  name={qf.name!r}  is_default={qf.is_default}")

        creds = None
        if issue_token:
            from apps.mqm_audible_apis.models import Scopes
            from apps.mqm_audible_apis.services import issue_api_key
            creds = issue_api_key(
                is_wildcard=True,
                scopes=[Scopes.CONTENTQUO_READ, Scopes.CONTENTQUO_WRITE],
                label=token_label,
                created_by=sys_user,
            )

        # ---- Handoff block ----
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Share with ContentQuo"))
        self.stdout.write(f"  tms_client_id      = {client.tms_client_id}")
        self.stdout.write(f"  tms_project_id     = {project.tms_project_id}")
        self.stdout.write(f"  quality_framework_id = {qf.id}   (optional; default applies if omitted)")
        if creds is not None:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING("  >>> SAVE THESE NOW — the secret is shown ONCE and cannot be retrieved <<<"))
            self.stdout.write(self.style.SUCCESS(f"  key    = {creds.key_id}"))
            self.stdout.write(self.style.SUCCESS(f"  secret = {creds.secret}"))
            self.stdout.write("  scopes = contentquo:read, contentquo:write")
            self.stdout.write("  Send key + secret over a secrets channel (1Password/one-time link), not plaintext chat/email.")
        else:
            self.stdout.write("")
            self.stdout.write("  (no credential issued — re-run with --issue-token, or use the Access Token UI)")

    # ------------------------------------------------------------------
    def _print_existing(self) -> None:
        self.stdout.write(self.style.MIGRATE_HEADING("Existing ContentQuo-tagged Clients"))
        rows = (Client.objects.filter(tms_source=TMS_SOURCE).order_by("id")
                .values("id", "name", "tms_client_id", "is_deleted"))
        if not rows:
            self.stdout.write("  (none)")
        for r in rows:
            tag = " [deleted]" if r["is_deleted"] else ""
            self.stdout.write(f"  id={r['id']:<6} tms_client_id={r['tms_client_id']!r:<28} name={r['name']!r}{tag}")

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Existing ContentQuo-tagged Projects"))
        rows = (Project.objects.filter(tms_source=TMS_SOURCE).order_by("id")
                .values("id", "project_name", "tms_project_id", "is_deleted"))
        if not rows:
            self.stdout.write("  (none)")
        for r in rows:
            tag = " [deleted]" if r["is_deleted"] else ""
            self.stdout.write(f"  id={r['id']:<6} tms_project_id={r['tms_project_id']!r:<28} name={r['project_name']!r}{tag}")
