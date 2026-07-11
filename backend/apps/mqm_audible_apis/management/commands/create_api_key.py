from django.core.management.base import BaseCommand, CommandError

from apps.clients.models import Client
from apps.mqm_audible_apis.models import Scopes
from apps.mqm_audible_apis.services import issue_api_key


class Command(BaseCommand):
    help = (
        "Issue a new external API key. The plaintext secret is printed ONCE "
        "— capture it now, it is unrecoverable.\n\n"
        "Pick exactly ONE tenancy mode:\n"
        "  --wildcard                   Key sees ALL clients (incl. future).\n"
        "  --clients 1,2,3              Key sees only these clients (allow-list).\n"
        "  --client-id N                Legacy single-client mode.\n"
    )

    def add_arguments(self, parser):
        # Tenancy (mutually exclusive — enforced in handle())
        parser.add_argument(
            "--wildcard",
            action="store_true",
            help="Wildcard tenancy. Key sees every Client, including ones created after issuance.",
        )
        parser.add_argument(
            "--clients",
            type=str,
            default="",
            help="Comma-separated Client.id list (allow-list mode).",
        )
        parser.add_argument(
            "--client-id",
            type=int,
            default=None,
            help="LEGACY single-client mode. Prefer --clients or --wildcard for new keys.",
        )

        parser.add_argument(
            "--scopes",
            type=str,
            required=True,
            help=f"Comma-separated scopes. Allowed: {', '.join(Scopes.ALL)}.",
        )
        parser.add_argument("--rate", type=int, default=60, help="Requests per minute (default: 60).")
        parser.add_argument("--label", type=str, default="", help="Human-readable label for the key.")

    def handle(self, *args, **opts):
        # ── Tenancy resolution ────────────────────────────────────────
        wildcard = opts["wildcard"]
        clients_raw = opts["clients"].strip()
        single_client_id = opts["client_id"]

        modes_set = sum([bool(wildcard), bool(clients_raw), single_client_id is not None])
        if modes_set == 0:
            raise CommandError("Pick a tenancy mode: --wildcard, --clients, or --client-id.")
        if modes_set > 1:
            raise CommandError(
                "Tenancy modes are mutually exclusive. Pass only one of --wildcard, "
                "--clients, --client-id."
            )

        legacy_client = None
        allow_list_clients: list[Client] = []
        if single_client_id is not None:
            try:
                legacy_client = Client.objects.get(id=single_client_id)
            except Client.DoesNotExist:
                raise CommandError(f"Client with id={single_client_id} not found.")
        elif clients_raw:
            try:
                ids = [int(s.strip()) for s in clients_raw.split(",") if s.strip()]
            except ValueError:
                raise CommandError("--clients must be a comma-separated list of integers.")
            if not ids:
                raise CommandError("--clients was empty.")
            found = list(Client.objects.filter(id__in=ids))
            missing = sorted(set(ids) - {c.id for c in found})
            if missing:
                raise CommandError(f"These Client.ids do not exist: {missing}")
            allow_list_clients = found

        # ── Scopes ────────────────────────────────────────────────────
        scopes = [s.strip() for s in opts["scopes"].split(",") if s.strip()]
        unknown = [s for s in scopes if s not in Scopes.ALL]
        if unknown:
            raise CommandError(
                f"Unknown scopes: {', '.join(unknown)}. Allowed: {', '.join(Scopes.ALL)}."
            )
        if not scopes:
            raise CommandError("At least one scope is required.")

        # ── Issue ─────────────────────────────────────────────────────
        creds = issue_api_key(
            client=legacy_client,
            clients=allow_list_clients,
            is_wildcard=wildcard,
            scopes=scopes,
            rate_limit_per_minute=opts["rate"],
            label=opts["label"],
        )

        if wildcard:
            tenancy_desc = "WILDCARD (all clients including future)"
        elif legacy_client:
            tenancy_desc = f"legacy single-client: {legacy_client.id} ({legacy_client.name})"
        else:
            names = ", ".join(f"{c.id}:{c.name}" for c in allow_list_clients)
            tenancy_desc = f"allow-list: {names}"

        self.stdout.write(self.style.SUCCESS(
            "API key issued. SAVE THE SECRET — it will NOT be shown again."
        ))
        self.stdout.write("")
        self.stdout.write(f"  key_id:     {creds.key_id}")
        self.stdout.write(f"  secret:     {creds.secret}")
        self.stdout.write(f"  tenancy:    {tenancy_desc}")
        self.stdout.write(f"  scopes:     {', '.join(creds.scopes)}")
        self.stdout.write(f"  rate_limit: {creds.rate_limit_per_minute}/min")
        self.stdout.write(f"  label:      {creds.label or '(none)'}")
        self.stdout.write("")
        self.stdout.write(self.style.WARNING(
            "Hand to the consumer over a SECURE channel (1Password / Bitwarden Send / "
            "encrypted comms). NOT Slack, NOT email, NOT git."
        ))
        self.stdout.write("")
        self.stdout.write("Consumer should set these env vars on their side:")
        self.stdout.write(f"  MQM_AUDIBLE_API_KEY_ID={creds.key_id}")
        self.stdout.write(f"  MQM_AUDIBLE_API_SECRET={creds.secret}")
        self.stdout.write("")
        self.stdout.write(
            "The `secret` is standard-base64-encoded random bytes; decode with "
            "`base64.b64decode()` (Python) or `Buffer.from(s, 'base64')` (Node) to "
            "get the raw master key bytes used for HKDF."
        )
        self.stdout.write("")
