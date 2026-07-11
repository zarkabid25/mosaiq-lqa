 changes and tell me what i need # Design: Audible S3 Integration — `apps/audible_s3`

**Date:** 2026-05-30
**Status:** Approved (brainstorming) → implementation
**Source spec:** `06_S3_INTEGRATION_MOSAIQ_SPEC.md` (Areeb / Argos)
**Owner:** MosAIQ backend

> MosAIQ owns the AWS/S3 surface for the Audible localization exchange and exposes it as
> HMAC-authed REST endpoints. The MQM-Audible consumer calls these endpoints over MosAIQ's
> existing external-API auth and **never touches AWS** (no SDK, no creds, no ARNs). **S3 only** —
> SNS/EventBridge, priority folder, and genre classification are out of scope (separate workstreams).

---

## Decisions locked in brainstorming

1. **Credentials — pluggable provider.** `AUDIBLE_S3_AUTH_MODE = direct | assume_role`.
   - `direct` (default): use base IAM creds straight. **Works against the test bucket today.**
   - `assume_role` (prod / AC4): base creds → `sts:AssumeRole` → auto-refreshing temp creds.
   - Same S3 wrappers underneath; swapping is a config change, not a code change (AC5).
   - **Why this and not assume-role-only:** the test IAM user we have (`asad-imtiaz`, acct
     `743220303844`) is **denied `sts:AssumeRole`** on `TestArgosToAudibleRole` but **has direct
     bucket access** (verified list + get + KMS-decrypt this session). The real cross-account
     trust is not granted yet (source spec OQ-1/OQ-9). Direct mode unblocks build + integration
     test now; assume-role is implemented and flips on via env for prod.
2. **Auth on the new endpoints — reuse HMAC ApiKey + new scope.** Reuse
   `apps/mqm_audible_apis.authentication.ApiKeyAuthentication` (HMAC-SHA256, nonce, scopes) and add
   an `audible:s3` scope. The MQM-Audible consumer signs requests exactly as it does for the other
   external endpoints.
3. **v1 scope — full round-trip.** All 5 endpoints, including the outputs/upload (PutObject +
   SSE-KMS + all-or-nothing delivery).
4. **Code layout — new app + shared client core.** New `apps/audible_s3`; extract the reusable S3
   wrappers + typed exceptions into a credentials-injectable shared core at `apps/common/aws/`.
   Refactor `apps/s3_ingest` to delegate to it (public API unchanged → its 46 tests still pass).

---

## Acceptance criteria mapping (from source spec)

| AC | Where satisfied |
|----|-----------------|
| AC1 list (prefix-scoped) + parsed metadata | `GET /deliveries` + filename parser |
| AC2 download/ingest, bytes/metadata via API | `POST /deliveries/ingest` + `GET /deliveries/{id}/content` |
| AC3 upload 3 outputs, same subfolder+filename, verify | `POST /deliveries/{id}/outputs` (HeadObject verify, all-or-nothing) |
| AC4 AWS auth inside MosAIQ via AssumeRole→temp creds | `RoleCredentialProvider` (`assume_role` mode) |
| AC5 bucket/prefix/region/role/KMS are config | settings block, all env-driven |
| AC6 KMS reads/writes; clear `KMSAccessDenied` | SSE-KMS on put, `kms:Decrypt` on get; distinct typed error |
| AC7 re-upload → most-recent only, dedupe | idempotency key `(bucket, s3_key, etag, s3_version_id)` |

---

## Architecture

Three layers, thin views over services (django-layering):

- **Shared S3 core — `apps/common/aws/`**
  - `exceptions.py` — typed errors: `BucketAccessDenied`, `BucketNotFound`, `BucketWrongRegion`,
    `BucketUpstreamError`, `KMSAccessDenied`, `S3PrefixEscape`, `AssumeRoleDenied`, base `AwsError`.
  - `s3.py` — `build_client(*, region, credentials=None, endpoint_url=None)` and low-level
    `list_objects / head_object / stream_object / put_object` helpers + `raise_typed()` mapper.
  - `apps/s3_ingest/services/s3_client.py` refactors to call this core (default `credentials=None`
    → boto3 default chain). Its public functions and behavior are unchanged.
- **Credential + S3 service — `apps/audible_s3/services/`**
  - `credentials.py` — `RoleCredentialProvider` (mode switch; module-level cached session).
  - `s3_gateway.py` — domain wrappers (`list_deliveries`, `head`, `download_to_storage`,
    `stream_stored`, `upload_outputs`) that call the shared core with provider creds.
  - `parsing.py` — filename parser + `subfolder` extraction.
  - `paths.py` — prefix-escape validation + outbound-key builder.
  - `ingest.py` / `delivery.py` — orchestration (idempotency, storage, verify, all-or-nothing).
- **App proper — `apps/audible_s3/`**
  - `models.py`, `serializers.py`, `permissions.py`, `views.py`, `urls.py`, `exceptions.py`
    (DRF envelope handler), `admin.py`.

**Data plane:** files flow through MosAIQ. Ingest streams S3 → `default_storage`; content streams
stored bytes → consumer; outputs stream consumer upload → S3. **No presigned URLs** to the consumer.

## Credential provider

`AUDIBLE_S3_AUTH_MODE`:
- **`direct`** — `botocore` `Credentials(AUDIBLE_AWS_ACCESS_KEY_ID, AUDIBLE_AWS_SECRET_ACCESS_KEY)`.
- **`assume_role`** — base session from those creds → `AssumeRoleCredentialFetcher` +
  `DeferredRefreshableCredentials` (auto-refresh ~T-5min). Pass `ExternalId` when
  `AUDIBLE_AWS_EXTERNAL_ID` is set. **One shared assumed session cached at module level** (not
  per-request) to avoid STS throttling. STS expiry mid-operation → botocore refresh + retry.

Dedicated `AUDIBLE_AWS_*` base-cred env vars (separate from the `AWS_*` vars `s3_ingest` uses) so
the two apps stay independent — `s3_ingest` may point at LocalStack while `audible_s3` hits real AWS.

## Config (settings, all env-driven)

| Setting | Test | Prod |
|---|---|---|
| `AUDIBLE_S3_ENABLED` | `True` | `True` |
| `AUDIBLE_S3_AUTH_MODE` | `direct` | `assume_role` |
| `AUDIBLE_AWS_REGION` | `eu-north-1` | `us-east-1` |
| `AUDIBLE_AWS_BUCKET` | `argos-audible-test` | `adbl-lfmt-3pv-argos-prod` |
| `AUDIBLE_AWS_INBOUND_PREFIX` | `audible-to-argos/` | same |
| `AUDIBLE_AWS_OUTBOUND_PREFIX` | `argos-to-audible/` | same |
| `AUDIBLE_AWS_ROLE_ARN` | `arn:aws:iam::743220303844:role/TestArgosToAudibleRole` | `arn:aws:iam::011827427120:role/argosToAudibleRole` |
| `AUDIBLE_AWS_SESSION_NAME` | `argos-lmft-test` | `argos-lmft-prod` |
| `AUDIBLE_AWS_EXTERNAL_ID` | (optional) | (optional) |
| `AUDIBLE_AWS_KMS_KEY_ARN` | test key | Audible bucket key (TBD) |
| `AUDIBLE_AWS_ACCESS_KEY_ID` / `_SECRET_ACCESS_KEY` | test base IAM user | `ArgosDataTeam` |
| `AUDIBLE_S3_MAX_FILE_SIZE_MB` | `200` | `200` |
| `AUDIBLE_S3_OUTPUT_ERRORS_SUFFIX` / `_SURVEY_SUFFIX` | `_errors.xlsx` / `_survey.xlsx` | confirm (OQ-8) |

## Data model

**`AudibleS3Object`** — ingest idempotency + audit:
`id, bucket, s3_key (≤1024), etag (≤64), s3_version_id (≤255, null), book_title, ulid (≤26),
src_lang (≤16), trg_lang (≤16), subfolder (≤1024), filename (≤512), size (BigInteger),
content_type (≤255), stored_ref (≤1024 — default_storage path), state
(`ingested|failed`), error_detail (JSON, null), imported_by_key_id (≤128, null), downloaded_at
(null), created_at, updated_at`.
- **Idempotency:** `unique_together (bucket, s3_key, etag, s3_version_id)` (AC7). `s3_version_id`
  uses a sentinel empty string when the bucket is unversioned (NULLs aren't equal in a unique
  index, which would defeat dedupe).
- Indexes: `(bucket, s3_key)`, `state`.

**`AudibleS3Delivery`** — return-trip audit (the 3 outputs):
`id, audible_object (FK→AudibleS3Object), corrected_key, errors_key, survey_key,
corrected_verified, errors_verified, survey_verified (Bool), state (`delivered|partial|failed`),
error_detail (JSON, null), delivered_by_key_id (≤128, null), created_at, delivered_at (null)`.

Migration: single additive `CREATE TABLE` migration for the new app (no changes to existing
tables) → low-risk per django-migration-safety; reverse = drop.

## Endpoints — `/api/audible/s3/`

All: `ApiKeyAuthentication` + permission requiring `audible:s3` scope + `AUDIBLE_S3_ENABLED`
flag + typed-error envelope `{"error": {"code", "message", "details"?}}`.

| Method | Path | Behavior |
|---|---|---|
| `GET` | `/deliveries` | List within **inbound prefix only** (never root). Per file: `key`, `parsed{book_title,ulid,src_lang,trg_lang}`, `size`, `etag`, `last_modified`. Skip folder markers + zero-byte. Malformed filename → returned with `name_valid: false`, `parsed: null` (visible, not ingestable). |
| `POST` | `/deliveries/ingest` | Body `{key}`. Prefix-escape guard + filename parse (reject bad/missing ULID → `malformed_filename`). `head_object` → `(etag, size, version)`. Zero-byte → `empty_object`. If `(bucket,key,etag,version)` exists → **deduped** (return existing). Else stream-download most-recent version → `default_storage` → create row `state=ingested`. Concurrent ingest guarded by the unique constraint (catch IntegrityError → return existing). Returns `{id, key, parsed, size, etag, state}`. |
| `GET` | `/deliveries/{id}/content` | `StreamingHttpResponse` of stored bytes; `Content-Type` + `Content-Disposition` filename. Streamed, never fully buffered. |
| `POST` | `/deliveries/{id}/outputs` | Multipart 3 named parts (`corrected`, `errors`, `survey`). Size cap per file (stream to S3, guard DoS). Compute outbound keys: `OUTBOUND_PREFIX + subfolder + filename` for corrected `.xlf`; `{stem}{ERRORS_SUFFIX}` / `{stem}{SURVEY_SUFFIX}`. Prefix-escape guard on each computed key. `PutObject` with **SSE-KMS** (`ServerSideEncryption=aws:kms`, `SSEKMSKeyId`). HeadObject-verify all. **All-or-nothing:** any upload/verify failure → best-effort delete of written keys + `partial_delivery` error (consumer retries idempotently; same-key PutObject overwrites cleanly). Transient errors → retry w/ backoff. Records `AudibleS3Delivery`. Returns per-file `{key, verified, etag, size}`. |
| `GET` | `/health` | Booleans only: `credentials` (resolve / assume-role ok), `bucket` (list inbound `MaxKeys=1`), `kms` (`kms:DescribeKey` on the configured key). Never leaks creds. |

## Filename parser (grounded in real keys)

Real examples (verified this session):
`audible-to-argos/Hunting-for-Hidden-Gold--Special-Characters_en-US_es-419/Hunting-for-Hidden-Gold--Special-Characters_01KRP8Z5EKHV3WKHE7FJEME4N3_en-US_es-419.xlf`

Subfolder naming is **inconsistent** across files (some `{title}_{src}_{trg}`, some `{title}_{trg}`),
so the **filename** is the source of truth. Parse right-to-left:
1. strip `.xlf` → split on `_`
2. `trg = tokens[-1]`, `src = tokens[-2]`, `ulid = tokens[-3]`, `book_title = "_".join(tokens[:-3])`
3. validate `ulid` = Crockford base32 `^[0-9A-HJKMNP-TV-Z]{26}$`
4. validate `src`/`trg` look like locale codes `^[a-z]{2,3}-[A-Za-z0-9]{2,4}$` (e.g. `en-US`, `es-419`, `fr-FR`)
5. `subfolder` = the path between inbound prefix and filename, **preserved verbatim** for the
   same-folder return rule.
Failure on any step → `malformed_filename` (logged + surfaced, never guessed).

## Security

- **Prefix-escape guard (highest-value).** `paths.py`: reject `..`, leading `/`, backslashes,
  control chars, empty segments; normalize and assert the key stays strictly within inbound (reads)
  / outbound (writes) prefix. Applied to the `key` on ingest and to every computed output key.
- **AuthZ.** `audible:s3` scope on every endpoint; `AUDIBLE_S3_ENABLED` flag.
- **Credential hygiene.** Base + temp creds live only in env/secret store; never logged, never in a
  response. `/health` returns booleans only. No presigned URLs.
- **DoS.** Per-file size cap on outputs; stream to S3, never buffer whole files.
- **Least privilege.** The assumed role's policy is prefix-scoped (AWS-side, documented; we never
  list bucket root).

## Error handling

Typed errors → DRF envelope. Codes: `bucket_access_denied`, `bucket_not_found`,
`bucket_wrong_region`, `kms_access_denied`, `assume_role_denied`, `prefix_escape`,
`malformed_filename`, `empty_object`, `size_cap_exceeded`, `partial_delivery`, `upstream_error`,
`feature_disabled`. Transient (`upstream_error`, network 5xx, STS-expiry-mid-op) → retry with
backoff + cred refresh; terminal → surfaced cleanly, no silent failure.

## Testing

- **Unit (moto):** credential provider (direct + assume_role refresh-before-expiry), shared
  wrappers (list/get/put/head), parser (valid + malformed + inconsistent-subfolder real cases),
  prefix-escape (`..`, absolute, cross-prefix), idempotency on re-delivery, KMS-denied path,
  partial-delivery rollback.
- **Integration (real test bucket, `direct` mode):** list-in-prefix, ingest a sample XLF, stream
  content, upload 3 outputs same-folder/name, HeadObject-verify, confirm root-list denied.
- **API:** HMAC auth + scope, happy round-trip (ingest→content→outputs), partial-failure, authz
  failure (missing scope), feature-flag-off.
- **Regression:** re-run `apps/s3_ingest`'s 46 tests after the shared-core refactor.

## Deliberately deferred / open

- **Sync ingest (no Celery)** for v1 — fine at ≈tens of files/day; Celery is a later optimization
  if files grow large/slow.
- **Real AssumeRole integration test** — blocked on the test-account trust policy (our
  `asad-imtiaz` finding); unit-tested via moto now, real path verified once Audible/IAM grants land.
- **OQ-8** `.xlsx` naming and **AssumeRole `ExternalId`** — config-ready; confirm before go-live.
- **Out of scope (per source spec):** SNS/EventBridge, priority folder (ST9), genre (ST10),
  XLIFF/MQM semantics, `.xlsx` generation, consumer business logic.
