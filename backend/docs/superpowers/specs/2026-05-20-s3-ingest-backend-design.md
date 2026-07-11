# S3 bucket upload — backend design spec

> **Date**: 2026-05-20
> **Companion docs**: `backend/docs/s3-upload-design.md` (problem framing),
> `backend/docs/s3-upload-implementation.md` (operational guide).
> **Scope**: this PR delivers Full v1 of the backend. FE wiring lands in a
> separate PR; staging/prod cutover is gated on SRE provisioning AWS
> credentials and is out of scope of code.

---

## 1. Why this spec exists

The implementation doc captures *what to build* operationally. This spec
captures the *technical decisions* that the doc papered over, so the
implementation plan that follows is unambiguous.

Specifically it pins down:

- the new `S3Import` side table (not new columns on `FileUpload`)
- the view-pre-creates-stub-rows handoff to Celery
- where business logic lives (services), what views do (HTTP only)
- the error-mapping table that's a single source of truth
- the LocalStack `docker-compose` addition that the implementation doc's
  stub missed (fixtures volume)

---

## 2. Architecture overview

A new Django app `apps/s3_ingest/` exposes two project-scoped endpoints
(`list`, `import`) plus a polling status endpoint. They read from
customer S3 buckets through boto3. The credential chain is
environment-driven — LocalStack locally, IAM access keys on staging,
instance role on prod — so application code never branches on
environment. The only env-specific knob is `AWS_S3_ENDPOINT_URL`
(LocalStack-only).

Imported objects flow through the existing `FileParserServiceV2` so they
materialize as ordinary `FileUpload` rows under a `FileUploadGroup`,
indistinguishable downstream from drag-and-drop uploads.

A side table `S3Import` (one-to-one with `FileUpload`) records
`(project, bucket, key, etag, region, imported_by, imported_at)` so
re-imports are idempotent on `(project, bucket, key, etag)`.

Downloads run in a Celery task on the `default` queue with autoretry on
transient AWS errors. The view pre-creates `FileUpload` + `S3Import`
rows synchronously so the 202 response can return real `file_upload_id`s
immediately.

The feature is dark by default (`S3_INGEST_ENABLED=False`); flipped on
locally for development, off in staging/prod until SRE work lands.
Both write endpoints return `503 feature_disabled` when the flag is off.

---

## 3. Layering — what lives where

Following the project's services-layer convention (see
`backend/CLAUDE.md` §"Service Layer (Don't Bypass These)"):

| Layer | What it does | What it must NOT do |
|---|---|---|
| `views.py` | Parse request, run feature-flag + permission checks, call a service, return HTTP. Map service exceptions to status codes via `exception_handler`. | No boto3 calls. No `.objects.create()`. No business rules. |
| `services/url_parser.py` | Pure function: `parse(raw: str) -> (bucket, prefix, region|None)`. | No I/O. |
| `services/s3_client.py` | Factory + `list_supported_files()` + `head_object()` + `get_object_stream()`. Maps `botocore.ClientError` to typed exceptions. | No DB access. No FileUpload knowledge. |
| `services/ingest.py` | Orchestration. `prepare_imports(project, bucket, keys, user)` runs head + idempotency + stub creation + enqueue. `execute_import(file_upload_id)` runs in the worker: download, persist `file_source`, hand off to `FileParserServiceV2.parse_existing_upload`. | No HTTP. No request objects. |
| `tasks.py` | Single thin `@shared_task` that calls `services.ingest.execute_import(file_upload_id)`. Autoretry config lives here, business logic does not. | No business logic — the task is a transport, not a function. |
| `models.py` | `S3Import` model. | No business logic (queries → manager / service). |
| `serializers.py` | Request validation + response shaping. | No queries (other than `validators` that DRF requires). |
| `permissions.py` | `ProjectAccessPermission` — `has_object_permission(request, view, project)` returns `True` if the user has access via client membership. | No model writes. |
| `exceptions.py` | Typed exceptions (`BucketAccessDenied`, etc.) + a custom DRF exception handler that maps them to the structured `{error: {code, message}}` envelope. | No business logic. |

---

## 4. Components

```
apps/s3_ingest/
├── __init__.py
├── apps.py
├── urls.py
├── views.py                       # S3ListView, S3ImportView, S3ImportStatusView
├── serializers.py
├── permissions.py
├── exceptions.py
├── tasks.py
├── models.py                      # S3Import
├── admin.py                       # read-only S3Import for ops debugging
├── migrations/
│   └── 0001_initial.py
├── management/
│   └── commands/
│       └── s3_ingest_smoke.py     # `manage.py s3_ingest_smoke <bucket_url>` — lists first 5 keys
├── services/
│   ├── __init__.py
│   ├── url_parser.py
│   ├── s3_client.py
│   └── ingest.py
└── tests/
    ├── __init__.py
    ├── test_url_parser.py
    ├── test_s3_client.py
    ├── test_views.py
    ├── test_ingest.py
    └── test_task.py
```

Register `apps.s3_ingest` in `INSTALLED_APPS` (in `config/settings.py`,
which is a single flat file in this repo — not `config/settings/base.py`
as the implementation doc says).

---

## 5. The S3Import model

```python
class S3Import(models.Model):
    file_upload = models.OneToOneField(
        FileUpload,
        on_delete=models.CASCADE,
        related_name="s3_import",
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="s3_imports",
        db_index=True,
    )
    bucket = models.CharField(max_length=255)
    key = models.CharField(max_length=1024)
    etag = models.CharField(max_length=64)  # AWS returns quoted; we strip
    region = models.CharField(max_length=32)
    imported_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, null=True, blank=True
    )
    imported_at = models.DateTimeField(auto_now_add=True)
    error_detail = models.JSONField(
        null=True, blank=True,
        help_text="Populated when the download or parse fails terminally. "
                  "Shape: {code, message}.",
    )

    class Meta:
        unique_together = [("project", "bucket", "key", "etag")]
        indexes = [models.Index(fields=["project", "bucket", "key"])]
        ordering = ("-imported_at",)
```

Migration `0001_initial` — additive only, no `FileUpload` schema change.
Run plan: `migrate s3_ingest 0001 --plan` first; verify locking behavior
on Postgres before deploy (the table is empty, but the FK constraint
back to `FileUpload` takes an `ACCESS EXCLUSIVE` briefly — fine on a
fresh table, but worth checking).

---

## 6. Endpoint contracts

### 6.1 `POST /api/projects/<project_id>/s3/list/`

Request:
```json
{ "bucket_url": "s3://bucket/optional/prefix/", "region": "eu-west-1" }
```
`region` is optional — if omitted, we call `get_bucket_location` first
and cache the result for the duration of the request.

Success (200):
```json
{
  "bucket": "bucket",
  "prefix": "optional/prefix/",
  "files": [
    {"key": "optional/prefix/a.xliff", "name": "a.xliff",
     "size": 12345, "modified": "2026-05-20T10:30:00Z"}
  ]
}
```

Errors: see §7.

### 6.2 `POST /api/projects/<project_id>/s3/import/`

Request:
```json
{ "bucket": "bucket", "keys": ["a.xliff", "b.xlsx", "c.csv"] }
```

Success (202):
```json
{
  "imports": [
    {"key": "a.xliff", "file_upload_id": 123, "status": "queued"},
    {"key": "b.xlsx",  "file_upload_id": 99,  "status": "deduped"},
    {"key": "c.csv",   "status": "rejected",
     "error": {"code": "s3_size_cap_exceeded", "message": "..."}}
  ]
}
```

Per-key size-cap or head-failure rejections are reported inline; they
don't fail the whole request. This matches the partial-success pattern
that bulk-upload v2 already uses.

### 6.3 `GET /api/projects/<project_id>/s3/imports/<file_upload_id>/status/`

Used by the FE to poll a queued import until it finishes parsing.
`parse_status` mirrors the existing `FileUpload.PARSE_STATUS_CHOICES`
(`pending | validated | parsed | failed`); `error` is `S3Import.error_detail`
when present.

```json
{
  "file_upload_id": 123,
  "parse_status": "pending|validated|parsed|failed",
  "error": null
}
```

### 6.4 Feature flag

All three endpoints check `settings.S3_INGEST_ENABLED`. If `False`:
```
503 { "error": { "code": "feature_disabled",
                 "message": "S3 ingestion is currently disabled." } }
```

### 6.5 Permissions

`IsAuthenticated` + a new `ProjectAccessPermission` class. The repo has
no single "project membership" permission class; the pattern across
`apps/projects/views.py` is to mix `IsAuthenticated` with an inline
project-access check (filter project ids by the caller's accessible
clients). We codify that into one class in `apps/s3_ingest/permissions.py`.

Implementation note: the permission class will call into an existing
helper / queryset that already implements "projects this user can see"
(used by the jobs and projects views) rather than reimplement client
membership resolution. During implementation we identify the canonical
helper and reuse it; if no clean helper exists we extract one into
`apps/common/permissions/` and have the existing call sites adopt it as
a small drive-by cleanup.

---

## 7. Error mapping

Single source of truth in `exceptions.py`. Custom DRF
`exception_handler` renders all of them to the envelope.

| Trigger | Exception | HTTP | code |
|---|---|---|---|
| `AccessDenied` / 403 from boto3 | `BucketAccessDenied` | 403 | `bucket_access_denied` |
| `NoSuchBucket` / 404 from boto3 | `BucketNotFound` | 404 | `bucket_not_found` |
| `PermanentRedirect` after retry | `BucketWrongRegion` | 400 | `bucket_wrong_region` |
| List > `S3_INGEST_MAX_LIST_RESULTS` | `BucketListTooLarge` | 400 | `bucket_list_too_large` |
| `head_object` size > cap | `S3SizeCapExceeded` | per-key in 202 (not 4xx) | `s3_size_cap_exceeded` |
| Any other `ClientError` / `BotoCoreError` | `BucketUpstreamError` | 502 | `bucket_upstream_error` |
| Feature flag off | `FeatureDisabled` | 503 | `feature_disabled` |
| URL parse failed | `InvalidBucketUrl` | 400 | `invalid_bucket_url` |

FE messages live in the FE wiring PR; backend returns code + a generic
human message.

---

## 8. Data flow — import path

```
FE POST /api/projects/9/s3/import/ {bucket, keys=[k1,k2,k3]}
   │
   ▼
S3ImportView.post()                                                   [sync]
   ├─ feature flag + ProjectAccessPermission
   ├─ services.ingest.prepare_imports(project, bucket, keys, user):
   │     for key in keys:
   │       ├─ s3_client.head_object(bucket, key) → (etag, size, ...)
   │       ├─ if size > cap: append rejected, continue
   │       ├─ S3Import.objects
   │       │       .filter(project=..., bucket=..., key=..., etag=...)
   │       │       .select_related("file_upload")
   │       │       .first()
   │       │       └─ hit → append {file_upload_id, "deduped"}, continue
   │       ├─ inside atomic():
   │       │     fu = FileUpload(parse_status="pending", file_name=basename(key),
   │       │                     created_by=user)
   │       │     # FileUpload.file_source has no null=True; seed an empty
   │       │     # placeholder ContentFile so the row commits. Worker
   │       │     # overwrites with the real bytes via Django storage.
   │       │     fu.file_source.save(basename(key), ContentFile(b""), save=False)
   │       │     fu.save()
   │       │     S3Import(file_upload=fu, project, bucket, key, etag, region,
   │       │             imported_by=user).save()
   │       └─ transaction.on_commit(lambda: import_s3_object.delay(file_upload_id=fu.id))
   └─ return 202 { imports: [...] }

Celery worker: import_s3_object(file_upload_id)                       [async]
   ├─ s3_import = S3Import.objects.select_related("file_upload").get(file_upload_id=...)
   ├─ s3_client.get_object_stream(bucket, key) → bytes
   ├─ size re-check (object could have grown between head and get)
   ├─ persist bytes via Django storage to file_source
   ├─ FileParserServiceV2.parse_existing_upload(file_upload)
   │     → updates parse_status to validated | failed via GenericFileParser
   └─ on BucketUpstreamError: autoretry_for + retry_backoff (max_retries=4)
      on terminal failure: parse_status="failed" + structured error
```

`FileParserServiceV2.parse_existing_upload(file_upload)` is a new method
on the service — extracted from the existing `process_bulk_upload` loop
body so we don't duplicate the validate → extract_headers → persist
sequence. After extraction, `process_bulk_upload` is refactored to call
`parse_existing_upload` in its loop, so the two ingestion paths share
the same parse logic. Adding this method is the only change to existing
app code.

---

## 9. ORM-query notes (will hand off to django-orm-query-audit)

Hot paths to verify before merge:

1. `prepare_imports` does **one** S3 `head_object` per key (network),
   then a single per-key idempotency `SELECT` on `S3Import` — covered
   by the composite index. N keys = N HEADs + N indexed selects. Bounded.
2. The list endpoint's pagination uses boto3's `list_objects_v2`
   paginator; the cap is hit count, not query count. No ORM hot loop.
3. Status endpoint: one query —
   `FileUpload.objects.select_related("s3_import").only("id",
   "parse_status", "s3_import__error_detail",
   "s3_import__project_id").get(id=...)`. `.select_related` collapses
   the join to a single query; `.only()` keeps payload tight.
4. The permission class does **one** `EXISTS` query per request via
   `.filter(...).exists()`. No `.count()` anywhere in this app.

Django ORM audit pass before this lands.

---

## 10. Settings

In `config/settings.py` (single flat module — confirmed by inspection):

```python
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
AWS_S3_ENDPOINT_URL = os.environ.get("AWS_S3_ENDPOINT_URL") or None
S3_INGEST_ENABLED = os.environ.get("S3_INGEST_ENABLED", "False").lower() == "true"
S3_INGEST_MAX_LIST_RESULTS = int(os.environ.get("S3_INGEST_MAX_LIST_RESULTS", "1000"))
S3_INGEST_MAX_FILE_SIZE_MB = int(os.environ.get("S3_INGEST_MAX_FILE_SIZE_MB", "200"))
```

No new credential keys — boto3 reads `AWS_ACCESS_KEY_ID` /
`AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN` directly from env, or
finds an instance role at runtime.

`requirements.txt`:
```
boto3>=1.34,<2.0
botocore>=1.34,<2.0
```

`requirements-dev.txt` (or wherever dev deps live; create file if needed):
```
moto[s3,sts]>=5.0,<6.0
```

---

## 11. LocalStack docker-compose addition

Add to `backend/docker-compose.yml`. Fixes the implementation doc's
missing fixtures volume:

```yaml
services:
  localstack:
    image: localstack/localstack:3
    profiles: ["s3"]
    container_name: localstack
    ports:
      - "4566:4566"
    environment:
      SERVICES: s3
      DEFAULT_REGION: us-east-1
      AWS_ACCESS_KEY_ID: test
      AWS_SECRET_ACCESS_KEY: test
    volumes:
      - ./scripts/localstack-seed.sh:/etc/localstack/init/ready.d/seed.sh
      - ./scripts/fixtures:/etc/localstack/init/ready.d/fixtures  # ← missing in implementation doc
```

Seed script `backend/scripts/localstack-seed.sh` and fixture files
(`backend/scripts/fixtures/*.xliff`, `*.xlsx`) created as part of this
PR. The `web` and `celery` services get two new env vars when running
under the `s3` profile (developer sets them in their local shell or
`.env.local`, not in committed compose):

```
AWS_S3_ENDPOINT_URL=http://localstack:4566
S3_INGEST_ENABLED=True
```

Local dev procedure:
```
docker-compose --profile s3 up -d localstack
# fixtures upload runs automatically via /etc/localstack/init/ready.d
```

---

## 12. Tests (Celery in eager mode, moto for AWS)

- **`test_url_parser.py`** — all three URL shapes + malformed inputs.
- **`test_s3_client.py`** — `moto` fixtures. Mixed file types, pagination,
  `get_bucket_location` redirect, `AccessDenied`, `NoSuchBucket`.
- **`test_views.py`** — request/response shape; feature flag off → 503;
  permission denied → 403; 4xx error mapping for each code in §7.
  Includes the status endpoint: returns the correct shape for `pending`,
  `validated`, `parsed`, and `failed` states (with `error_detail` set on
  the last).
- **`test_ingest.py`** — happy path under `moto`; idempotency on
  re-import (same etag → deduped); size cap; partial success in one
  request.
- **`test_task.py`** — `CELERY_TASK_ALWAYS_EAGER=True`; happy path
  end-to-end; transient failure → autoretry; terminal failure →
  `parse_status="failed"` with structured error.

All run in CI.

---

## 13. What this PR explicitly does NOT do

Restating from the implementation doc §10 so they don't sneak back in:

- No persisted `S3Connection` model — `connection_name` request field is
  dropped from the API.
- No connection management UI.
- No write-back to customer buckets.
- No browsing/tree UI on the FE.
- No support for customer-pasted IAM keys in the modal.
- No KMS key handling beyond what boto3 does transparently.
- No FE wiring — the mock `S3_MOCK_FILES` stays on FE until the follow-up
  PR.
- No staging / prod env-var changes — that's SRE work gated on
  credentials we don't yet have.

---

## 14. Rollout

1. Merge backend PR. Feature flag `S3_INGEST_ENABLED=False` in
   staging/prod env. Endpoints exist but return 503.
2. Verify locally with LocalStack + flag on.
3. FE wiring PR lands, mock swapped for real calls, flag still off in
   prod → button visible, modal submit returns 503.
4. SRE provisions staging IAM user + bucket. Set
   `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` in Coolify, flip flag
   on for staging, smoke-test.
5. SRE provisions prod role + at least one customer bucket onboarded.
   Flip flag for one customer, then globally.

Steps 4 + 5 are out of scope of this spec.

---

## 15. Open questions resolved during brainstorming

| Q | Answer |
|---|---|
| Scope | Full v1 from the doc (Celery + mgmt command + idempotency) |
| Schema | Side table `S3Import`; no `FileUpload` schema change |
| Async handoff | View pre-creates stub `FileUpload` + `S3Import` rows; task downloads |
| PR boundary | Backend-only; FE wiring in follow-up PR |
| Settings location | Flat `config/settings.py` (corrects implementation doc) |
| LocalStack stub bug | Add fixtures volume mount |
| `connection_name` field | Drop — vestigial v1 |
| Mgmt command in scope | Yes — `manage.py s3_ingest_smoke` ships in this PR |
| Idempotency key | `(project_id, bucket, key, etag)` via composite unique constraint |
