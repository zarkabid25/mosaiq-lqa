# Taxonomy API — Backend Design

> **Status**: Approved, in implementation.
> **Spec source**: Frontend dev's "Taxonomy API — Backend Spec" (received 2026-05-25).
> **Workflow skills used**: brainstorming → django-drf-endpoint-design + django-layering → django-migration-safety → django-feature-review.

---

## 1. Goal

Replace the frontend's hardcoded mock-taxonomy data with a real, client-scoped, persistent taxonomy. The frontend Taxonomy tab lets users see, rename, add, and delete categories + subcategories per client. Every client starts with 6 system-default categories that the user can edit, delete, or reset.

## 2. Scope decisions (resolved during brainstorming)

| Question | Resolution |
|---|---|
| Relationship to existing hardcoded MQM taxonomy (7 cats / 24 subcats, used by AI prompts + 4 vendor dropdowns + scorecard) | **Independent / display-only.** New Taxonomy API is a separate concept. Does NOT touch AI prompts, vendor dropdowns, `AIProcessingResult.error_N_category`, scoring, or scorecard. Backend creates 6 model rows on seed; AI keeps using its hardcoded list. |
| Delete model (codebase strongly prefers SoftDeleteModel) | **Hard delete.** Matches the spec literally. CASCADE handles subcategories. Acceptable because no historical record references taxonomy rows — display-only. |
| Existing production clients | **Data migration backfill.** Ship 0002 as a data migration that seeds the 6 system categories for every existing non-deleted client. Idempotent. |

These three decisions drive the rest of the design.

## 3. App & URL layout

**New Django app**: `apps/taxonomy/`. Mirrors the shape of `apps/term_base/` / `apps/quality/` — small, self-contained, owns its models, views, urls, signals, services, tests.

Layout:
```
apps/taxonomy/
  __init__.py
  apps.py                       # AppConfig + ready() wires signals
  models.py                     # TaxonomyCategory, TaxonomySubcategory
  serializers.py                # 4 serializers (list, create, rename, subcategory)
  views.py                      # 5 APIView classes
  urls.py                       # 8 routes
  permissions.py                # IsClientMember (CustomerUser↔client; CustomUser staff↔any)
  signals.py                    # post_save on Client → seed
  services/
    __init__.py
    seeding_service.py          # TaxonomySeedingService (seed + reset)
  migrations/
    __init__.py
    0001_initial.py             # CREATE TABLE for both models
    0002_seed_existing_clients.py  # data migration (idempotent)
  admin.py                      # Django admin registration (small)
  tests/
    __init__.py
    test_endpoints.py
    test_seeding.py
    test_signal.py
    test_permissions.py
```

**Wire into `config/urls.py`**:
```python
path("api/clients/<int:client_id>/taxonomy/", include("apps.taxonomy.urls")),
```

Add `"apps.taxonomy"` to `INSTALLED_APPS` in `config/settings/base.py`.

## 4. Endpoints

All endpoints are authenticated (`DualUserJWTAuthentication`) and require `IsClientMember` (a `CustomerUser` can only access their own client; a `CustomUser` internal staff member can access any client).

| # | Method | URL | Body | Response | Notes |
|---|---|---|---|---|---|
| 1 | GET | `/api/clients/<client_id>/taxonomy/categories/` | — | `200` — list of categories with nested subcategories | Ordered system-first, then by `id` (insertion order) |
| 2 | POST | `/api/clients/<client_id>/taxonomy/categories/` | `{"name": str, "subcategories"?: [str]}` | `201` — created category in list shape | `origin=custom`. `subcategories` optional / empty. Atomic. |
| 3 | PATCH | `/api/clients/<client_id>/taxonomy/categories/<category_id>/` | `{"name": str}` | `200` — updated category in list shape | `origin` is read-only — system categories stay system after rename. |
| 4 | DELETE | `/api/clients/<client_id>/taxonomy/categories/<category_id>/` | — | `204` | CASCADE deletes subcategories. Allowed on system rows too. |
| 5 | POST | `/api/clients/<client_id>/taxonomy/categories/<category_id>/subcategories/` | `{"name": str}` | `201` — created subcategory | `origin=custom`. |
| 6 | PATCH | `/api/clients/<client_id>/taxonomy/categories/<category_id>/subcategories/<subcategory_id>/` | `{"name": str}` | `200` — updated subcategory | `origin` is read-only. |
| 7 | DELETE | `/api/clients/<client_id>/taxonomy/categories/<category_id>/subcategories/<subcategory_id>/` | — | `204` | |
| 8 | POST | `/api/clients/<client_id>/taxonomy/reset/` | — | `200` — full categories list (same shape as #1) | Wipes ALL taxonomy rows (system + custom) for the client and reseeds the 6 defaults. Atomic. |

**Error responses** follow the project's `StandardResponseMiddleware` envelope. 404 on missing IDs, 400 on validation, 403 on cross-client access.

**Validation rules**:
- `name` is required, trimmed, non-empty, max 255 chars.
- `subcategories` (on category create) is a list of strings; each is trimmed; empty strings rejected.
- **No uniqueness constraint** at v1. Matches existing patterns (term_base, quality don't enforce name uniqueness). FE can warn on duplicates client-side. Add a DB constraint later if it becomes a real problem.

**No `uuid` field** on these models. The spec uses integer `id` and there's no public deep-linking requirement for taxonomy rows. We can add `uuid` later without breaking the FE.

## 5. Models

```python
# apps/taxonomy/models.py
from django.db import models


class TaxonomyCategory(models.Model):
    SYSTEM = "system"
    CUSTOM = "custom"
    ORIGIN_CHOICES = [(SYSTEM, "System"), (CUSTOM, "Custom")]

    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="taxonomy_categories",
    )
    name = models.CharField(max_length=255)
    origin = models.CharField(max_length=8, choices=ORIGIN_CHOICES, default=CUSTOM)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taxonomy_categories"
        # "system" > "custom" lex; -origin DESC puts system first.
        ordering = ["-origin", "id"]
        indexes = [models.Index(fields=["client", "origin"])]

    def __str__(self):
        return f"{self.name} ({self.origin})"


class TaxonomySubcategory(models.Model):
    category = models.ForeignKey(
        TaxonomyCategory,
        on_delete=models.CASCADE,
        related_name="subcategories",
    )
    name = models.CharField(max_length=255)
    origin = models.CharField(
        max_length=8,
        choices=TaxonomyCategory.ORIGIN_CHOICES,
        default=TaxonomyCategory.CUSTOM,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "taxonomy_subcategories"
        ordering = ["-origin", "id"]
        indexes = [models.Index(fields=["category", "origin"])]

    def __str__(self):
        return f"{self.name} ({self.origin})"
```

Notes:
- Hard delete: no `SoftDeleteModel` mixin.
- No `uuid` (intentional — see §4).
- `db_index=True` on the (client, origin) composite via `Meta.indexes`. Supports the GET-list query and any future "system-only" filter.
- `(category, origin)` composite supports the subcategory GET nested under category (rarely used as a separate endpoint but useful for admin).

## 6. Service layer — `TaxonomySeedingService`

```python
# apps/taxonomy/services/seeding_service.py
from django.db import transaction
from apps.taxonomy.models import TaxonomyCategory, TaxonomySubcategory


DEFAULT_TAXONOMY: list[tuple[str, list[str]]] = [
    ("Accuracy", ["Mistranslation", "Omission", "Addition"]),
    ("Terminology", ["Inconsistent term", "Wrong term"]),
    ("Grammar", ["Syntax", "Agreement"]),
    ("Style", ["Register", "Awkward phrasing", "Tone"]),
    ("Locale conventions",
     ["Punctuation", "Date format", "Time format", "Number format"]),
    ("Formatting", ["Whitespace", "Tags / markup"]),
]


class TaxonomySeedingService:
    @classmethod
    @transaction.atomic
    def seed_for_client(cls, client) -> int:
        """Idempotent: if any system rows exist for this client, do nothing."""
        if TaxonomyCategory.objects.filter(
            client=client, origin=TaxonomyCategory.SYSTEM
        ).exists():
            return 0
        return cls._create_defaults(client)

    @classmethod
    @transaction.atomic
    def reset_for_client(cls, client) -> int:
        """Wipe ALL (system + custom) for the client, then reseed defaults."""
        TaxonomyCategory.objects.filter(client=client).delete()
        return cls._create_defaults(client)

    @staticmethod
    def _create_defaults(client) -> int:
        count = 0
        for cat_name, sub_names in DEFAULT_TAXONOMY:
            category = TaxonomyCategory.objects.create(
                client=client,
                name=cat_name,
                origin=TaxonomyCategory.SYSTEM,
            )
            count += 1
            TaxonomySubcategory.objects.bulk_create([
                TaxonomySubcategory(
                    category=category,
                    name=sub,
                    origin=TaxonomyCategory.SYSTEM,
                )
                for sub in sub_names
            ])
        return count
```

`reset_for_client` deliberately deletes **everything** (system AND custom) — that's what "reset to defaults" means in the spec.

## 7. Signal — auto-seed on Client creation

```python
# apps/taxonomy/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from apps.clients.models import Client
from apps.taxonomy.services.seeding_service import TaxonomySeedingService


@receiver(post_save, sender=Client)
def seed_taxonomy_on_client_create(sender, instance, created, **kwargs):
    if not created:
        return
    TaxonomySeedingService.seed_for_client(instance)
```

Wired in `apps/taxonomy/apps.py`:
```python
class TaxonomyConfig(AppConfig):
    name = "apps.taxonomy"

    def ready(self):
        from apps.taxonomy import signals  # noqa: F401
```

Note re: `Client.save()` and the known signal-storm bug (CLAUDE.md technical-debt #20): we use `created=True` filter, so we only fire on the **first** save of a new client. The Job-signals bug is about repeated saves on existing-but-soft-deleted rows — doesn't apply here.

## 8. Migrations

### 0001_initial — schema

Standard Django auto-generated migration: two `CREATE TABLE` statements + 2 indexes + 2 FKs. Pure additive. Safe on any size DB — no existing data, no locks of consequence, no `NOT NULL` backfill.

### 0002_seed_existing_clients — data migration

```python
# apps/taxonomy/migrations/0002_seed_existing_clients.py
from django.db import migrations


DEFAULT_TAXONOMY = [
    ("Accuracy", ["Mistranslation", "Omission", "Addition"]),
    ("Terminology", ["Inconsistent term", "Wrong term"]),
    ("Grammar", ["Syntax", "Agreement"]),
    ("Style", ["Register", "Awkward phrasing", "Tone"]),
    ("Locale conventions",
     ["Punctuation", "Date format", "Time format", "Number format"]),
    ("Formatting", ["Whitespace", "Tags / markup"]),
]


def seed_existing_clients(apps, schema_editor):
    Client = apps.get_model("clients", "Client")
    TaxonomyCategory = apps.get_model("taxonomy", "TaxonomyCategory")
    TaxonomySubcategory = apps.get_model("taxonomy", "TaxonomySubcategory")

    # Non-deleted clients only — if soft-deleted ones get restored, an admin can hit POST /reset/.
    for client in Client.objects.filter(is_deleted=False).iterator():
        if TaxonomyCategory.objects.filter(
            client=client, origin="system"
        ).exists():
            continue
        for cat_name, sub_names in DEFAULT_TAXONOMY:
            category = TaxonomyCategory.objects.create(
                client=client, name=cat_name, origin="system",
            )
            TaxonomySubcategory.objects.bulk_create([
                TaxonomySubcategory(category=category, name=s, origin="system")
                for s in sub_names
            ])


def unseed_existing_clients(apps, schema_editor):
    """Reverse: remove SYSTEM rows only — preserve any custom rows users created."""
    TaxonomyCategory = apps.get_model("taxonomy", "TaxonomyCategory")
    TaxonomyCategory.objects.filter(origin="system").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("taxonomy", "0001_initial"),
        ("clients", "__latest__"),
    ]
    operations = [
        migrations.RunPython(seed_existing_clients, reverse_code=unseed_existing_clients),
    ]
```

**Idempotency**: the `if exists: continue` check means re-running on a partially-seeded DB does nothing for already-seeded clients.

**Why iterate non-deleted only**: soft-deleted clients don't need a taxonomy. If one is restored later, admin can POST `/reset/`.

**Why duplicate `DEFAULT_TAXONOMY` here** (rather than import from `services/seeding_service.py`): Django migrations must be hermetic — importing app code couples the migration to the current shape of that code forever. Standard pattern.

**Migration safety class** (per django-migration-safety skill):
- Schema migration (0001) — **additive** (CREATE TABLE). No locks on existing tables. Safe.
- Data migration (0002) — **additive, idempotent, reversible**. Wall-clock at current prod scale: ~N clients × 6 inserts × 1 + 18 subcategory inserts ≈ ~24 INSERTs per client. At 100 clients → ~2,400 inserts, single transaction, sub-second. No lock concerns. If client count ever explodes (>10K), break into batches of 500.

## 9. Auth & permissions

`DualUserJWTAuthentication` (already the default for all client-scoped endpoints).

New permission class `apps/taxonomy/permissions.py:IsClientMember`:
- `CustomerUser`: `request.user.client_id == int(view.kwargs["client_id"])`
- `CustomUser` (internal staff): allowed for any `client_id`
- Otherwise: deny

Object-level checks are unnecessary because every URL is already scoped by `client_id` and view code filters by `client_id` before fetching the row — cross-tenant access is impossible.

## 10. Layering check (per django-layering skill)

| Layer | Where it lives | Allowed responsibilities |
|---|---|---|
| Models | `models.py` | Field definitions, indexes, `__str__` |
| Service | `services/seeding_service.py` | Seed + reset business logic. Transactional. Idempotency check. |
| Signals | `signals.py` | One handler — delegates to the service. No business logic in the handler itself. |
| Permissions | `permissions.py` | `IsClientMember` access check |
| Serializers | `serializers.py` | Validation (trim, non-empty), shape, write-side create logic for nested subcategories |
| Views | `views.py` | HTTP-only: fetch, delegate, return response envelope |
| URLs | `urls.py` | Routing only |

**Specifically prohibited**: ORM logic in views beyond `get_object_or_404` and `filter(client_id=...)`. Reset logic stays in the service. Seed logic stays in the service. Signal stays one line.

## 11. Test plan (per eng-test-strategy spirit)

| File | Test |
|---|---|
| `test_seeding.py` | seed_for_client creates 6 categories + 14 subcategories for new client |
| | seed_for_client is idempotent — second call creates 0 |
| | reset_for_client wipes custom rows too, then reseeds |
| `test_signal.py` | Client.objects.create() → 6 system categories created |
| | Client.save() on existing client → no new categories |
| `test_endpoints.py` | GET returns nested categories+subcategories for a seeded client |
| | POST create with subcategories array → 201, origin=custom |
| | POST create with no subcategories → 201, empty subcategories list |
| | PATCH category name → 200, origin unchanged |
| | DELETE category cascades subcategories |
| | POST subcategory → 201, origin=custom |
| | PATCH subcategory → 200 |
| | DELETE subcategory → 204 |
| | POST reset → 200, wipes custom, restores 6 system |
| | Empty name → 400 |
| | Subcategory with empty string → 400 |
| `test_permissions.py` | CustomerUser of client A → 403 on client B's taxonomy |
| | CustomUser internal staff → 200 on any client |
| | Unauthenticated → 401 |
| `test_migration.py` (or part of test_seeding) | Run 0002 twice → no duplicate system rows |

## 12. Out of scope (v1)

- Uniqueness constraints on `name` (per-client for category, per-category for subcategory) — defer until FE reports it as a real issue.
- `uuid` / `slug` fields — taxonomy is referenced by integer id only.
- Soft delete + audit trail.
- Per-subcategory order (FE can sort by id which is insertion order).
- Bulk import / export.
- Integration with AI prompts, vendor dropdowns, scorecard, scoring — the **explicit** scope decision from Q1.
- Customer-user-only restrictions (e.g. "only admins can rename system categories") — current spec says any authenticated client-member can.

## 13. Frontend contract

Matches the spec's response shapes exactly:

```json
GET /categories/  →  [
  {"id": 1, "name": "Accuracy", "origin": "system",
   "subcategories": [{"id": 10, "name": "Mistranslation", "origin": "system"}, ...]},
  ...
]

POST /categories/ {"name": "Regulatory", "subcategories": ["X", "Y"]}  →  201
  {"id": 7, "name": "Regulatory", "origin": "custom",
   "subcategories": [{"id": 30, "name": "X", "origin": "custom"},
                     {"id": 31, "name": "Y", "origin": "custom"}]}

PATCH /categories/<id>/ {"name": "..."}  →  200 (full category, same shape)
DELETE /categories/<id>/  →  204
POST /categories/<id>/subcategories/ {"name": "..."}  →  201 {"id": ..., "name": "...", "origin": "custom"}
PATCH /categories/<id>/subcategories/<sid>/ {"name": "..."}  →  200 (sub)
DELETE /categories/<id>/subcategories/<sid>/  →  204
POST /reset/  →  200 (full categories list)
```

The FE will swap `lib/mock-taxonomy.ts` → `services/taxonomyService.ts` and wire through React Query, matching the `qualityService.ts` pattern.

## 14. Implementation order

1. Create `apps/taxonomy/` skeleton (apps.py, __init__.py, INSTALLED_APPS wire).
2. Models + 0001_initial migration. Run locally; verify tables exist.
3. Service layer (`seeding_service.py`).
4. Signal + wire in apps.py:ready().
5. Permissions class.
6. Serializers.
7. Views.
8. URLs + config/urls.py wire.
9. 0002 data migration. Run locally with an existing client fixture; verify seeded.
10. Tests for all of the above.
11. Run `python manage.py check`, full test suite for the new app + clients-app tests (signal might affect their setup).
12. django-feature-review pass on the diff.
13. Open PR; hand to FE dev.

## 15. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Signal misfires during the data migration (creates an existing client during fixture loading) | Migration uses `apps.get_model` so it runs against historical Client class; signal lives in app code, **does** still fire if a real `Client.objects.create()` runs during migration. Mitigated by the idempotency check in `seed_for_client`. |
| ClientRegistrationAPIView wrapped in atomic txn that aborts; signal would have queued real work | No external side effects — pure DB writes inside the same txn. If the txn rolls back, the seed rows roll back too. Safe. |
| Adding to INSTALLED_APPS might affect prior-app migration runs if anything depends on alphabetical order | Append to the end of `INSTALLED_APPS`. No existing app depends on taxonomy. |
| Data migration runs against a 50K-client prod DB someday and times out | Today's prod scale makes this a non-issue (~100s of clients). If we cross 10K, break into batches; the `.iterator()` already streams rows so memory is fine. |
| Hard delete of a system category that the user later wants back | POST `/reset/` brings them all back, at the cost of wiping custom rows. Acceptable v1 behavior per spec. |
