# Design — S3 bucket upload for Create Job

> **Status**: Draft, pre-implementation.
> **Audience**: backend team.
> **Scope**: ONLY the user-driven S3 ingestion the FE already ships
> (`/projects/[id]/create-job` → "Add S3 bucket link"). Not the Audible↔Argos
> AWS integration — that's covered in `aws-integration-design.md`.

---

## Context

The Create Job UI now offers a second source for job files: alongside the local
drop zone, users can click "Add S3 bucket link", paste a bucket URL, and pick
files from a returned listing to import. The frontend is merged; the backend
that actually lists and downloads is unbuilt.

The modal's helper text reads:

> *MosAIQ uses a read-only IAM role to list files. We never store your bucket credentials.*

The modal collects only three things: optional connection name, bucket URL,
optional region. No access keys, no role ARN. That single sentence + the
field set is the entire user-facing contract — the backend has to honour both.

## Problem

Given a bucket URL pasted by a logged-in user, return a listing of supported
files (`.mqxliff`, `.mxliff`, `.sdlxliff`, `.xlsx`, `.csv`, `.tsv`), let them
select a subset, and ingest the selected objects into our existing FileUpload /
Job pipeline the same way as a drag-and-drop upload — without storing the
customer's AWS credentials.

## Goals

1. List + download from arbitrary customer S3 buckets via a single bucket URL.
2. Re-use the existing `FileUpload` and Job creation pipeline once bytes are
   in our hands — no new Job lifecycle or storage paths.
3. Stay honest with the modal copy: no credential persistence.
4. Survive the obvious edge cases: pagination, KMS-encrypted objects, mixed
   file types in one prefix, large files, region misses.

## Non-goals

- **Long-lived "S3 connection" entities**, per-client or per-user. The FE
  doesn't expose connection management — anything we save would be invisible
  state. (The `connection_name` field is for in-session labeling only.)
- **Writing back to the customer's bucket.** This flow is read-only.
- **Browsing**: no tree view, no path navigation, no search. The flat listing
  in the FE is the entire UX.
- **Cross-account role onboarding UX** (creating a role in the customer's AWS
  account, trust policy, external ID). That's the right v2 — out of scope here.
- **The Audible flow.** Different account model, different design doc.

## Constraints

- The FE collects URL + region + connection name. **No fields for keys or
  role ARN, and we're not adding any in v1.** Anything that requires more user
  input redesigns a shipped UI and is out of scope.
- Existing stack: Django + Celery + Redis + Postgres. boto3 is not yet a
  dependency; adding it is fine.
- 30 s API timeout on the FE for the list call. Listings above that are an
  error state we have to handle.
- Files land in the existing `FileUpload` model — same downstream pipeline as
  manual uploads.

## Options

The discriminator is **how the backend gets credentials to call S3**. Everything
else (listing, streaming download, dispatching to `FileUpload`) is the same in
every option.

### Option A — Platform credentials only

Backend uses whatever AWS identity boto3 finds in its default chain (env vars,
IAM instance/task role). Works only for buckets that our platform identity
already has read access to.

- Sketch:
  ```
  modal POST → DRF view → boto3.client("s3").list_objects_v2(...)
                       → return listing
  modal "Import" → Celery task → boto3 get_object → FileUpload.save()
                                                  → existing job creation
  ```
- Effort: ~1 sprint.
- Pros: trivial; no credential UX; matches the modal copy verbatim because we
  literally never see customer credentials.
- Cons: **only works for buckets our IAM principal can read** — fine for the
  Audible bucket and any other "we pre-onboarded this customer offline" case;
  useless for self-serve onboarding. The error mode for un-onboarded buckets is
  a 403 with nothing actionable in the UI.

### Option B — BYO-role with platform external ID (the v2-shaped option)

Each customer creates an IAM role in their AWS account, attaches an S3
read-only policy, and adds a trust policy that allows our account to assume it
with a unique `ExternalId` we generate per-Client. Their role ARN is stored on
the `Client` record (onboarded out-of-band; not via the Create Job modal).
Backend looks up the Client's role at list time and `AssumeRole`s.

- Sketch:
  ```
  Client.s3_role_arn        ← set once during onboarding, not in the modal
  Client.s3_external_id     ← random per-Client, displayed in onboarding
  modal POST → DRF view → STS.AssumeRole(role_arn, external_id)
                       → cached temp creds (Redis, TTL = exp − 60s)
                       → S3 list with temp creds
  ```
- Effort: ~2–3 sprints (most of it is the customer onboarding flow + docs).
- Pros: real SaaS model; honours the modal copy; works for any customer who
  finishes onboarding; aligns with the Audible-integration approach so we get
  one credentials module across both.
- Cons: the onboarding flow doesn't exist yet, and building it is out of scope
  per the user. Without the onboarding step, the modal still has no path to a
  role ARN.

### Option C — User-pasted access keys, encrypted at rest

Add Access Key ID + Secret fields to the modal. Encrypt with the existing
Fernet cipher (`apps/common/cipher.py`, same pattern as `AIProvider`). Store
on a `S3Connection` row per Client.

- Effort: ~1.5 sprints.
- Pros: works for any bucket; least AWS-savvy customers can do it.
- Cons: **directly contradicts the modal copy** ("never store your bucket
  credentials"). Storing static IAM keys is also the credential type most
  likely to leak and the hardest to rotate. Requires FE redesign we just
  shipped.

---

## Tradeoffs

| Option | Effort | Works for new customers? | Honours modal copy? | Touches shipped FE? |
|---|---|---|---|---|
| A — platform creds | 1 sprint | only pre-onboarded buckets | ✅ | no |
| B — BYO-role + ExternalId | 2–3 sprints | yes, after onboarding | ✅ | no (onboarding lives elsewhere) |
| C — user keys, encrypted | 1.5 sprints | yes | ❌ | yes |

Dropped axes (every option ties): operational complexity (all three are
Celery + boto3), ingestion pipeline (all three reuse `FileUpload`), rollback
(all three are feature-flagged + reversible).

## Recommendation

**Ship Option A now. Plan Option B for v2.**

What this trades off:
- We accept that v1 only works for buckets where the platform's IAM identity
  already has read access. For now that's the Audible bucket and anything else
  we provision out-of-band per customer. **Self-serve S3 ingestion is not a v1
  promise** — that's the price of staying inside the FE's contract without
  adding fields.
- We get to ship the integration code that v2 will reuse (the
  list/download/dispatch path is identical); only the credential lookup
  changes.

What B-as-v2 adds later: a `Client.s3_role_arn` + `Client.s3_external_id`
field, an onboarding screen, and a one-line swap in the credentials provider —
`use_platform_credentials()` becomes `assume_client_role(client)`. Roughly
the same shape as the `RoleCredentialProvider` in the Audible design doc, so
that code will land first via the Audible path and Option B inherits it.

## Consequences

- New app `apps/s3_ingest/` with:
  - `views.py` — two DRF endpoints: `POST /api/projects/{id}/s3/list/`,
    `POST /api/projects/{id}/s3/import/`.
  - `services/s3_client.py` — bucket-URL parsing (`s3://` and
    virtual-hosted-style HTTPS), `get_bucket_location` fallback when region is
    omitted, paginated `list_objects_v2`, streamed `get_object`.
  - `services/credentials.py` — thin wrapper around boto3's default chain.
    Designed so v2 can swap in `AssumeRole` without callers changing.
  - `tasks.py` — `import_s3_object(project_id, bucket, key, user_id)` Celery
    task; reuses the same `FileUpload.save_from_stream` path drag-and-drop
    uses.
- New dependency: `boto3`, `botocore`. No new DB tables in v1 — credentials
  are not stored, listings are not cached.
- Settings: `AWS_REGION` (default `us-east-1`), no new keys for v1.
- Errors the UI must surface:
  - `403` from list / get → "MosAIQ doesn't have read access to this bucket.
    Contact support to onboard it." (until v2 ships)
  - `404` → "Bucket not found or wrong region."
  - `RequestTimeout` / paging beyond first page exceeding 30s → "Listing too
    large; please point at a narrower prefix."
- Listing is **prefix-aware**: a URL with a `key/path/` suffix lists only that
  prefix. Empty prefix lists from bucket root.
- Idempotency on import: `(client_id, bucket, key, etag)` — same key
  re-imported in the same Client returns the existing `FileUpload` row rather
  than re-downloading. Cheap dedup, no new table.

## Rollback

- One feature flag, `S3_INGEST_ENABLED`. Off → the FE button still renders
  (already shipped) but the list endpoint 503s with "S3 ingestion is currently
  disabled." Customers see no broken state, just a temporary unavailable
  message.
- Code is additive — no migrations, no changes to `Job`, `FileUpload`, or any
  existing endpoint. Reverting is `git revert` of the feature commits.

## Open questions

1. **How do we onboard the first customer bucket?** Until v2 lands, do we want
   per-bucket policy attachments to our IAM principal, or a single
   wildcard-readonly across a known prefix? SRE call.
2. **Listing budget.** What's the largest realistic listing? If a customer
   pastes a bucket with 50k objects in the top-level prefix, the 30 s FE
   timeout will fire. Do we paginate from the FE, or hard-cap at 1k results
   with a "narrow your prefix" message?
3. **KMS-encrypted objects.** The Audible-bucket KMS key is already an open
   question in the AWS integration doc. For other onboarded buckets, do we
   assume customer-managed KMS keys and require an explicit policy grant per
   bucket?
4. **File size cap.** Existing `FileUpload` has its own cap — does it apply
   to S3 imports the same way, or do we want a separate one (larger)?

## Approvals + timeline

- **Approvers**: backend lead, FE owner (to confirm error-message strings),
  one platform/SRE for IAM principal scope.
- **Decide**: end of this week.
- **Start**: next sprint, behind `S3_INGEST_ENABLED=False`.
- **Reassess**: 6 weeks after the flag is flipped — measure how many imports
  are blocked by 403 (i.e. customers we'd need v2 to serve), use that to
  prioritise the BYO-role onboarding work.
