# S3 bucket upload — implementation guide

> **Companion to**: `s3-upload-design.md` (problem framing, options, recommendation).
> **Purpose**: every step needed to take the design from green field to a feature flag we can flip in prod, across local / staging / prod.

---

## 1. Environments at a glance

| Env | Host | How boto3 gets credentials | Real AWS calls? |
|---|---|---|---|
| **Local** | developer machine, docker-compose | LocalStack — no credentials | No (mocked) |
| **Staging** | Coolify (VPS) | Static IAM user access keys in env vars | Yes |
| **Prod** | AWS (EC2 / ECS / EKS) | Instance profile / task role / IRSA — no static keys | Yes |

**The trade-off worth naming up front**: staging has long-lived AWS access keys because Coolify can't expose an AWS-issued role to the container. We accept this and scope the staging IAM user as narrowly as possible (read-only, single test bucket, rotatable).

The application code does **not** branch on environment. boto3's default credential chain handles all three transparently. The only env-specific knob is `AWS_S3_ENDPOINT_URL`: set in local (to LocalStack), unset everywhere else.

---

## 2. Pre-flight (before any code lands)

### 2.1 AWS account work

| Step | Owner | Where |
|---|---|---|
| Create IAM **role** `mosaiq-s3-ingest-prod` with trust policy for the prod EC2/ECS principal | SRE | AWS console, prod account |
| Attach inline policy: `s3:ListBucket` + `s3:GetObject` on the buckets we'll ingest from (start with a wildcard the SRE can tighten per-bucket) | SRE | same |
| Create IAM **user** `mosaiq-s3-ingest-staging` with programmatic access | SRE | AWS console |
| Generate access key / secret for staging user, store in 1Password (or our secrets store) | SRE | — |
| Attach the same S3 read policy to the staging user | SRE | — |
| Note the prod **role ARN** — customers add this to their bucket policy during onboarding | SRE | record in customer-onboarding runbook |

### 2.2 Customer bucket onboarding (per customer, one-time)

This isn't part of the implementation — it's the operational dependency the design doc Option A relies on. For each customer bucket we expect to ingest from, the customer must add our role to their bucket policy:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": { "AWS": "arn:aws:iam::<our-account>:role/mosaiq-s3-ingest-prod" },
    "Action": ["s3:GetObject", "s3:ListBucket"],
    "Resource": [
      "arn:aws:s3:::<their-bucket>",
      "arn:aws:s3:::<their-bucket>/*"
    ]
  }]
}
```

Until they've done this, the modal returns the "MosAIQ doesn't have read access to this bucket — contact support" error from §6.7.

### 2.3 Secrets / env vars to provision

| Variable | Local | Staging (Coolify) | Prod |
|---|---|---|---|
| `AWS_REGION` | `us-east-1` | `us-east-1` | `us-east-1` |
| `AWS_S3_ENDPOINT_URL` | `http://localstack:4566` | unset | unset |
| `AWS_ACCESS_KEY_ID` | `test` (LocalStack dummy) | real staging user key | unset (role does it) |
| `AWS_SECRET_ACCESS_KEY` | `test` | real staging user secret | unset |
| `S3_INGEST_ENABLED` | `True` | `False` initially | `False` initially |

---

## 3. Code changes — step by step

Each step is a single logical commit. Squash before merging if you prefer, but keep the order while working.

### 3.1 Dependencies

- Add to `backend/requirements.txt`:
  ```
  boto3>=1.34,<2.0
  botocore>=1.34,<2.0
  ```
- Add to `backend/requirements-dev.txt` (or wherever dev-only deps live):
  ```
  moto[s3,sts]>=5.0,<6.0
  ```

### 3.2 docker-compose: LocalStack profile

Add a `localstack` service to `backend/docker-compose.yml` behind a profile so it only spins up when explicitly requested:

```yaml
services:
  localstack:
    image: localstack/localstack:3
    profiles: ["s3"]
    ports:
      - "4566:4566"
    environment:
      SERVICES: s3
      DEFAULT_REGION: us-east-1
      AWS_ACCESS_KEY_ID: test
      AWS_SECRET_ACCESS_KEY: test
    volumes:
      - ./scripts/localstack-seed.sh:/etc/localstack/init/ready.d/seed.sh
```

Run with: `docker-compose --profile s3 up`.

### 3.3 LocalStack seed script

Create `backend/scripts/localstack-seed.sh` — runs once when LocalStack is ready, creates a test bucket and uploads fixtures:

```bash
#!/usr/bin/env bash
set -e
awslocal s3 mb s3://mosaiq-dev-test
awslocal s3 cp /etc/localstack/init/ready.d/fixtures/sample.xliff s3://mosaiq-dev-test/q4-2026/source-files/sample.xliff
awslocal s3 cp /etc/localstack/init/ready.d/fixtures/sample.xlsx  s3://mosaiq-dev-test/q4-2026/source-files/sample.xlsx
# add a couple more so the FE's "5 files found · 3 selected" UX has something to test
```

Put fixtures in `backend/scripts/fixtures/` and mount them into the container.

### 3.4 Settings

In `backend/config/settings/base.py`:

```python
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
AWS_S3_ENDPOINT_URL = os.environ.get("AWS_S3_ENDPOINT_URL") or None
S3_INGEST_ENABLED = os.environ.get("S3_INGEST_ENABLED", "False").lower() == "true"
S3_INGEST_MAX_LIST_RESULTS = 1000
S3_INGEST_MAX_FILE_SIZE_MB = int(os.environ.get("S3_INGEST_MAX_FILE_SIZE_MB", "200"))
```

No new keys for the credential chain — boto3 reads `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN` directly from env, or finds an instance role.

### 3.5 New app: `apps/s3_ingest/`

Create with the standard layout:

```
apps/s3_ingest/
├── __init__.py
├── apps.py
├── urls.py
├── views.py
├── serializers.py
├── tasks.py
├── permissions.py
├── exceptions.py
├── services/
│   ├── __init__.py
│   ├── url_parser.py        # parse s3:// and https:// → (bucket, key, prefix)
│   ├── credentials.py       # thin wrapper around boto3.Session
│   ├── s3_client.py         # list, head, get; maps AWS errors to our exceptions
│   └── ingest.py            # download + dispatch into FileUpload pipeline
└── tests/
    ├── __init__.py
    ├── test_url_parser.py
    ├── test_s3_client.py    # moto-based
    ├── test_views.py
    └── test_ingest.py
```

Register in `INSTALLED_APPS`.

### 3.6 URL parser (`services/url_parser.py`)

Handles three shapes:
- `s3://bucket-name/optional/prefix/`
- `https://bucket-name.s3.region.amazonaws.com/optional/prefix/`
- `https://s3.region.amazonaws.com/bucket-name/optional/prefix/`

Returns `(bucket: str, prefix: str, region: Optional[str])`. Reuse the same parser the FE was prototyped against (`parseS3Url` in `multi-file-job-creation-page.tsx`) so the two stay aligned — port it 1:1 to Python.

### 3.7 Credentials provider (`services/credentials.py`)

```python
def make_s3_client():
    kwargs = {"region_name": settings.AWS_REGION}
    if settings.AWS_S3_ENDPOINT_URL:
        kwargs["endpoint_url"] = settings.AWS_S3_ENDPOINT_URL
        # LocalStack needs path-style addressing
        kwargs["config"] = botocore.config.Config(s3={"addressing_style": "path"})
    return boto3.client("s3", **kwargs)
```

That's the entire credentials abstraction in v1. When v2 (BYO-role) lands, this becomes the seam — replace with `assume_role(client.s3_role_arn)` and callers don't change.

### 3.8 S3 client wrapper (`services/s3_client.py`)

One function per operation; each maps `ClientError` → a typed exception from `exceptions.py`:

```python
def list_supported_files(bucket: str, prefix: str) -> list[S3Object]: ...
def get_object_stream(bucket: str, key: str) -> tuple[IO[bytes], int]: ...   # returns stream + size
def head_object(bucket: str, key: str) -> S3ObjectMeta: ...
```

`list_supported_files` paginates via `list_objects_v2`, filters by the same extensions the FE accepts (`.mqxliff`, `.mxliff`, `.sdlxliff`, `.xlsx`, `.csv`, `.tsv`), and caps at `S3_INGEST_MAX_LIST_RESULTS` to keep the call under the FE's 30s timeout.

Region handling: if the caller doesn't pass a region, call `get_bucket_location` first and re-create the client at the right region. Cache the result for the duration of the request.

### 3.9 Exception → HTTP mapping (`exceptions.py` + `views.py`)

| boto3 error code | Our exception | HTTP | FE message |
|---|---|---|---|
| `AccessDenied`, `403` | `BucketAccessDenied` | 403 | "MosAIQ doesn't have read access to this bucket. Contact support to onboard it." |
| `NoSuchBucket`, `404` | `BucketNotFound` | 404 | "Bucket not found or wrong region." |
| `PermanentRedirect` (region mismatch we couldn't auto-recover) | `BucketWrongRegion` | 400 | "Bucket is in a different region — please specify it." |
| `RequestTimeout` / listing > cap | `BucketListTooLarge` | 400 | "Listing too large; please point at a narrower prefix." |
| anything else | `BucketUpstreamError` | 502 | "Couldn't reach the bucket. Try again or contact support." |

### 3.10 Views (`views.py`)

Two DRF endpoints, both `IsAuthenticated` + the existing project-membership permission:

```
POST /api/projects/<project_id>/s3/list/
  body:   { "bucket_url": "s3://...", "region": "eu-west-1"?, "connection_name": "Q4 source"? }
  200:    { "bucket": "...", "prefix": "...", "files": [{ "key", "name", "size", "modified" }, ...] }
  4xx/5xx: { "error": { "code": "...", "message": "..." } }

POST /api/projects/<project_id>/s3/import/
  body:   { "bucket": "...", "keys": ["a.xliff", "b.xlsx", ...] }
  202:    { "imports": [{ "key": "...", "file_upload_id": 123, "status": "queued" }, ...] }
```

Both gate on `settings.S3_INGEST_ENABLED` — if false, return `503` with `{"error":{"code":"feature_disabled","message":"S3 ingestion is currently disabled."}}`.

### 3.11 Ingest task (`tasks.py`)

```python
@shared_task(bind=True, autoretry_for=(BucketUpstreamError,), retry_backoff=True, max_retries=4)
def import_s3_object(self, project_id: int, bucket: str, key: str, user_id: int):
    # 1. Idempotency: (project_id, bucket, key, etag) — if FileUpload exists, return it
    # 2. head_object → size guard against S3_INGEST_MAX_FILE_SIZE_MB
    # 3. get_object_stream → write through to FileUpload.save_from_stream
    # 4. attach to project, mirroring the drag-and-drop code path
```

Reuse exactly the same `FileUpload` save path the drag-and-drop flow uses — do **not** invent a parallel storage path. Find the function the FE's `addFiles` ultimately calls server-side and call it with the streamed bytes.

### 3.12 URLs

In `apps/s3_ingest/urls.py`:

```python
urlpatterns = [
    path("projects/<int:project_id>/s3/list/", S3ListView.as_view()),
    path("projects/<int:project_id>/s3/import/", S3ImportView.as_view()),
]
```

Include in `config/urls.py` under `/api/`.

### 3.13 Tests

- `test_url_parser.py` — covers all three URL shapes plus malformed input.
- `test_s3_client.py` — `moto` fixtures. List with mixed file types, pagination, region redirect, AccessDenied.
- `test_views.py` — request/response shape; feature flag off; permission denied; 4xx error mapping.
- `test_ingest.py` — happy path against `moto`; idempotency on re-import; size cap.

CI runs all of these.

---

## 4. Frontend wiring

The FE currently uses mock data (`S3_MOCK_FILES`, `S3_DEFAULT_SELECTION` in `multi-file-job-creation-page.tsx`). Swap to real calls in a separate FE PR — keep the design-doc PR backend-only.

- `handleS3Submit` → `POST /api/projects/{id}/s3/list/` with `{ bucket_url, region, connection_name }`. On 200, store the returned `files` in state instead of the mock. On error, render the message from `error.message`.
- `handleS3Import` → `POST /api/projects/{id}/s3/import/` with `{ bucket, keys: [...selected] }`. On 202, transition to the existing job-tabs view (the `!isEmpty` branch) — the imports become FileUpload-backed tabs through the same `addFiles` listener as drag-and-drop, since the backend wrote them into the same pipeline.

API client lives wherever the FE keeps the others; reuse the existing auth/baseURL plumbing.

---

## 5. Local: run + verify

```bash
# one-time: pull LocalStack + seed
docker-compose --profile s3 up -d localstack
docker-compose --profile s3 exec localstack /etc/localstack/init/ready.d/seed.sh

# point Django at LocalStack
export AWS_S3_ENDPOINT_URL=http://localhost:4566
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export S3_INGEST_ENABLED=True

# run as usual
python manage.py runserver
celery -A config worker --pool=threads --concurrency=4
```

Verification checklist:

- [ ] `curl` the list endpoint with `bucket_url=s3://mosaiq-dev-test/q4-2026/source-files/` → 200, 5 files returned
- [ ] Same with a non-existent bucket → 404 with `BucketNotFound`
- [ ] Same with feature flag off → 503
- [ ] Hit import with two valid keys → 202, two `FileUpload` rows created, files visible under the project
- [ ] Hit import for the same key twice → second call returns the existing FileUpload, no second download
- [ ] Open `/projects/<id>/create-job`, paste `s3://mosaiq-dev-test/q4-2026/source-files/`, click Fetch files → real LocalStack listing renders in the FE
- [ ] Select 2, click Import → job tabs appear, same as drag-and-drop

---

## 6. Staging on Coolify: deploy + verify

### 6.1 Coolify env vars

In the staging service's Environment Variables panel (or `.env.staging` if Coolify reads from one):

```
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=<staging-user-key>
AWS_SECRET_ACCESS_KEY=<staging-user-secret>
S3_INGEST_ENABLED=False         # flip to True after smoke test
S3_INGEST_MAX_FILE_SIZE_MB=200
# AWS_S3_ENDPOINT_URL deliberately unset
```

Mark `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` as **secrets** in Coolify so they're masked in build logs.

### 6.2 Test bucket

Create `s3://mosaiq-staging-test/` in our AWS account. Pre-upload a few sample files at known prefixes for smoke testing. The staging IAM user's policy grants `s3:GetObject` + `s3:ListBucket` on this bucket only.

### 6.3 Deploy

Push the merged backend PR → Coolify auto-deploys.

### 6.4 Smoke test (flag still off)

```bash
# list endpoint should 503
curl -X POST https://staging.../api/projects/1/s3/list/ \
  -H 'Authorization: ...' -d '{"bucket_url":"s3://mosaiq-staging-test/"}'
# → 503, feature_disabled
```

### 6.5 Flip flag, smoke again

Flip `S3_INGEST_ENABLED=True` in Coolify. Re-deploy (or restart the service — depends on Coolify's hot-reload behavior). Then:

- [ ] List the staging-test bucket → 200, files match what was pre-uploaded
- [ ] List a bucket we don't own → 403 with the onboard-with-support message
- [ ] Import one file → 202, FileUpload row exists, file is processable by the existing job pipeline
- [ ] Trigger a 500MB+ object import (point at something large) → 413/400 with size-cap error, no partial FileUpload

If any of the above fails, flip `S3_INGEST_ENABLED=False` and investigate before touching prod.

---

## 7. Production on AWS: deploy + cutover

### 7.1 Infra

Confirm with SRE before deploy:

- [ ] `mosaiq-s3-ingest-prod` role exists, has the read-only S3 policy, and is **attached** to the prod compute (EC2 instance profile or ECS task role).
- [ ] No `AWS_ACCESS_KEY_ID` env vars are set in prod. (`env | grep AWS_` should be empty or only show `AWS_REGION`.)
- [ ] At least one customer bucket has been onboarded — i.e. that customer's bucket policy lists our role ARN as a principal.

### 7.2 Env vars

Set in prod:

```
AWS_REGION=us-east-1
S3_INGEST_ENABLED=False
S3_INGEST_MAX_FILE_SIZE_MB=200
```

That's it. No access keys.

### 7.3 Cutover

1. Deploy with `S3_INGEST_ENABLED=False`. Confirm the endpoint returns 503.
2. Flip flag for a single onboarded customer first — point them at their own bucket and run a real import end-to-end.
3. If clean: flip globally.
4. Watch for 24h:
   - `audible_aws` is unrelated — the logs to grep are `s3_ingest.*` (we should add a dedicated logger in §3.5).
   - Metrics: `s3_ingest.list.latency_p95`, `s3_ingest.import.success_rate`, `s3_ingest.errors.<code>`.
   - Alarm: any `BucketUpstreamError` rate > 5/min for 10 min.

### 7.4 Customer-bucket onboarding handoff

After cutover, support owns the customer-facing flow:

1. Customer requests S3 ingestion → support adds the customer's bucket ARN to an internal tracking sheet.
2. Support sends the customer the bucket-policy JSON from §2.2 with our role ARN filled in.
3. Customer confirms they've applied it.
4. Support runs `manage.py s3_ingest_smoke <bucket_url>` (a management command we add as part of §3.5, listing the first 5 keys) to verify access.
5. Support tells the customer "you can now paste your bucket URL in the Create Job dialog."

---

## 8. Rollback

In severity order:

1. **One customer's bucket misbehaves**: tell them, no code action — every other customer is unaffected.
2. **Listing is slow or erroring broadly**: flip `S3_INGEST_ENABLED=False` in Coolify / prod env. FE button still renders; modal submits return 503 with the disabled message. No data loss — nothing was being persisted.
3. **Worse**: `git revert` the backend PR. No migrations to undo. The FE PR can stay (the button just hits a now-404 endpoint until the next FE deploy; or revert the FE wiring PR too).
4. **The worst case worth thinking about**: a customer's bucket policy let our role read more than intended and we've been ingesting files we shouldn't. Mitigations:
   - The role is read-only and scoped to the buckets in its inline policy — we can't go beyond what we explicitly allow.
   - All imports land in `FileUpload` with `user_id` set — we have the audit trail of who triggered which import.
   - To purge, run a management command that deletes `FileUpload` rows by `(client, bucket, key)` range.

---

## 9. Post-launch checklist

- [ ] Customer onboarding runbook published in the support wiki, role ARN included.
- [ ] At least one customer onboarded end-to-end (paste URL → import → job created).
- [ ] Dashboards show `s3_ingest.import.success_rate >= 99%` over a 7-day window.
- [ ] Re-read §7.4 in 6 weeks: how many distinct customers are using the feature? If onboarding friction is the blocker, that's the cue to spec v2 (BYO-role with `ExternalId`).

---

## 10. What we deliberately did **not** do in v1

(From the design doc; restating so they don't sneak back in during implementation.)

- No persisted `S3Connection` model.
- No connection management UI.
- No write-back to customer buckets.
- No browsing/tree UI.
- No support for customer-pasted IAM keys in the modal.
- No KMS key handling beyond what boto3 does transparently. If a customer's bucket uses a CMK their role can decrypt, we work. If not, the customer fixes the policy.
