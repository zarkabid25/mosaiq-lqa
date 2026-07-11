# Audible ↔ Argos AWS Integration — Backend Design

> **Status**: Draft. Pre-implementation. Author: backend.
> **Source of truth for the wire contract**: `Audible Argos AWS Integration Spec.docx` v1.0 (May 2026).
> This document covers **how we implement** that spec inside `mosaiq-lqa-mono/backend`.

---

## 1. Problem

Audible drops localization-source XLF files into a shared S3 bucket they own
(`adbl-lfmt-3pv-argos-prod`) and expects us to:

1. Detect the drop via an SNS subscription on an EventBridge-fed topic.
2. Download the file from the `audible-to-argos/` prefix using **STS AssumeRole** —
   we have no static credentials on their bucket.
3. Publish three lifecycle SNS notifications back to a second topic
   (`file_received`, `project_launched`, `review_start`), each within
   **30 minutes** of the event.
4. After review, upload the completed file back to the `argos-to-audible/` prefix
   using the **identical subfolder/filename** as the source delivery.

The full wire contract — ARNs, IAM policies, event JSON schemas, file naming —
lives in the spec doc. This design is concerned with where the integration
plugs into our codebase, how we manage credentials and SLA, and where state
is persisted.

---

## 2. Goals / non-goals

**Goals**
- Reliable, idempotent ingestion of S3-Created events.
- Hit the 30-minute publish SLA for all three Argos-owned events, with retries
  that don't double-notify.
- Round-trip from S3 download → existing `Job` lifecycle → S3 upload, reusing
  the existing `Job` / `FileUpload` machinery where possible.
- Keep AWS credentials out of source, out of logs, and rotatable without code
  changes.
- Be testable end-to-end against the 4 prod test files listed in the spec.

**Non-goals (this phase)**
- Generalising the design for a second AWS client. The spec is Audible-specific;
  premature abstraction will hurt.
- Supporting non-XLF formats over this channel. Audible only sends XLF.
- Multi-region. Both topics, bucket, and KMS key are `us-east-1`.

---

## 3. What we have vs. what we still need

| Item | Status | Source |
|---|---|---|
| Bucket name, both topic ARNs, role ARN, KMS (SNS) ARN | ✅ | spec §2.2 |
| Argos IAM user ARN (`ArgosDataTeam`) | ✅ | spec §2.2 |
| Argos-side IAM policies (3 JSON blobs) | ✅ ready to attach | spec §6 |
| Role permissions table (S3 + KMS scopes) | ✅ | spec §4.4 |
| File naming convention | ✅ | spec §4.2 |
| All 4 event schemas | ✅ | spec §5.5–5.7 + EventBridge §5.2 |
| **Access keys for `ArgosDataTeam`** | ❌ **blocker** | not in spec |
| Confirmation the 3 IAM policies are actually attached | ❌ **blocker** | not in spec |
| Trust policy on `argosToAudibleRole` (does it trust our user? `ExternalId` required?) | ❌ **blocker** | not in spec |
| Bucket KMS key ARN (only SNS KMS ARN is given) | ❌ | spec §4.4 (mentioned but ARN not listed) |
| SNS subscription protocol decision (email/HTTPS/SQS/Lambda) | ❌ | spec §5.2 lists options, doesn't pick |
| Dev/staging resources | ❌ | only `-prod` listed |

The four ❌ items must be resolved before any integration test runs. They do
not block module/data-model work — see §13 phased rollout.

---

## 4. High-level architecture

```
                Audible AWS                           Our AWS / Backend
        ┌────────────────────────────┐         ┌────────────────────────────┐
        │  s3://adbl-lfmt-3pv-argos- │         │                            │
        │  prod/audible-to-argos/... │         │                            │
        │            │ PutObject     │         │                            │
        │            ▼               │         │                            │
        │  EventBridge → SNS topic   │ ──────► │  SQS queue (our subscriber)│
        │  (outbound)                │         │            │               │
        │                            │         │            ▼               │
        │                            │         │  Celery: ingest_delivery   │
        │  argosToAudibleRole        │ ◄────── │            │               │
        │  (STS AssumeRole target)   │ S3 GET  │            ▼               │
        │                            │         │  Job created + Job model   │
        │                            │         │     references S3 key      │
        │                            │         │            │               │
        │  SNS topic (inbound)       │ ◄────── │  Celery: publish_event     │
        │            ▲               │ Publish │  (file_received, ...)      │
        │  ──────────┘               │         │            │               │
        │  ...later: argos-to-       │         │            ▼               │
        │  audible/ PutObject ───────│ ◄────── │  Celery: upload_completed  │
        │  fires Audible's own       │ S3 PUT  │                            │
        │  EventBridge (we do nothing)         │                            │
        └────────────────────────────┘         └────────────────────────────┘
```

Key shape decisions, expanded in §6–8:
- **SQS** sits between Audible's SNS topic and our workers — durable buffer, native
  retries, native dead-letter queue. We do **not** subscribe Celery or an HTTPS
  endpoint directly.
- **AssumeRole credentials are cached in Redis** with a TTL one minute below the
  STS expiry. All S3 calls go through a `RoleCredentialProvider` that handles
  refresh.
- **A new app, `apps/audible_aws`,** owns the integration. It does *not* extend
  `apps/mqm_audible_apis` — that app handles inbound REST from Audible's internal
  systems; this one handles outbound AWS calls + S3/SNS. Different concerns,
  different security surface.

---

## 5. Module layout

```
backend/apps/audible_aws/
├── apps.py
├── models.py                 # AudibleDelivery, AudibleNotificationLog
├── migrations/
├── services/
│   ├── credentials.py        # RoleCredentialProvider (STS AssumeRole + cache)
│   ├── s3_client.py          # S3 list/get/put wrappers, KMS-aware
│   ├── sns_publisher.py      # Build envelope, sign, publish (3 event types)
│   ├── inbound.py            # Parse EventBridge payload → AudibleDelivery row
│   └── outbound.py           # Upload completed XLF → argos-to-audible/<same>
├── tasks.py                  # Celery: ingest_delivery, publish_event, upload_completed
├── consumers/
│   └── sqs_poller.py         # Long-poll SQS, dispatch to ingest_delivery task
├── management/commands/
│   ├── audible_sqs_consumer.py    # Process to run via supervisord
│   ├── audible_assume_role.py     # Diagnostic: print temp creds
│   └── audible_list_test_files.py # Diagnostic: list the 4 test files
└── tests/
    ├── test_credentials.py        # moto-based
    ├── test_s3_client.py          # moto-based
    ├── test_sns_publisher.py      # moto-based
    ├── test_inbound.py            # JSON fixture from spec §5.2
    └── test_outbound.py           # Round-trip path
```

**New requirements:** `boto3`, `botocore`, `moto[s3,sns,sqs,sts,kms]` (dev only).

**New settings keys** (all in `config/settings/base.py`, read from env):

```python
AUDIBLE_AWS_REGION = "us-east-1"
AUDIBLE_AWS_BUCKET = "adbl-lfmt-3pv-argos-prod"
AUDIBLE_AWS_ROLE_ARN = "arn:aws:iam::011827427120:role/argosToAudibleRole"
AUDIBLE_AWS_INBOUND_SNS_TOPIC = "arn:aws:sns:us-east-1:011827427120:adbl-lfmt-3pv-argos-to-audible-notifications-prod"
AUDIBLE_AWS_OUTBOUND_SNS_TOPIC = "arn:aws:sns:us-east-1:011827427120:adbl-lfmt-3pv-audible-to-argos-notifications-prod"
AUDIBLE_AWS_SNS_KMS_KEY_ARN = "arn:aws:kms:us-east-1:011827427120:key/92426835-4bb2-4f82-9689-a571f6075303"
AUDIBLE_AWS_OUR_SQS_QUEUE_URL = ""  # filled after we create the queue
AUDIBLE_AWS_STS_EXTERNAL_ID = ""    # set if Audible requires one
AUDIBLE_AWS_SESSION_NAME = "argos-lmft-prod"
```

`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (for `ArgosDataTeam`) come from the
existing secrets store — never committed.

---

## 6. Data model

Two new tables. We deliberately do *not* alter `Job` or `FileUpload` — the
integration owns its own delivery records and points to the resulting `Job` via FK.

### 6.1 `AudibleDelivery`

One row per S3 object key delivered into `audible-to-argos/`. Lifecycle states
mirror the four notifications Argos sends; **the row also records the inbound
EventBridge receipt** so we have a complete audit trail.

| Field | Type | Purpose |
|---|---|---|
| `id` | bigserial | PK |
| `uuid` | char(8) | Public id (existing nanoid convention) |
| `s3_key` | text, unique | Full S3 key — used everywhere as the correlation id |
| `s3_etag` | text | From EventBridge payload — used for dupe detection |
| `s3_version_id` | text, nullable | From EventBridge payload — dupe detection |
| `s3_size` | bigint | From EventBridge payload — sanity-check download |
| `locale_pair` | text | Parsed from path (e.g. `en-US_es-419`) |
| `title_name` | text | Parsed from path (e.g. `AT-Fault--footnotes`) |
| `audible_job_id` | text | Parsed ULID from filename (e.g. `01KRC8FDXHE...`) |
| `received_at` | timestamptz | When EventBridge said the file landed |
| `picked_up_at` | timestamptz, nullable | When we successfully downloaded it |
| `job` | FK Job, nullable | The localization job we created |
| `project_id_external` | text, nullable | Argos's `ADBL-2026-05-0042`-style ref returned in event 3 |
| `estimated_delivery_at` | timestamptz, nullable | Event 3 field — computed from word count |
| `review_started_at` | timestamptz, nullable | Event 4 timestamp |
| `completed_at` | timestamptz, nullable | When we uploaded the return file |
| `state` | enum | `received → picked_up → project_launched → review_started → completed → failed` |
| `failure_reason` | text, nullable | Latest exception message if state=`failed` |
| `created_at` / `updated_at` | timestamptz | |

`(s3_key, s3_etag, s3_version_id)` is the **idempotency key** — see §9.

### 6.2 `AudibleNotificationLog`

One row per **published** SNS notification. Append-only, queried for SLA
debugging and replay.

| Field | Type | Purpose |
|---|---|---|
| `id` | bigserial | PK |
| `delivery` | FK AudibleDelivery | |
| `event_type` | enum | `file_received` / `project_launched` / `review_start` |
| `published_at` | timestamptz | |
| `sns_message_id` | text | Returned by SNS — for support tickets |
| `payload` | jsonb | Exact JSON we sent (post-redaction) |
| `attempt_count` | int | 1 for first try; >1 for retries |

We keep this as a separate table (rather than columns on `AudibleDelivery`)
because retries matter for the 30-minute SLA audit — multiple attempts produce
multiple rows.

---

## 7. Inbound flow (Audible → Argos)

```
EventBridge → SNS topic → SQS queue (ours) → SQS poller (mgmt cmd) →
  Celery: audible_aws.tasks.ingest_delivery →
    1. parse + idempotency check       (skip if (key, etag, version_id) seen)
    2. AudibleDelivery row (state=received)
    3. AssumeRole → S3 GetObject       (RoleCredentialProvider, cached)
    4. write file bytes via existing FileUpload machinery
    5. create Job (existing service)
    6. state=picked_up, picked_up_at=now
    7. publish_event.delay(delivery_id, 'file_received')
    8. on project creation hook:  publish_event.delay(..., 'project_launched')
    9. on review start hook:      publish_event.delay(..., 'review_start')
```

The hooks at steps 8–9 wire into the existing `Job` lifecycle. Two signals
suffice — we don't need a workflow engine. Both signals look up the
`AudibleDelivery` row by `job_id`; if none exists, the job didn't come from
Audible and the hook is a no-op.

---

## 8. Outbound flow (Argos → Audible)

```
Job marked "delivered" (existing workflow) →
  audible_aws.tasks.upload_completed.delay(job_id) →
    1. Look up AudibleDelivery for job. If none, no-op (not an Audible job).
    2. Derive target key:
         delivery.s3_key.replace("audible-to-argos/", "argos-to-audible/")
    3. AssumeRole → S3 PutObject (SSE-KMS auto-applied by bucket policy)
    4. Verify via HeadObject — bytes round-tripped.
    5. AudibleDelivery.state = completed, completed_at = now.
    6. No notification publish — Audible's EventBridge picks up the upload
       (per spec §5.1 — events 1 & 5 are Audible-owned).
```

If step 3 fails the task retries with exponential backoff up to 6 attempts; if
all 6 fail, `state=failed` and we page on-call (existing alerting).

---

## 9. Critical design decisions

### 9.1 Subscriber: SQS, not direct SNS-to-HTTPS or SNS-to-Lambda

| Option | Pros | Cons |
|---|---|---|
| **SNS → SQS → Celery (chosen)** | Native durable buffer; 14-day retention if we fall behind; built-in DLQ; idempotency via SQS message dedup; replays from DLQ are trivial; we own the consumer schedule | One more AWS resource to manage; ~milliseconds extra latency (well within 30-min SLA) |
| SNS → HTTPS → Django endpoint | No new AWS infra | Must expose a public HTTPS endpoint; must implement SNS subscription confirmation; backpressure handling is on us; outage = lost notifications |
| SNS → Lambda → our API | Could pre-process | Cross-account Lambda permissions are fiddly; we'd still need our own queue downstream; deploy story doesn't fit our stack |
| SNS → email | Trivial setup | Not machine-parseable; spec lists it as an option but it's clearly a fallback |

**Recommendation: SQS.** We deploy a private SQS queue in our AWS account, ask
Audible to subscribe its ARN to their outbound topic, and consume via a Django
management command running under supervisord. The command is a thin
`recv → enqueue Celery task → delete message` loop — Celery owns the actual
work. If the worker is down, messages remain in SQS.

### 9.2 STS credentials: cached in Redis, refreshed on the read path

The spec says credentials live 1 hour. We cache the response in Redis under
`audible_aws:sts_creds` with TTL = (Expiration − 60s). Reads:

```python
def get_credentials() -> Credentials:
    cached = redis.get(KEY)
    if cached:
        return Credentials.from_json(cached)
    creds = sts.assume_role(...)
    redis.set(KEY, creds.to_json(), ex=ttl_seconds(creds))
    return creds
```

A simple file/process-local lock around the refresh avoids the thundering-herd
on cache miss. The cache is single-key (one role, one session) so a `SETNX`-based
lock with a 5s timeout is enough — no distributed lock library needed.

We deliberately **don't** rely on boto3's built-in `AssumeRoleProvider` caching,
because that caches in the process and we have multiple Celery workers + a web
process that all benefit from sharing. (We can keep `AssumeRoleProvider` as a
secondary in-process layer.)

### 9.3 Idempotency

Audible's EventBridge can re-deliver. SQS itself can re-deliver. Both can be
handled with one rule:

> **`(s3_key, s3_etag, s3_version_id)` is the natural key.**
> `ingest_delivery` does a `get_or_create` on this triple. If the row already
> exists and is `state >= picked_up`, the task is a no-op and ACKs the SQS
> message.

The `s3_etag` differs across re-uploads of the same key (Audible would have to
replace the file). The `s3_version_id` differs across S3 versions if the bucket
has versioning. Both are present in the EventBridge payload (spec §5.2).

### 9.4 The 30-minute SLA

Three Argos events, each `published_at - <trigger_at> < 30 min`.

- `file_received`: published from inside `ingest_delivery` as the last step.
  Trigger is `received_at` from EventBridge. SLA budget is generous since the
  download is the only thing between.
- `project_launched`: published from a post-save signal on `Job` when
  `current_step` transitions to a "project exists" state. Trigger is the job
  creation timestamp.
- `review_start`: published from the existing stage-transition machinery when
  the first review stage starts. Trigger is the stage's `started_at`.

Each `publish_event` Celery task has:
- `max_retries=4`, exponential backoff starting at 30s (cumulative ≈ 8 minutes —
  still inside the SLA),
- `acks_late=True`,
- on each attempt, **before publishing**, checks for an existing successful
  `AudibleNotificationLog` row for that `(delivery, event_type)` pair and short-
  circuits if found.

If a task exhausts retries we page on-call and the delivery row goes `failed`.
We do not auto-retry beyond that — the cause is almost certainly an IAM/KMS
issue that needs human action.

### 9.5 KMS

Both the SNS topic and (probably) the bucket are KMS-encrypted. The Argos-side
`AllowAudibleKMS` policy (spec §6.3) only lists the **SNS** key ARN. If the
bucket uses a different KMS key (we still need to confirm), we'll need a second
KMS policy entry. boto3 handles bucket SSE-KMS transparently on
`GetObject`/`PutObject` — we just need the IAM grant.

---

## 10. Configuration and secrets

| Setting | Source | Notes |
|---|---|---|
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | secrets manager | `ArgosDataTeam` user. **Not** committed. Rotated quarterly. |
| `AUDIBLE_AWS_*` ARNs and bucket name | `config/settings/*.py`, env-overridable | Same across all envs until Audible gives us a non-prod tier. |
| `AUDIBLE_AWS_OUR_SQS_QUEUE_URL` | env | Our queue, in our account. |
| `AUDIBLE_AWS_STS_EXTERNAL_ID` | secrets manager if required | Open question — see §3. |

The existing `apps/common/cipher.py` Fernet pattern is for application-level
encrypted-at-rest fields (e.g. provider API keys); raw AWS credentials are
handled by the deployment's normal secret store (env vars, AWS Secrets Manager,
etc.) — not encrypted in our DB. Keeping the secret-handling pattern uniform
with the rest of the platform.

---

## 11. Observability

- **Structured logs** under logger `audible_aws.*` with `s3_key` as the
  always-present correlation id.
- **Metrics** (existing Prometheus/StatsD setup, whichever we use):
  - `audible_aws.ingest.success` / `.failure`
  - `audible_aws.publish.<event_type>.latency_seconds` — measured from trigger
    to SNS ack, so we can alarm on approaching 30-min SLA.
  - `audible_aws.assume_role.cache_hit_ratio`
  - `audible_aws.sqs_queue.backlog` — from a periodic Celery beat task that calls
    `GetQueueAttributes`.
- **Alerts**:
  - any `AudibleDelivery` in `state=failed` for >5 min,
  - SQS backlog >50 for >10 min,
  - publish latency p95 >20 min.
- **Dashboard**: a deliveries-by-state table on the existing ops dashboard; one
  row per delivery in the last 30 days, click-through to the notification log.

---

## 12. Testing strategy

Three layers:

1. **Unit tests with `moto`** — every service in `apps/audible_aws/services/`.
   Covers credential refresh, S3 read/write, SNS publish-with-KMS, EventBridge
   payload parsing, naming-convention parsing, idempotency.
2. **Integration test with the 4 prod test files** — single management command
   `audible_aws_smoke` that:
   - calls AssumeRole,
   - lists `audible-to-argos/`,
   - downloads each of the 4 known test files,
   - publishes one synthetic `file_received` to inbound SNS using a fake key
     in a `--dry-run` flag (so we don't pollute Audible's correlation),
   - **with** `--live`, runs the full round-trip on `AT-Fault--footnotes` only.
3. **Contract test** — JSON fixtures pulled directly from spec §5.2 / §5.5–5.7;
   we assert our payload-builder produces byte-identical output.

CI runs (1) and (3). (2) runs from a dev workstation under supervision; not
automated until we have a non-prod bucket.

---

## 13. Phased rollout

Three milestones, deliberately ordered so the credential-blocked work is last.

### Phase A — Module + tests, no AWS contact (1 sprint, **unblocked**)
- Create `apps/audible_aws/` with models, migrations, all services, all Celery
  tasks, and full `moto` test coverage.
- Wire the `Job` lifecycle hooks for events 3 and 4 (behind a feature flag
  `AUDIBLE_AWS_ENABLED=False`).
- Add the management commands but make them refuse to run unless the flag is on.

### Phase B — Diagnostic round-trip, requires creds (a few days, **blocked**)
Once items 1–4 in §3 are resolved:
- Run `audible_assume_role` to confirm AssumeRole works.
- Run `audible_list_test_files` to confirm `ListBucket`/`GetObject`.
- Run `audible_aws_smoke --dry-run` end-to-end. No SNS publish to Audible yet.

### Phase C — SQS subscriber + production cutover
- Provision our SQS queue, ask Audible to subscribe its ARN to their outbound
  topic.
- Start the `audible_sqs_consumer` management command under supervisord.
- Flip `AUDIBLE_AWS_ENABLED=True`.
- Monitor the first real delivery end-to-end; verify all three notifications
  arrive within SLA in Audible's correlation log.

---

## 14. Open questions (track in tickets, not here)

1. **External-Id requirement for AssumeRole** — ask Audible's AWS team.
2. **Bucket KMS key ARN** — confirm same as SNS key, or get the bucket-specific ARN.
3. **`project_id` semantics** — the spec hint says it'll always be the same; we
   need a definite answer before deciding whether to compute it per-delivery or
   per-tenant. Best guess: per-delivery, `ADBL-{YYYY}-{MM}-{NNNN}`.
4. **`estimated_delivery` formula** — 6500 words/working day; calendar/timezone/
   holiday rules need to be locked.
5. **Retention on `argos-to-audible/`** — we have `DeleteObject`; spec doesn't say
   when to use it. Recommendation: delete on `Job.archived_at` + 30 days, same
   policy as the existing soft-archive.
6. **Dev/staging bucket** — request from Audible. Until then, Phase B uses the
   4 prod test files which are explicitly there for this purpose.
7. **Where do credentials live in prod** — Secrets Manager, env var via our
   existing deployment pipeline, or instance profile? Defaults to whatever the
   rest of the platform uses; flag for SRE if this needs a fresh decision.

---

## 15. Why this design and not the alternatives

- **Why a new app, not `apps/mqm_audible_apis`?** That app authenticates *Audible
  calling us* via MAH-v1 HMAC; this is *us calling AWS*. Different threat model,
  different SDK, different test infra. Co-locating would couple two unrelated
  failure modes.
- **Why SQS over direct HTTPS subscription?** Backpressure and durability. With
  HTTPS, a single outage during a delivery burst loses notifications; with SQS
  they sit in the queue for up to 14 days.
- **Why cache STS in Redis instead of relying on boto3's process cache?** We
  have multiple worker processes (web + several Celery workers). Sharing the
  cache cuts STS calls by ~Nx where N is process count, and keeps us well below
  any AssumeRole rate limit.
- **Why a separate `AudibleNotificationLog`?** Multiple publish attempts per event
  is the rule, not the exception, when chasing a 30-minute SLA with retries.
  Flat columns on `AudibleDelivery` would lose retry history; a separate table is
  the right shape and stays append-only.
