# MosAIQ-LQA Backend — CLAUDE.md

> **Purpose**: Complete context document for AI-assisted development of the MosAIQ-LQA Django backend. Read this before touching any backend code.

---

## What Is This Product?

**MosAIQ-LQA** is a **Language Quality Assurance (LQA) platform** that combines dual AI agents with a multi-stage human review workflow to analyze and score translation quality. It processes uploaded translation files (XLSX, CSV, XLIFF variants), runs them through two AI agents that detect MQM (Multidimensional Quality Metrics) errors, then routes segments through up to four human review stages before producing a scored quality report.

The paying customers are translation agencies and localization teams who need objective, auditable quality scores for translated content.

---

## Recent Major Features (read first if you've been away)

| Feature | Where | Read |
|---|---|---|
| **Public identifiers (`uuid` + `slug`)** — 10 models gained an 8-char base62 nanoid `uuid` exposed alongside the integer `id`; Client / Project / Job / FileUpload also gained a `slug` (`{slugified-name}-{uuid}`). Integer `id` is unchanged, so the frontend is untouched. Generation lives in `save()` overrides; one management command (`backfill_identifiers`) populates existing rows via `bulk_update` (signal-bypass, intentional). | [`apps/common/identifiers.py`](apps/common/identifiers.py), [`apps/common/management/commands/backfill_identifiers.py`](apps/common/management/commands/backfill_identifiers.py) | this CLAUDE.md §"Public Identifiers (uuid + slug)" |
| **Translation Memory ("References")** — client-scoped TM upload (XLSX, two-column pick: source + edited_target). Two-layer AI integration: (1) pre-AI prompt injection of TM rows whose source appears in the file, (2) post-AI suppression of AI errors whose `(source, target)` exact-matches a TM `(source, edited_target)` row. Soft-flag with audit trail (`error_N_is_tm_suppressed` + FK to TM entry + timestamp). Per-job report at `logs/tm_suppression.log`. | [`apps/translation_memory/`](apps/translation_memory/), [`apps/lqa/tasks.py`](apps/lqa/tasks.py) (sync call site) | this CLAUDE.md §"Translation Memory (References)" |
| **Bulk file merger** — combine N already-uploaded files of the same extension into one. Supports `.csv` / `.xlsx` / `.xliff` / `.mqxliff`. Source files are soft-archived (kept for 30 days, then bytes reclaimed). | [`POST /api/lqa/file-upload/merge/`](apps/lqa/views.py) | [`documents/file-merge/README.md`](../documents/file-merge/README.md) |
| **Bulk upload v2** — strict per-file validation, partial success allowed. | [`POST /api/lqa/file-upload/bulk/`](apps/lqa/views.py) | [`documents/file-upload/README.md`](../documents/file-upload/README.md) |
| **Vendor review workflow rules** — locked-everywhere filter, per-error visibility cascade, R2 auto-skip, arbitrator escalation eligibility. **Subtle and easy to break** — read the full doc before changing anything in R1/Translator/R2/Arbitrator views. | [`apps/lqa/views.py`](apps/lqa/views.py), [`apps/lqa/serializers.py`](apps/lqa/serializers.py), [`apps/lqa/services/stage_completion_service.py`](apps/lqa/services/stage_completion_service.py) | [`documents/vendor-full-flow/README.md`](../documents/vendor-full-flow/README.md) |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | Django 5.2 + Django REST Framework |
| Database | PostgreSQL |
| Cache / Broker | Redis 7 |
| Task Queue | Celery (MUST use `--pool=threads` — asyncio inside tasks) |
| Auth | `djangorestframework-simplejwt` (access + refresh + blacklist) |
| AI Providers | OpenAI SDK, Anthropic SDK, Google Generative AI SDK |
| File Processing | openpyxl, pandas, lxml |
| Fuzzy Matching | python-Levenshtein, RapidFuzz |
| API Docs | drf-yasg (Swagger at `/api/swagger/`) |
| Encryption | Custom Fernet cipher (`apps/common/cipher.py`) |

---

## Repository Layout

```
backend/
├── config/                   # Django project config
│   ├── settings/             # base.py, development.py, production.py
│   ├── urls.py               # Root URL router
│   └── celery.py             # Celery app + signals
├── apps/
│   ├── authentication/       # Login, register, MS OAuth, password reset
│   ├── users/                # CustomUser, roles, invitations
│   ├── clients/              # Client orgs, ClientProfile, CustomerUser,
│   │                         #   analytics dashboard (views_analytics.py)
│   ├── projects/             # Project container for jobs
│   ├── jobs/                 # Job CRUD, wizard, start service, undo, logs
│   ├── lqa/                  # Core AI pipeline + all review stages + cost est.
│   │   ├── processors/v2/    # GenericFileParser + file_merger.py (bulk-upload + merge)
│   │   ├── services/file_parser_service_v2.py     # bulk-upload orchestration
│   │   └── services/file_merger_service.py        # merge orchestration
│   ├── quality/              # QualityFramework, scoring, snapshots
│   ├── languages/            # Language pairs (code, direction, region)
│   ├── documents/            # File/document storage
│   ├── ai_providers/         # AIProvider (encrypted keys) + ModelPricing
│   ├── vendors/              # Vendor profiles + notifications
│   ├── style_guide/          # StyleGuideConfig upload + AI extraction
│   ├── term_base/            # TermBaseConfig + TermBaseEntry, fuzzy match
│   ├── translation_memory/   # TM config + indexed entries; pre-AI prompt
│   │                         #   injection + post-AI error suppression
│   └── common/               # Shared: middleware, pagination, decorators,
│                             #         permissions, cipher, exceptions,
│                             #         ai_model_config (reads ai_models.yml)
├── ai_models.yml             # Available models per provider (source of truth)
├── manage.py
├── requirements.txt
├── Dockerfile
├── entrypoint.sh             # Django web server
└── entrypoint-celery.sh      # Celery worker (threads pool)
```

---

## Django Apps — What Each Does

### `authentication`
Login (`POST /api/token/`), token refresh, logout (blacklist), password forgot/reset, Microsoft OAuth init + callback. Uses `DualUserJWTAuthentication` — a custom authenticator that resolves both `CustomUser` (internal staff) and `CustomerUser` (client-facing users) from the same JWT.

### `users`
`CustomUser` model (extends `AbstractBaseUser`). Fields: email, role, status, invite fields. Roles: `admin`, `project_manager`, `linguist`. Handles user invitations and role management.

### `clients`
`Client` (organization), `ClientProfile` (user ↔ client M2M), `CustomerUser` (client portal user — separate from CustomUser). Clients own term bases, style guides, quality frameworks, and jobs. Also hosts the **analytics dashboard** (`views_analytics.py` + `services/analytics_service.py`) — summary, error-breakdown, quality-trend, risk-matrix, insights, jobs-efficiency, filters endpoints.

### `projects`
`Project` — a container grouping related jobs. Has source/target language pairs, client FK, created-by user FK. Lightweight; most logic lives in `jobs`.

### `jobs`
**Central hub.** `Job` model has 40+ fields. Also `JobAgentConfig` (per-job agent overrides) and `JobLog` (event log). Manages the 7-step creation wizard (with draft persistence), AI processing lifecycle (start/stop/resume/restart/cancel), undo/revert, team assignment, and per-job processing reports/logs. Key services: `JobStartService`, `UndoService`, `JobLogManagementService`, `JobProcessingLogger`, `TermBaseMatchingService`.

### `lqa`
**The brain.** Contains:
- `LQASession`, `LQASegment`, `LQAConfiguration`, `LQAFileProcessing`, `LQATermMatch`, `LQALog`
- `AIProcessingResult`, `AIProcessingJob`, `AIProcessingQueue`, `FailedAIProcessing`
- `FirstReview`, `Translation`, `Reviewer2`, `Arbitrator` (review stage models)
- All LLM provider integrations (`apps/lqa/llm/` — `base_provider`, `openai_provider`, `anthropic_provider`, `gemini_provider`, `provider_factory`)
- All file parsers (`apps/lqa/processors/` — `xlsx`, `csv`, `xliff`, `mqxliff`, `sdlxliff`, `xtmxliff`)
- All business-logic services (`apps/lqa/services/`)
- `Prompt` + `PromptHistory` (versioned system/user prompts, Redis-cached)
- Cost estimation endpoints (pre-job estimate + per-job actual)

### `quality`
`QualityFramework` — client-owned config (severity weights, scoring model, pass threshold). `JobQualitySnapshot` — frozen copy of framework at job creation (immutable, survives framework edits). `QualityResult` — computed score per stage (WEP, EPT, score_percent, is_pass).

### `languages`
Lookup table: `Language` (code, native_name, direction LTR/RTL, region). Loaded via `import_languages` management command.

### `documents`
Generic file/document storage used by style guides and term bases.

### `ai_providers`
`AIProvider` — stores provider name, API key (Fernet-encrypted), `is_exceeded` quota flag. Decrypted on demand at task execution time. One provider record per provider type (unique).
`ModelPricing` — per-model input/output/cache costs (per 1M tokens), context window, max output tokens. Synced daily from LiteLLM via Celery beat task `update_model_pricing` (see `services/pricing_service.py`, `management/commands/setup_pricing_task.py`).

### `vendors`
Vendor profiles for external linguists. Tracks assignments and sends notifications when work is assigned.

### `style_guide`
`StyleGuideConfig` — client uploads a style guide file; an AI extraction task parses it into structured rules used during LQA processing.

### `term_base`
`TermBaseConfig` + `TermBaseEntry` (source term, target term, context). Fuzzy matching against segment source text using Levenshtein/RapidFuzz with configurable threshold (default 85%).

### `translation_memory`
`TranslationMemoryConfig` (Client-scoped, language-pair-scoped) → `TranslationMemoryEntry` (one row per `(source_normalized, edited_target_normalized)` pair, indexed for fast `IN (...)` lookups). `JobTranslationMemory` is the one-to-one job linkage (mirrors `JobTermBase` / `JobStyleGuide`). The app provides two AI-pipeline integrations: **Layer 1** — pre-AI prompt context (filtered by file overlap), **Layer 2** — post-AI error suppression with audit trail on `AIProcessingResult`. See "Translation Memory (References)" below.

### `common`
Shared infrastructure:
- `StandardResponseMiddleware` — request ID injection, response envelope
- `SoftDeleteModel` — base mixin (see Soft Delete section)
- `SoftDeleteManager` / `AllObjectsManager`
- `StandardPagination` — 20 items/page default
- Role-based permission classes
- Custom exception classes + handler
- `cipher.py` — Fernet encrypt/decrypt

---

## Core Domain Concepts

### MQM Error Model
Each segment can have **up to 3 errors**. Each error has:
- **Category**: 7 categories, 24 subcategories total — see [`documents/mqm-taxonomy/README.md`](../documents/mqm-taxonomy/README.md) for the full list, where each value is hardcoded (6 places), and the round-trip from prompt → AI → DB → FE dropdown.
- **Severity**: Critical, Major, Minor, Neutral (fixed; weights per severity are configurable on `QualityFramework.severity_weights` JSON)
- **Affected text**: source span or target span
- **Edited target**: Agent 1's corrected version

> **Storage format**: backend joins category + subcategory as `"Category/Subcategory"` (e.g. `Accuracy/Mistranslation`) before writing to `AIProcessingResult.error_N_category`. Fields are `CharField(max_length=100)` with **no Django `choices`** — taxonomy is enforced by the prompt, not the schema.

### Quality Scoring
Scoring is framework-driven. The `PERCENTAGE` model (only active one — EPT is disabled) computes:
```
WEP = sum(severity_weight × error_count)
score_percent = max(0, 100 - (WEP / normalization_factor))
is_pass = score_percent >= pass_threshold
```
Normalization options: PER_1000_WORDS, PER_100_SEGMENTS, NONE.

### Job Lifecycle States
```
draft → created → ai_processing → ai_completed
     → first_review → translation_review → second_review → arbitration
     → completed
```
Stages are skippable if no team member assigned for that role.

---

## AI Processing Pipeline (Critical Path)

### Dual-Agent Flow
```
Segment batch
    → Agent 1 (provider1): find MQM errors, return edited_target + error_list
    → Agent 2 (provider2): validate Agent 1 findings → accept/edit/reject
    → Store AIProcessingResult
    → Update LQASegment with final errors
```

### Concurrency Model
- **Semaphore**: hardcoded `asyncio.Semaphore(20)` — 20 concurrent AI calls max
- **Batching**: OpenAI=50 segments/batch (1s delay), Anthropic=5 (2s delay), Gemini=8 (1.5s delay)
- **Celery pool**: MUST be `--pool=threads` — `asyncio.gather` inside tasks is incompatible with multiprocessing pool
- **Connection cleanup**: `task_prerun` closes stale DB connections; `task_postrun` closes all (required for threads pool)

### Checkpoint & Resume
- **Redis primary**: checkpoint written per segment (`lqa:checkpoint:<session_id>`)
- **DB fallback**: `a1_checkpoint` / `a2_checkpoint` fields on `LQASession` (note: currently never written, only read from Redis)
- On resume: load from Redis key; if missing, fall back to DB; if missing, start from 0

### Stop/Resume/Restart/Cancel
- **Stop**: sets `AIProcessingJob.status = 'stopped'`; worker checks flag before each batch
- **Resume**: loads checkpoint, continues from last saved position
- **Restart**: deletes all `AIProcessingResult` for session, resets checkpoint, starts fresh
- **Cancel**: removes from `AIProcessingQueue`, sets status = 'cancelled'

---

## Human Review Workflow

Five stages in order (all optional except AI):
```
AI Processing → First Review (Reviewer1) → Translation Review (Translator)
             → Second Review (Reviewer2) → Arbitration (Arbitrator) → Done
```

### Per-Stage Behavior

| Stage | Model | Can Edit | Can Comment | Escalates To |
|-------|-------|----------|-------------|--------------|
| FirstReview | `FirstReview` | Yes | Yes | Translator |
| Translation | `Translation` | **No** | Yes | Reviewer2 |
| Reviewer2 | `Reviewer2` | Yes | Yes | Arbitrator |
| Arbitrator | `Arbitrator` | Yes | No | — (final) |

Each review model has `action_1`, `action_2`, `action_3` fields (per error slot: accept/reject/edit) plus corresponding `rationale_1/2/3` and `edited_target_1/2/3`.

Stages are auto-skipped if no user is assigned that role on the job.

---

## Vendor Review Workflow — Rules & Edge Cases

> **Read [`documents/vendor-full-flow/README.md`](../documents/vendor-full-flow/README.md) before touching any review-stage view, serializer, or stage-completion logic.** The rules below are subtle and easily broken.

### Universal action convention (NON-OBVIOUS — memorize this)

| Code value | Meaning | Mental model |
|---|---|---|
| `action='accept'` | "**No** error here" — `is_error=False`. Error is **removed** from the final result. | "AI was wrong, drop it." |
| `action='reject'` | "**Yes**, there IS an error" — `is_error=True`. Error is **kept** in the final result. | "AI was right, keep it." |
| `action='edit'`   | Error stays, but the reviewer modified its category / severity / target text. Available at R1, R2, Arbitrator. **NOT** at Translator. | "Yes, an error, but here's a corrected version." |
| `action='pending'` | Stage hasn't decided yet. | "Open." |

The translator UI says **"Agree"** for accept and **"Disagree"** for reject. R2 UI says **"Adopt Translator"** (accept) and **"Hold Decision"** (reject). Users colloquially say "remove" / "keep" / "discard" / "lock" — the table in [vendor-full-flow §0](../documents/vendor-full-flow/README.md) maps every alias.

### Stage routing rules (canonical)

| From | Forwards iff | Implemented by |
|---|---|---|
| R1 → Translator | `FirstReview.action ∈ {accept, edit}` (segment-level) | `StageCompletionService.complete_first_review_stage` |
| Translator → R2 | `Translation.action == 'reject'` (segment-level — at least one per-error reject) | `StageCompletionService.complete_translation_stage` |
| R2 → Arbitrator | `_reviewer2_eligible_for_arbitrator(r2)` — **R2 edited** OR has at least one **fresh** per-error reject (a reject on a slot R1 had not already locked) | `StageCompletionService.complete_reviewer2_stage` |
| Arbitrator → done | always | — |

A pure-inherited reject at R2 (every `R2.action_n='reject'` is on a slot where `FR.action_n='reject'`) does **NOT** escalate. It's the same lock R1 set; nothing fresh to arbitrate.

### Locked-everywhere filter (the most-broken rule)

**Function:** `_translator_locked_all_errors(translation)` in [`apps/lqa/views.py`](apps/lqa/views.py).

A segment is "locked-everywhere" when every populated error slot has been resolved before R2 sees it:
- R1-locked (`FR.action_n='reject'`) — already final
- Translator-removed (`Translation.action_n='accept'`) — already final
- R1-resolved (`FR.action_n='accept'`) when R1 also locked something elsewhere on the segment

Locked-everywhere segments are:
- **Hidden from the R2 list endpoint.**
- **Excluded** from the actionable count in the R2 list response (so the FE doesn't say "12 segments" when only 2 need work).
- **Excluded** from every count surface that powers vendor UX: `segments-index/<job_id>/`, `my-jobs`, `my-completed-jobs`, vendor active-jobs, R2 notifications. The shared helper `_locked_everywhere_segment_orders(job)` returns the set of `segment_order` values to subtract everywhere.

Edge cases that re-broke this filter in past iterations:

1. **Mixed R1-rejected + translator-removed slots**: segment 5 has R1 reject on slot 1 and translator accept on slot 2 — must be hidden.
2. **Translator's "resurrection"**: R1 accepted slot 1, translator rejected slot 1. **Not** locked-everywhere — fresh translator disagreement, R2 must see it.
3. **R1 partial-lock with translator pending**: if R1 locked any slot AND every other slot is either R1-resolved or AI-empty, treat translator-pending as "translator inherited the lock pattern" and consider locked-everywhere.

### Per-error visibility in R2's response

When a segment reaches R2, **every slot the AI populated is rendered** — gated
by `_slot_has_ai_data` (truthy `get_final_error_N_category`). Each slot also
carries `error_N_is_actionable` (`_translator_disputed`) so the FE renders
non-actionable slots as read-only context.

| `FR.action_n` | `Translation.action_n` | Shown? | `is_actionable` | `is_error` |
|---|---|---|---|---|
| `reject` (R1-locked) | any | ✅ read-only | `False` | `True` (R1 kept it) |
| not `reject` | `reject` (fresh disagreement) | ✅ actionable | `True` | `None` (pending) |
| not `reject` | `accept` (translator removed) | ✅ read-only | `False` | `False` |
| not `reject` | `pending` + segment `reject` | ✅ actionable (legacy) | `True` | per `error_action_to_is_error` |
| (slot has no AI data) | — | ❌ hidden | `False` | `None` |

Implemented in `apps/lqa/serializers.py` on `Reviewer2ListSerializer`. The
sidebar segment-list endpoint (`segments-index`) still uses the
"actionable-only" `_slot_visible_to_r2` count for the chip badge — those
counts are intentionally narrower than what the pane renders.

### Per-error visibility in the Arbitrator's response

The Arbitrator follows the same pattern (`ArbitratorListSerializer` in
`apps/lqa/serializers.py`). Visibility gated by `_has_final_error_slot`,
actionability gated by `_arbitrator_should_see`.

| `FR.action_n` | `Reviewer2.action_n` | Shown? | `is_actionable` | `is_error` |
|---|---|---|---|---|
| `reject` (R1-locked) | any | ✅ read-only | `False` | `True` (R1 kept it) |
| not `reject` | `edit` | ✅ actionable | `True` | `False` (post-edit) |
| not `reject` | `reject` (fresh) | ✅ actionable | `True` | `None` (pending) |
| not `reject` | `accept` | ✅ read-only | `False` | `False` |
| not `reject` | `pending` + R2 escalates | ✅ actionable (legacy) | `True` | per `error_action_to_is_error` |
| (slot has no AI data) | — | ❌ hidden | `False` | `None` |

### Auto-skip & auto-resolve

- **R2 stage auto-skip:** if every R2 segment is locked-everywhere (zero actionable), the R2 list endpoint server-side calls `StageCompletionService.complete_reviewer2_stage` and the user never sees the empty queue.
- **Placeholder R2 row auto-resolve:** when a Translation row exists but no `Reviewer2` row does, `_maybe_auto_resolve_reviewer2` (in `apps/lqa/views.py`) creates a placeholder row that mirrors the inherited state — keeps stage transitions deterministic.
- **Arbitrator stage auto-skip:** if no R2 row is `_reviewer2_eligible_for_arbitrator`, the stage skips entirely.
- **By-segment fallback:** the R2 by-segment endpoint, when asked for a locked-everywhere segment, returns the next non-locked segment instead of 404. Prevents stale FE links from breaking.

### Translator FE quirk to know about

The translator UI **only** POSTs `{action, comment}` segment-level — no per-error data. The backend infers per-error state by combining `Translation.action` with R1's lock pattern. Don't change the translator endpoint to require per-error data without updating the FE.

### Test invariants

When changing any review-stage code, eyeball these scenarios manually before pushing — they cover most regressions:

1. **3 errors, all R1-locked** → Translator skips, R2 doesn't see segment, no arbitrator escalation.
2. **3 errors, mixed R1 (lock + accept + pending), translator accepts the pending one** → locked-everywhere, R2 doesn't see it.
3. **R1 accepts all 3, translator rejects 1** → R2 sees segment with only the rejected slot visible.
4. **R1 accepts all 3, translator rejects 2, R2 accepts both** → no arbitrator escalation.
5. **R1 accepts all 3, translator rejects 1, R2 rejects with a comment** → fresh R2 reject → arbitrator escalates.
6. **R1 locks 1, accepts 2, translator rejects 2, R2 edits 2** → arbitrator escalates (R2 edit always escalates).
7. **R2 reject on R1-locked slot only (purely inherited)** → no arbitrator escalation.

### Count consistency

If you add a new endpoint that exposes a job-level count to a vendor (e.g. "X segments to review"), it MUST exclude locked-everywhere segments. Use `_locked_everywhere_segment_orders(job)` and subtract — don't recompute the filter inline.

---

## File Parsing

**Supported formats:**
- `.xlsx` — OpenPyXL
- `.csv` — pandas
- `.xliff`, `.mqxliff`, `.sdlxliff`, `.xtmxliff` — lxml

**Two parser stacks — v2 is canonical, fix bugs there:**

| Stack | Location | Role |
|---|---|---|
| **v2** (`GenericFileParser`) | `apps/lqa/processors/v2/generic_parser.py` | **Canonical parser.** One class with a dispatch table; `validate()` / `extract_headers()` / `parse()` / `write_back()`. Used by bulk upload (header probe), merger (re-validation + format-specific merge), and the v1 dispatch's `sdlxliff` route now delegates here too. |
| **v1** (per-format processors) | `apps/lqa/processors/{xlsx,csv,xliff,mqxliff,sdlxliff,xtmxliff}.py` | Routed through `FileParserService.get_file_processor` for full file processing at job-start time. The `parse_file` exports for tabular formats and `xliff`/`xtmxliff` still hold legacy logic; `sdlxliff.parse_file` is now a thin wrapper that calls `GenericFileParser`. The `create_original_target` / `insert_updated_targets` exports remain v1 — they're used for scorecard write-back. |

> **Where to fix parser bugs:** the v2 `GenericFileParser` is the single source of truth for **parsing**. If a customer file produces wrong `Source` / `Target` / `Original Target` / tag-map values, the fix belongs in `apps/lqa/processors/v2/generic_parser.py` (and `file_helpers.py` for the shared simplifiers). Don't add per-format edge-case logic to the v1 `parse_file` exports — those should either delegate to v2 (preferred) or stay frozen. Only **write-back** logic (rebuilding the target file from edited segments) still lives in v1's `insert_updated_targets`.

**Dispatch routing (`FileParserService.get_file_processor`):** check this table when adding a new extension or moving a format to v2:

| `file_type` | Module | Notes |
|---|---|---|
| `xlsx`, `xls` | `processors.xlsx` | v1 |
| `csv`, `tsv` | `processors.csv` | v1 |
| `mqxliff`, `mxliff` | `processors.mqxliff` | v1 (memoQ + Memsource — close cousins, share parser) |
| `sdlxliff` | `processors.sdlxliff` (delegates to v2) | **DO NOT** lump into the mqxliff branch — see "Recently fixed" #18 below |
| `xtmxliff` | `processors.xtmxliff` | v1 |
| `xliff` | `processors.xliff` | v1 |

**Tag preservation**: source and target tag maps stored as JSON on `LQASegment` for lossless XLIFF round-trip.

**Column selection**: for XLSX/CSV, the wizard step lets user pick which columns = source, target, segment ID, etc.

---

## File Upload V2 + Bulk Merger

### Bulk upload (v2)

`POST /api/lqa/file-upload/bulk/` — accepts 1–50 multipart files in one request. Each file is validated up-front via `GenericFileParser`; corrupt files leave **no DB row** and **no bytes on disk** but appear in the response with `parse_status="failed"` + structured error. Non-corrupt files become individual `FileUpload` rows grouped under one `FileUploadGroup` (UUID PK).

- **View:** `BulkFileUploadV2View` ([`apps/lqa/views.py`](apps/lqa/views.py))
- **Service:** `FileParserServiceV2` ([`apps/lqa/services/file_parser_service_v2.py`](apps/lqa/services/file_parser_service_v2.py))
- **Public docs:** [`documents/file-upload/README.md`](../documents/file-upload/README.md)

### Bulk merger

`POST /api/lqa/file-upload/merge/` — takes 2–50 already-uploaded `FileUpload` ids and combines them into a single new `FileUpload` row. The merged file behaves like any other upload in downstream flows.

**Supported extensions:** `.csv`, `.tsv`, `.xlsx`, `.xliff`, `.xlf`, `.mxliff`, `.mqxliff`, `.sdlxliff` — matches the bulk-upload endpoint exactly. Strict same-extension applies — `.xlf` + `.xliff` together is `MIXED_FORMATS` even though they're the same format internally; `.csv` + `.tsv` is also `MIXED_FORMATS`.

**Validation layers (in order):**

1. **Authorization** — all `file_ids` must exist, be owned by the calling user, and have `archived_at IS NULL`. Else `FILE_NOT_FOUND`.
2. **Same extension** — `Path(file_name).suffix.lower()` must be identical across all sources. No xliff+xlf, no xlsx+xls, no csv+tsv. Else `MIXED_FORMATS`.
3. **Supported extension** — must be in `{.csv, .tsv, .xlsx, .xliff, .xlf, .mxliff, .mqxliff, .sdlxliff}`. Else `UNSUPPORTED_FORMAT`.
4. **Parse status** — every source must be `validated` or `parsed`. Else `INVALID_PARSE_STATUS`.
5. **Language match (XLIFF/MQXLIFF only)** — every source's `headers["source_language"]` and `headers["target_language"]` must match (case-insensitive). Else `LANGUAGE_MISMATCH` with `details.values_by_file_id`. CSV/XLSX have no language metadata at the FileUpload level; the FE checkbox UX is the safety net there.
6. **Column match (CSV/XLSX only)** — every source's column headers (names + order) must equal the first source's. Else `COLUMN_MISMATCH` with `details.expected_columns` and `got_columns`.
7. **Format-specific merge** runs (row concat for tabular, `<trans-unit>` deepcopy + ID-renumber for XML).
8. **Re-validation** — the merged file is run back through `GenericFileParser.validate()` + `extract_headers()`. If it fails here, **no rows are mutated**. Else `MERGE_FAILED`.

**Files:**

- **Endpoint:** `FileMergerV2View` ([`apps/lqa/views.py`](apps/lqa/views.py))
- **Service:** `FileMergerService` ([`apps/lqa/services/file_merger_service.py`](apps/lqa/services/file_merger_service.py))
- **Format handlers:** `apps/lqa/processors/v2/file_merger.py`
- **Request serializer:** `FileMergerRequestSerializer` (`apps/lqa/serializers.py`)
- **Public docs:** [`documents/file-merge/README.md`](../documents/file-merge/README.md)

### Soft-archive lineage (`FileUpload` archive model)

Two columns on `FileUpload` (added in migration `0017_fileupload_archive_lineage`):

- `archived_at: DateTimeField(null=True, blank=True, db_index=True)` — set to `now()` when the row was superseded by a merge. Indexed.
- `merged_into: ForeignKey('self', null=True, on_delete=SET_NULL, related_name='merge_sources')` — points at the merged result.

**Filtering rules — important:**

- **List-style queries** (any place a user picks a file: job creation, file pickers) **MUST** filter `archived_at__isnull=True`. Today the only enforced surface is the `file_upload_id = PrimaryKeyRelatedField(queryset=FileUpload.objects.filter(archived_at__isnull=True))` on the jobs serializer. **If you add a new file-list endpoint, add this filter.**
- **By-id lookups** (`get_object_or_404(FileUpload, id=...)`, `FileUpload.objects.get(id=...)`) **MUST NOT** apply the filter. Direct downloads of archived files still resolve until the cleanup cron deletes the bytes.

### Cleanup cron (`cleanup_archived_file_uploads`)

Celery task in [`apps/lqa/tasks.py`](apps/lqa/tasks.py). For every row where `archived_at < now() - retention_days` (default 30):
- Delete the file from `media/file_uploads/`.
- Set `file_source = NULL`. The row stays for lineage queries — only bytes are reclaimed.

Wire via Django admin → Periodic Tasks (the project uses `django_celery_beat.DatabaseScheduler`):
- Task: `apps.lqa.tasks.cleanup_archived_file_uploads`
- Schedule: `0 3 * * *` (daily, low-traffic hour)
- Optional kwargs: `{"retention_days": 30}`

### Edge cases & test invariants

When touching merger code, manually verify:

1. **Two CSVs, matching columns** → 200, merged row count = sum, headers preserved.
2. **Two CSVs, column order differs** → 400 `COLUMN_MISMATCH` with `expected_columns` / `got_columns`.
3. **Two XLIFFs, same source-lang and target-lang** → 200, merged `<body>` has all `<trans-unit>` elements with **unique** `id` attributes (collisions renumbered from `max(existing_ids) + 1`).
4. **Two XLIFFs, different `target-language`** → 400 `LANGUAGE_MISMATCH` with `field: "target_language"` and `values_by_file_id`.
5. **Two MQXLIFFs** → merged trans-units, MQ namespace preserved, XLIFF 1.2 fork (memoQ doesn't use 2.0).
6. **Two SDLXLIFFs** → merged `<trans-unit>` elements with id renumbering; per-segment `<sdl:seg-defs>` and `<mrk mid="N">` are scoped inside each trans-unit and travel along with the deepcopy.
7. **Two TSVs** → merged with tab delimiter preserved on output.
8. **One file** → 400 (DRF validation; min_length=2).
9. **Cross-format (csv + xlsx, .xliff + .xlf, .csv + .tsv)** → 400 `MIXED_FORMATS`.
10. **Truly unsupported extension** (e.g. `.txt`, `.docx`) → 400 `UNSUPPORTED_FORMAT`.
11. **File belongs to another user** → 400 `FILE_NOT_FOUND` with `missing_ids`.
12. **Merged output fails re-validation** (synthetic corruption test) → 400 `MERGE_FAILED`, **sources NOT archived**, **no merged row created** (transaction rolled back).
13. **Round-trip** — feed the merged file back into `BulkFileUploadV2View` (single-file). Must come back with `parse_status="validated"` and populated headers. Proves the merger emits a parser-clean file.
14. **Archive behavior** — after a successful merge, list endpoints (job-creation file picker) hide source ids; direct `GET /api/lqa/file-download/<source_id>/` still works until cleanup.
15. **Cleanup cron** — `cleanup_archived_file_uploads(retention_days=0)` against test data nulls `file_source` and deletes the on-disk file but leaves the row + `merged_into` FK intact.

---

## Service Layer (Don't Bypass These)

Always go through services — never write raw ORM logic in views for complex operations.

**LQA pipeline (`apps/lqa/services/`):**
| Service | Responsibility |
|---------|---------------|
| `AIProcessingService` | Orchestrate AI calls, checkpoints, result storage |
| `EnhancedAIProcessingService` | Same but injects term base context into prompts |
| `AIProviderService` | Resolve provider + decrypt API key at task time |
| `ConfigurationService` | Load/validate `LQAConfiguration` (batch sizes, thresholds, temps) |
| `CostEstimationService` | Compute pre-job and per-job token cost using `ModelPricing` |
| `EnhancedPromptService` | Prompt builder with TB + style-guide context injection |
| `FileParserService` | Route to correct format processor (v1) |
| `FileParserServiceV2` | Bulk-upload orchestration (validates each file via `GenericFileParser`, persists `FileUpload` rows under one `FileUploadGroup`) |
| `FileMergerService` | Merge N already-uploaded `FileUpload` rows into one (typed `FileMergeError` family; soft-archives sources) |
| `FileProcessingService` | Coordinate full file→segments ingestion |
| `LargeFileUploadService` | Chunked upload path for very large files |
| `LQAIntegrationService` | Cross-app glue (jobs ↔ lqa handoff) |
| `LQATermBaseService` | Query TB matches during AI processing |
| `PMRetroactiveService` | PM post-completion edits on live segments |
| `PromptService` | Load + format LLM prompts from DB (Redis-cached) |
| `QueueService` | FIFO queue management |
| `QueuePriorityService` | Priority recalculation |
| `ReviewStateService` | Stage transitions + validation |
| `ScorecardService` | Generate Excel scorecard (openpyxl) |
| `SessionService` | `LQASession` lifecycle helpers |
| `StageCompletionService` | Pre-submit validation logic |

**Jobs (`apps/jobs/services/`):**
| Service | Responsibility |
|---------|---------------|
| `JobStartService` (`job_start_service.py`) | File load → filter → TB match → enqueue |
| `JobService` (`job_service.py`) | Job CRUD helpers |
| `JobLogManagementService` | Read/rotate `JobLog` records |
| `JobProcessingLogger` (`job_processing_logger.py`) | Emit structured processing events |
| `TermBaseMatchingService` | Fuzzy match source → TB entries |
| `UndoService` | Hard-delete downstream stage records |

**Other apps:**
| Service | Location | Responsibility |
|---------|----------|---------------|
| `ClientAnalyticsService` | `apps/clients/services/analytics_service.py` | Dashboard metrics rollup |
| `CustomerUserEmailService` | `apps/clients/services/customer_user_email_service.py` | Customer invitation/welcome emails |
| `UserInvitationService` | `apps/users/services/user_invitation_service.py` | Internal user invitations |
| `NotificationService` | `apps/vendors/services/notification_service.py` | Vendor assignment notifications |
| `PricingService` | `apps/ai_providers/services/pricing_service.py` | Fetch/sync LiteLLM model pricing |
| `StyleGuideManager`, `IntegratedStyleGuideService`, `AutomatedStyleGuideService` | `apps/style_guide/services/` | Style-guide file parsing + AI extraction |
| `TermBaseManager`, `IntegratedTermBaseService` | `apps/term_base/services/` | Term base CRUD + lookup |
| `TranslationMemoryFileService` | `apps/translation_memory/services.py` | XLSX header detection (multi-sheet, header-row scan) + bulk-create entries with normalization |
| `TranslationMemoryMatchingService` | `apps/translation_memory/services.py` | **Layer 1**: `build_prompt_context(job, segment_sources)` — pre-filter TM by segment overlap, return formatted prompt text (or `""`) |
| `TMSuppressionService` | `apps/translation_memory/services.py` | **Layer 2**: `apply_to_job(job)` — walk `AIProcessingResult` rows, soft-flag errors where the segment's `original_target` (normalized) equals ANY TM `edited_target_normalized` (target-only matching; source is informational). Writes per-job report to `logs/tm_suppression.log`. Idempotent. |

---

## Authentication & Permissions

### JWT Flow
```
POST /api/token/         → {access, refresh}
POST /api/token/refresh/ → {access}
POST /api/logout/        → blacklists refresh token
```
Every request: `Authorization: Bearer <access_token>`

### Dual Auth
`DualUserJWTAuthentication` — resolves `CustomUser` OR `CustomerUser` from JWT. Used everywhere. Client portal users and internal staff share same auth endpoints.

### Role-Based Permission Classes (`apps/common/permissions/role_based.py`)
- `IsProjectManager` — full access
- `IsTranslator` — assigned items only, limited actions
- `IsReviewer` — assigned items only
- `CanCreateJobs`, `CanViewAllUsers`, `CanAddClients` — coarse capability gates
- `AssignedItemsOnly` — linguists see only their assigned segments
- `ClientDomainAccess` — clients cannot cross client boundaries

---

## Database Patterns

### Soft Delete
All major models extend `SoftDeleteModel`:
```python
is_deleted = BooleanField(default=False)
deleted_at = DateTimeField(null=True)
deleted_by = ForeignKey(CustomUser, null=True)

objects = SoftDeleteManager()      # default: excludes deleted
all_objects = AllObjectsManager()  # includes deleted
```
**Exception**: Review stage models (`FirstReview`, `Translation`, `Reviewer2`, `Arbitrator`) use **hard delete** when `UndoService` runs. Undo cascades: deleting a FirstReview hard-deletes all downstream Translation/Reviewer2/Arbitrator records.

### Archive Lineage (FileUpload only)

`FileUpload` has its own pattern, separate from soft-delete:

```python
archived_at = DateTimeField(null=True, blank=True, db_index=True)
merged_into = ForeignKey('self', null=True, on_delete=SET_NULL, related_name='merge_sources')
```

When a merge succeeds, sources get `archived_at = now()` and `merged_into = <merged_id>`. List-style queries filter `archived_at__isnull=True`; by-id lookups don't. A daily cron (`cleanup_archived_file_uploads`) reclaims `file_source` bytes for rows past retention; the row itself stays for lineage queries forever. See "File Upload V2 + Bulk Merger" above.

### Key Relationships
```
Client
  ├── Project → Job ──┬── JobAgentConfig (per-job agent overrides)
  │              │    └── JobLog (event log)
  │              ├── LQASession ──┬── AIProcessingJob → AIProcessingQueue
  │              │                ├── LQAFileProcessing
  │              │                ├── FailedAIProcessing (failure log)
  │              │                └── LQASegment ──┬── AIProcessingResult
  │              │                                 ├── LQATermMatch (fuzzy TB hits)
  │              │                                 ├── FirstReview
  │              │                                 ├── Translation
  │              │                                 ├── Reviewer2
  │              │                                 └── Arbitrator
  │              ├── JobQualitySnapshot (frozen copy of QualityFramework)
  │              └── QualityResult (per stage)
  ├── TermBaseConfig → TermBaseEntry
  ├── StyleGuideConfig
  ├── TranslationMemoryConfig → TranslationMemoryEntry
  │     └── (linked to Job via JobTranslationMemory + Job.translation_memory FK)
  └── QualityFramework

AIProvider (account-wide) ─── ModelPricing (per model_name, daily sync)
```

---

## Celery Configuration

### Queues
```python
CELERY_QUEUES = {
    'ai': {'exchange': 'ai', 'max_priority': 10},       # AI processing tasks
    'default': {'exchange': 'default', 'max_priority': 5}  # email, TB matching, etc.
}
```

### Worker Start Command (CRITICAL)
```bash
celery -A config.celery worker --pool=threads --concurrency=4 -Q ai,default
```
**Never** use `--pool=prefork` or `--pool=gevent` — `asyncio.gather` inside AI tasks requires the threads pool.

### Periodic Tasks
Setup via: `python manage.py setup_periodic_tasks`

### Connection Cleanup (in `config/celery.py`)
```python
@task_prerun.connect
def close_old_db_connections(**kwargs): ...   # avoid stale connections

@task_postrun.connect  
def close_db_connections(**kwargs): ...       # clean up after task (threads don't auto-close)
```

---

## AI Model Configuration

`ai_models.yml` is the **source of truth** for available models. Read via `apps/common/ai_model_config.py` (`get_all_models()`). The `update_models_production.py` script syncs this to the database.

### Current Models + Defaults
```yaml
openai:    default=gpt-5.4
           models: gpt-5.4, gpt-5.4-pro, gpt-5-nano
anthropic: default=claude-sonnet-4-6
           models: claude-opus-4-6, claude-sonnet-4-6, claude-haiku-4-5-20251001
google:    default=gemini-3.1-flash-lite-preview
           models: gemini-3.1-pro-preview, gemini-3.1-flash-lite-preview,
                   gemini-3-flash-preview, gemini-2.5-flash, gemini-2.5-flash-lite
```

### Model Aliases
Anthropic block also defines an `aliases:` mapping that resolves legacy or user-friendly IDs (e.g. `claude-sonnet-4.5`, `claude-3-5-sonnet`, `claude-opus`) to real API model IDs. When adding a new model ID or deprecating an old one, add/update the alias entry so existing job records keep resolving.

### Provider Factory
`apps/lqa/llm/provider_factory.py` — returns the correct LLM client by provider string. All providers implement `BaseProvider` (`apps/lqa/llm/base_provider.py`) which handles JSON extraction from LLM responses.

### API Key Encryption
API keys stored encrypted in `AIProvider.encrypted_api_key` using Fernet cipher. Decrypted at task runtime via `decrypt_string()` from `apps/common/cipher.py`. Key stored in `settings.ENCRYPTION_KEY`.

---

## API Endpoints Reference

### Authentication
```
POST   /api/token/                          Login → tokens
POST   /api/token/refresh/                  Refresh access token
POST   /api/logout/                         Blacklist refresh token
POST   /api/password/forgot/                Send reset email
POST   /api/password/reset/                 Confirm reset with token
POST   /api/auth/microsoft/init/            MS OAuth redirect URL
POST   /api/auth/microsoft/callback/        MS OAuth token exchange
```

### Jobs
```
POST   /api/jobs/create/                              Create job
PUT    /api/jobs/<id>/update/                         Update job
GET    /api/jobs/list/                                List jobs
GET    /api/jobs/<id>/                                Job detail
POST   /api/jobs/bulk-delete/                         Bulk delete
GET    /api/jobs/<ids>/current-status/                Poll multiple jobs' status
POST   /api/jobs/source-file-update/                  Replace source file
POST   /api/jobs/<id>/style-guide/create/             Attach style guide
POST   /api/jobs/<id>/agent/create/                   Create JobAgentConfig
GET    /api/jobs/<id>/file-data/                      Paginated segments + filters
GET    /api/jobs/<id>/file-data/filters/              Available filter options
POST   /api/jobs/<id>/file/cancel/                    Cancel in-flight file processing
GET    /api/jobs/<id>/processing-info/                Processing metadata
GET    /api/jobs/<id>/status/                         Single-job status
GET    /api/jobs/<id>/project/                        Parent project name
POST   /api/jobs/draft/                               Create draft
GET    /api/jobs/drafts/                              List drafts
PUT    /api/jobs/draft/<id>/                          Update draft
POST   /api/jobs/draft/<id>/submit/                   Promote draft → job
GET    /api/jobs/wizard-bootstrap/?client_id=X&project_id=Y[&source_language_id=A&target_language_id=B]
                                                      Aggregate wizard fetch (8 sections in one call):
                                                      project_source_languages, project_target_languages,
                                                      project_style_guides (paginated), users (paginated),
                                                      ai_providers, ai_default_models, quality_frameworks,
                                                      translation_memories. The last section returns a
                                                      slim list (id, name, client, is_default per row;
                                                      `TranslationMemoryWizardSlimSerializer`) for the
                                                      client, ordered with default rows first. When both
                                                      language params are present, pre-filtered to that
                                                      (client, source_lang, target_lang) scope; when
                                                      either is missing, returns all client TMs.
POST   /api/jobs/validate-start/                      Pre-start validation
POST   /api/jobs/ai-processing/start/                 Start AI processing
GET    /api/jobs/<id>/ai-processing/progress/         Processing progress
POST   /api/jobs/<id>/ai-processing/stop/             Stop processing
POST   /api/jobs/<id>/ai-processing/resume/           Resume processing
POST   /api/jobs/<id>/ai-processing/restart/          Restart from scratch
POST   /api/jobs/<id>/ai-processing/switch-model/     Change model mid-job
POST   /api/jobs/<id>/undo/                           Revert to earlier stage
POST   /api/jobs/<id>/stages/<stage>/segments/toggle-action/   PM toggles per-error action
GET    /api/jobs/<id>/processing-report/              Job processing report (JSON)
POST   /api/jobs/<id>/processing-report/generate/     Generate report
POST   /api/jobs/<id>/processing-report/download/     Download report file
GET    /api/jobs/<id>/processing-logs/                Detailed processing logs
```

### Queue Management
```
GET    /api/jobs/ai-processing/queue/status/             Queue overview
GET    /api/jobs/ai-processing/queue/available-orders/   Free priority slots
POST   /api/jobs/ai-processing/queue/add/                Enqueue job
POST   /api/jobs/ai-processing/queue/cancel/             Dequeue job
POST   /api/jobs/ai-processing/queue/retry/              Retry failed job
POST   /api/jobs/ai-processing/queue/start-pending/      Process next in queue
POST   /api/jobs/ai-processing/queue/change-priority/    Reprioritize
```

### LQA Review Stages

> All four stages auto-skip if no user is assigned that role. R2 also auto-skips if every segment is locked-everywhere (see Vendor Review Workflow). The R2 by-segment endpoint falls back to the next non-locked segment when asked for a locked one.

```
GET    /api/lqa/first-reviews/<job_id>/                   R1 segment list
GET    /api/lqa/first-reviews/<job_id>/segment/<order>/   R1 single segment
POST   /api/lqa/first-reviews/<job_id>/segment/<order>/   R1 submit per-segment action
POST   /api/lqa/first-reviews/<job_id>/submit/            Submit R1 stage (close stage)

GET    /api/lqa/translations/<job_id>/                    Translator segment list (locked-everywhere filtered out)
GET    /api/lqa/translations/<job_id>/segment/<order>/    Translator single segment
POST   /api/lqa/translations/<job_id>/segment/<order>/    Translator submit per-segment action
POST   /api/lqa/translations/<job_id>/submit/             Submit translator stage

GET    /api/lqa/reviewer2/<job_id>/                       R2 segment list (locked-everywhere filtered out + auto-skip)
GET    /api/lqa/reviewer2/<job_id>/segment/<order>/       R2 single segment (fallback to next non-locked)
POST   /api/lqa/reviewer2/<job_id>/segment/<order>/       R2 submit per-segment action
POST   /api/lqa/reviewer2/<job_id>/submit/                Submit R2 stage (escalates only eligible segments)

GET    /api/lqa/arbitrator/<job_id>/                      Arbitrator segment list (only escalated segments)
GET    /api/lqa/arbitrator/<job_id>/segment/<order>/      Arbitrator single segment
POST   /api/lqa/arbitrator/<job_id>/segment/<order>/      Arbitrator submit per-segment action
POST   /api/lqa/arbitrator/<job_id>/submit/               Submit arbitration (final)

GET    /api/lqa/segments-index/<job_id>/?role=<role>      Sidebar segment index (counts honor locked-everywhere)
```

### Scoring & Reports
```
GET    /api/lqa/scorecard/<job_id>/                       Download Excel scorecard
GET    /api/lqa/scorecard/<job_id>/preview/               Preview scorecard (JSON)
GET    /api/lqa/jobs/<job_id>/error-report/preview/       Error report summary
GET    /api/lqa/jobs/<job_id>/processing-statistics/      Processing stats
GET    /api/lqa/jobs/<job_id>/download/                   Download processed file
GET    /api/lqa/jobs/<job_id>/file-details/               File metadata
GET    /api/lqa/filters/<job_id>/                         Stage-level filter options
GET    /api/lqa/ai-results/<job_id>/                      Raw AI results per segment
```

### Assignments & My Work
```
GET    /api/lqa/my-jobs/                                  Current user's assigned jobs
GET    /api/lqa/my-completed-jobs/                        Current user's completed jobs
GET    /api/lqa/jobs/<job_id>/assignments/                List/update assignments
POST   /api/lqa/jobs/<job_id>/assignments/accept/         Accept assignment
```

### AI Task Monitoring & Failures
```
GET    /api/lqa/ai-tasks/                                 All AI tasks
GET    /api/lqa/ai-tasks/<job_id>/                        Per-job AI task monitoring
GET    /api/lqa/failed-ai-processing/                     List failed batches
GET    /api/lqa/failed-ai-processing/<job_id>/            Failure detail
GET    /api/lqa/failed-ai-processing/stats/               Failure stats
```

### Cost Estimation & Pricing
```
POST   /api/lqa/cost-estimate/                            Pre-job estimate (file + model)
GET    /api/lqa/jobs/<job_id>/cost-estimate/              Actual/estimated cost per job
GET    /api/lqa/model-pricing/                            Current ModelPricing table
```

### File Upload (LQA)
```
POST   /api/lqa/file-upload/                              Upload single file (legacy, multipart)
PUT    /api/lqa/file-upload/<file_id>/                    Update uploaded file metadata
POST   /api/lqa/file-upload/bulk/                         Bulk upload 1-100 files (v2, strict validation, partial success)
POST   /api/lqa/file-upload/merge/                        Merge 2-100 already-uploaded files of the same extension
GET    /api/lqa/file-download/<file_id>/                  Download FileUpload (works for archived ids until cleanup runs)
```

### Analytics Dashboard (client-scoped)
```
GET    /api/clients/<id>/analytics/summary/               KPI summary
GET    /api/clients/<id>/analytics/error-breakdown/       MQM error matrix
GET    /api/clients/<id>/analytics/quality-trend/         Quality score over time
GET    /api/clients/<id>/analytics/risk-matrix/           High-risk segment rollup
GET    /api/clients/<id>/analytics/insights/              Text insights
GET    /api/clients/<id>/analytics/jobs-efficiency/       Throughput/cost per job
GET    /api/clients/<id>/analytics/filters/               Filter dimensions
```

### AI Providers
```
GET    /api/ai-providers/                                 List providers
POST   /api/ai-providers/                                 Create provider
GET    /api/ai-providers/<pk>/                            Detail
GET    /api/ai-providers/<pk>/models/                     Allowed models for provider
PUT    /api/ai-providers/<pk>/api-key/                    Rotate API key
GET    /api/ai-providers/choices/                         Provider enum choices
GET    /api/ai-providers/default-models/                  Defaults from ai_models.yml
GET    /api/ai-providers/provider/<name>/                 Lookup by provider name
```

### Translation Memory (References)
```
POST   /api/translation-memory/upload/                    Phase 1: upload XLSX, detect headers
POST   /api/translation-memory/<id>/column-selection/     Phase 2: pick src + trg headers, bulk-create entries
GET    /api/translation-memory/list/?client_id=X[&source_language_id=Y&target_language_id=Z]
GET    /api/translation-memory/<id>/                      Detail (with sample entries)
PATCH  /api/translation-memory/<id>/                      Update name / description / re-select columns
PUT    /api/translation-memory/<id>/replace-file/         Swap the XLSX (keeps id + metadata, clears entries)
POST   /api/translation-memory/<id>/delete/               Soft delete
```

### Config & Lookups
```
GET    /api/languages/                                    Language list
GET    /api/ai-providers/                                 AI provider list
GET    /api/quality/?client=<id>                          Quality frameworks
GET    /api/term-base/?client=<id>                        Term bases
GET    /api/style-guide/?client=<id>                      Style guides
GET    /api/translation-memory/list/?client_id=<id>       Translation Memories (References)
GET    /api/users/?role=linguist                          Linguist list
```

---

## Environment Variables

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Django secret key |
| `DEBUG` | `True` / `False` |
| `DATABASE_URL` | PostgreSQL DSN |
| `CACHE_URL` | Redis DSN (broker + cache) |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB` | Redis connection details |
| `FRONTEND_URL` | Frontend base URL (for email links) |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed origins |
| `ENCRYPTION_KEY` | Fernet key (base64) for API key encryption |
| `MICROSOFT_CLIENT_ID` | Azure app client ID |
| `MICROSOFT_CLIENT_SECRET` | Azure app secret |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP config |

---

## Management Commands

```bash
python manage.py import_languages                # Populate Language table
python manage.py setup_lqa_prompts               # Create default Agent 1/2 prompts
python manage.py load_lqa_prompts                # Seed missing prompts (preserves existing content)
python manage.py setup_role_permissions          # Configure role permission records
python manage.py backfill_tb_matches             # Backfill term base match data
python manage.py backfill_identifiers --model all [--force] [--dry-run]
                                                  # Populate uuid (and slug where applicable) on the
                                                  # 10 identifier-bearing models. Uses bulk_update so
                                                  # no Django signals fire. `--force` rewrites every
                                                  # slug in the new {name}-{uuid} format (uuid is
                                                  # preserved across --force). Idempotent.
python manage.py test_invitation_email           # Test email template rendering
python manage.py setup_periodic_tasks            # Register Celery Beat periodic tasks
python manage.py setup_pricing_task              # Register daily ModelPricing sync beat task
python manage.py create_notification_test_data   # Seed vendor notification fixtures
```

---

## Known Technical Debt

Be aware of these before making changes:

1. **`choices.py` step names ≠ model step names** — legacy mismatch, check both when filtering by step.
2. **`ai1_model_name` / `ai2_model_name` are plain strings** — not FK-validated; typos silently save. Runtime resolution via `ai_models.yml` aliases softens this.
3. **`AIProcessingQueue.priority` is unused** — field exists, ordering ignores it; FIFO only.
4. **DB checkpoint never written** — `a1_checkpoint`/`a2_checkpoint` on `LQASession` exist but are only read (Redis is write target); any Redis miss falls back to 0.
5. **Hardcoded concurrency** — `asyncio.Semaphore(20)` is not configurable per-job.
6. **Two parallel processing services** — `ai_processing_service.py` and `enhanced_ai_processing_service.py` coexist; the enhanced version injects term base context.
7. **Reviewer2 uses same role string as R1** — `required_job_role = "reviewer"` for both; same user can be both.
8. **`Arbitrator.clean()` references non-existent field** — dead code, don't rely on it.
9. **Per-error `comment_1/2/3` fields** — defined on review models but not surfaced in any view or serializer.
10. **EPT scoring confusion** — `QualityFramework.scoring_model` default in code is `"EPT"`, but the EPT codepath is disabled — only `PERCENTAGE` is actually computed. New frameworks should be created with `PERCENTAGE` explicitly.
11. **No streaming / chunked segment processing** — `LargeFileUploadService` handles chunked upload, but segment ingestion still materializes the full DataFrame (risk at 100K+ segments).
12. **PM edits don't lock downstream stages** — `PMRetroactiveService` can race with concurrent Arbitrator edits.
13. **`LQAConfiguration` vs `JobAgentConfig`** — two overlapping config surfaces (global vs. per-job agent override); check both when debugging runtime agent params.
14. **`FailedAIProcessing` has no automated recovery** — failures are persisted and surfaced via endpoints, but retry is manual via queue retry endpoint.
15. **Scorecard generation is synchronous** — blocks the request thread; no background-download pattern yet.
16. **CSV/XLSX/TSV language match is FE-only** — backend has no language metadata at the `FileUpload` level for tabular formats, so the merger can't enforce same-source / same-target language for them. The FE checkbox UX must gate it.
17. **No undo endpoint for a merge** — sources are soft-archived but there's no FE-callable "un-merge". Within the 30-day window an operator can flip `archived_at = NULL` and `merged_into = NULL` manually; after that, only metadata remains.
18. **Cleanup cron must be wired manually** — `cleanup_archived_file_uploads` is registered as a `@shared_task` but is **not** in any default beat schedule. Wire daily via Django admin → Periodic Tasks (the project uses `django_celery_beat.DatabaseScheduler`).
19. **List-endpoint archive filter is single-point-of-enforcement** — only the `file_upload_id` queryset on `apps/jobs/serializers.py` filters out archived rows today. If you add a new file-list endpoint, you MUST add `.filter(archived_at__isnull=True)` or archived files will leak back into pickers.
20. **`Job` `pre_save` signal misreads soft-deleted jobs as "term_base just got set"** — `capture_previous_status` at [`apps/jobs/signals.py:29-46`](apps/jobs/signals.py#L29-L46) reads the previous row via `Job.objects.get(pk=...)` (default manager, which excludes soft-deleted), so for soft-deleted jobs the lookup raises `DoesNotExist`, `_prev_term_base_id` defaults to `None`, and the `post_save` handler at [`apps/jobs/signals.py:87-129`](apps/jobs/signals.py#L87-L129) sees `None → current_value` and queues a TB-matching Celery task. The identifier backfill works around this by using `bulk_update` (no signals fire), but any other code path that calls `.save()` on a soft-deleted Job with a populated `term_base_id` will still hit it. Real fix: change the pre_save handler to use `Job.all_objects.get(pk=...)`. Not blocking — has been stable for months — but worth fixing when someone touches `apps/jobs/signals.py`.

> **Recently fixed** (do not re-introduce): TM suppression leaking into list-endpoint `counts.error` / `counts.remaining` and the translator-stage "1 error left" submit toast — the four list serializers (`FirstReviewListSerializer`, `TranslationListSerializer`, `Reviewer2ListSerializer`, `ArbitratorListSerializer`) had a `get_has_error` that tested `ai.error_source == "ai"` (a stored audit column set at AI save time, never re-cleared when TM suppressed every slot). So even fully-rescued segments reported `has_error=True`, inflating `counts.error` from `compute_segment_error_counts` and triggering the translator-stage "1 error left" pre-submit toast. Added module-level `_ai_has_active_error(ai)` in `apps/lqa/serializers.py` that requires both `error_source == "ai"` AND at least one populated, non-`is_tm_suppressed` slot. Replaced all four call sites. **DO NOT** touch the stored `ai.error_source` column to "fix this at the source" — it's an audit value, and the read-time helper achieves the same effect without churning DB writes.
> TM suppression leaking into the sidebar segments-index endpoint — `SegmentsIndexSerializer._collect_for_{reviewer,translator,reviewer2,arbitrator}` was using `ai.has_error` and `_count_categories(ai.error_1_category, ...)` directly, both of which ignore `error_N_is_tm_suppressed`. So the sidebar/chip count (`/api/lqa/segments-index/<job_id>/?role=...`) showed 5 when the rest of the pipeline counted 4 after TM rescue. Added two helpers on the serializer: `_ai_slot_has_active_error(ai, n)` (single source of truth for "is this AI slot a live error?") and `_ai_has_active_error(ai)` / `_count_active_ai_categories(ai)`. Replaced 4 call sites. `ai.has_error` is a stored DB column with an index — intentionally NOT modified (touching it would force a migration + recompute); the read-time helpers achieve the same effect without DB churn.
> TM suppression silently failing on typographic punctuation — file targets with curly apostrophes (`’` U+2019), en/em-dashes, non-breaking spaces, and other Unicode variants didn't match TMs uploaded from Word/Excel (which often have ASCII versions, or vice versa). Added `normalize_for_tm_match()` (NFKC + punctuation table + whitespace collapse) and applied it in `_build_lookup` (read-time) + `load_entries` (write-time) + `build_prompt_context` (Layer 1) + `apply_to_job` (Layer 2). Old TMs benefit at read-time without re-upload.
> TM suppression rule changed from `(source AND target)` exact match to **target-only** exact match per client spec. `_build_lookup` now returns `target_to_entry: Dict[edited_target_norm, entry_id]` (source is informational only). A common short target can rescue unrelated segments — accepted trade-off. If false-positives become a problem in prod, switch back to two-tier (prefer source+target, fall back to target-only) by reverting `_build_lookup` to return `(source, target)` tuple keys.
> TM suppression leaking into downstream review stages — `FirstReview.get_final_error_N_category/severity` was falling back to `self.ai_processing_result.error_N_category` without checking `error_N_is_tm_suppressed`, so R1 / Translator / R2 / Arbitrator (which all delegate to those helpers) saw the rescued errors. Now centralized in `FirstReview._ai_error_or_none(n, field)` which returns None when the AI slot is TM-suppressed. Also patched `ReviewStateService.create_first_review_for_segment` and `get_segments_needing_first_review` so the denormalized `ai_error_N_*` fields on FirstReview rows / FE payloads stay empty for suppressed slots.
> "AI error detection" workflow card showing the raw AI count (e.g. 16) instead of the post-TM count (e.g. 10) — `_should_count_error('ai_processing', ...)` in [`apps/jobs/serializers.py`](apps/jobs/serializers.py) was returning `True` unconditionally; now skips errors where `error_N_is_tm_suppressed=True`. This makes the FE workflow-progress badge match the downstream R1/scorecard counts; the raw 16 still lives in `AIProcessingResult` for audit.
> duplicate `current_step` definition on `Job`; `load_lqa_prompts` overwriting existing prompt content on every deploy; prompt Redis cache surviving deploys with stale content; R2 `accept` count incorrectly including R1-locked / translator-removed slots; arbitrator escalating on pure-inherited R2-rejects (now requires fresh R2 reject or R2 edit); R2 list count diverging from segments-index / vendor active-jobs / R2 notifications (all now share `_locked_everywhere_segment_orders`); auto-resolve gap that left placeholder R2 rows with `pending` segment-level action when the segment was locked-everywhere; R2 by-segment endpoint 404'ing on locked-everywhere segments instead of falling back to next non-locked; **`sdlxliff` files dispatched to the MQXLIFF parser** (`FileParserService.get_file_processor` lumped them together), producing scorecard targets like `⟦mrk:0⟧` — `sdlxliff` now has its own dispatch entry and `processors.sdlxliff.parse_file` delegates to `GenericFileParser`; **v2 `_parse_sdlxliff` reading `<source>` instead of `<seg-source>`** for the per-segment `<mrk mtype="seg" mid="N">` markers — Matecat-exported files (which have `xmlns:mtc=...`, no `sdl:seg-defs`, segmentation only in `<seg-source>`) fell into the single-segment fallback and the simplifier swallowed the entire `<mrk>...</mrk>` of the target into a tag-map entry, leaving the visible `Target` column as just `<1>` while the actual translation lived in `Original Target` and the tag map. Now reads `<seg-source>` first, falls back to `<source>` only if absent.

---

## Public Identifiers (`uuid` + `slug`)

Every public-facing resource has an opaque short identifier (`uuid`) exposed in API responses alongside the integer `id`. Four resources additionally have a human-readable `slug`. The integer `id` is **unchanged** — the frontend keeps reading it as before; `uuid` and `slug` are purely additive.

### Models, fields, and slug source

| Model | App | `uuid` | `slug` | Slug source |
|---|---|---|---|---|
| `Client` | clients | ✅ | ✅ | `name` |
| `Project` | projects | ✅ | ✅ | `project_name` |
| `Job` | jobs | ✅ | ✅ | `name` |
| `FileUpload` | lqa | ✅ | ✅ | `file_name` |
| `CustomUser` | users | ✅ | — | — |
| `TermBaseConfig` | term_base | ✅ | — | — |
| `StyleGuideConfig` | style_guide | ✅ | — | — |
| `TranslationMemoryConfig` | translation_memory | ✅ | — | — |
| `QualityFramework` | quality | ✅ | — | — |
| `AIProvider` | ai_providers | ✅ | — | — |

### Format

- `uuid` — `CharField(max_length=8, unique=True, db_index=True)`. 8-char base62 nanoid (`[A-Za-z0-9]`). ~218 trillion combinations.
- `slug` — `SlugField(max_length=120, unique=True)`. Always `{slugified-source}-{uuid}` (e.g. `acme-corp-lPeS6qUb`). Unique by construction because `uuid` is unique — no DB collision check needed.

Both fields are currently `null=True, blank=True` (Phase 1). A follow-up PR flips them to `NOT NULL` after prod backfill is verified.

### Generation

Generation is centralized in [`apps/common/identifiers.py`](apps/common/identifiers.py):

- `generate_uuid()` — pure function returning a fresh 8-char base62 nanoid.
- `generate_unique_slug(source, uuid)` — pure, returns `f"{_base_slug(source)}-{uuid}"`.
- `assign_uuid_if_missing(instance)` — looks up an "unfiltered" manager (`all_objects` if present, else `_default_manager`), generates a uuid, retries on the vanishingly rare collision. Mutates `instance.uuid` in place.
- `assign_slug_if_missing(instance, source)` — generates the slug if missing. Requires `instance.uuid` already set.
- `_unfiltered_manager(model_cls)` — helper that resolves the "include-soft-deleted" manager regardless of whether the model uses the SoftDeleteModel pattern.

Each of the 10 models overrides `save()` to call the two helpers (FileUpload calls both, the 6 uuid-only models call only `assign_uuid_if_missing`). The helpers are no-ops when the fields are already set, so save() costs nothing on updates.

### Backfill — `python manage.py backfill_identifiers`

[`apps/common/management/commands/backfill_identifiers.py`](apps/common/management/commands/backfill_identifiers.py). One command, one path. Flags:

- `--model {client,project,job,fileupload,user,termbase,styleguide,tm,quality,aiprovider,all}` — default `all`.
- `--batch-size N` — default 500.
- `--dry-run` — compute identifiers without writing.
- `--force` — process every row (not just NULL); slug is regenerated, **uuid is preserved** because uuids are stable public identifiers.

**Why `bulk_update`, not `save()` per row.** The command writes via `Model.all_objects.bulk_update(rows, fields)` so no Django `pre_save` / `post_save` signals fire. This is intentional — see "Job signal storm" below for what would happen otherwise. The trade-off is that backfill skips any legitimate save()-side effect (audit logs, denormalized counters), which is exactly what we want for a one-shot backfill.

**Idempotent.** Default mode filters `Q(uuid__isnull=True) | Q(slug__isnull=True)` and processes only matching rows. Re-running on a fully-backfilled table prints "nothing to backfill" and exits.

**Soft-deleted rows included.** The command uses the `all_objects` manager (via `_unfiltered_manager`) so soft-deleted rows are populated too — important because they can be restored.

### API contract — what the frontend sees

The serializers for the 10 models now include `"uuid"` (and `"slug"` for the 4 slug-bearing models) as read-only fields in `Meta.fields`. The integer `id` field is **unchanged in shape**, so the ~30 `parseInt(id)` / `Number(id)` call sites in the frontend keep working. The frontend can adopt `uuid` / `slug` for share links, deep links, or URL routing whenever it wants — they're available in every response payload that previously returned `id`.

### Critical rules

1. **Don't bypass `save()` on these 10 models without assigning `uuid` first.** `bulk_create()` skips the save() override, so rows created that way have `uuid=NULL` until the backfill runs. Either: (a) call `assign_uuid_if_missing(instance)` for each instance before `bulk_create`, or (b) avoid `bulk_create` on these 10 models entirely.
2. **Don't change the `uuid` value on an existing row.** Uuids are stable public identifiers — once issued, they don't change. The `--force` flag explicitly preserves uuid; only slug is regenerated.
3. **Generation lives in one file.** `apps/common/identifiers.py`. Don't reimplement nanoid generation or slugification anywhere else; import the helpers.

### Job signal storm (and why we work around it)

The first `--force` backfill on `Job` (using per-row `save()`, before we switched to `bulk_update`) produced thousands of `Queued TB matching for job N (term_base_id changed: None → 114)` log lines and queued real Celery tasks. Root cause: [`apps/jobs/signals.py:29-46`](apps/jobs/signals.py#L29-L46) `capture_previous_status` reads the previous row via `Job.objects.get(pk=...)` — which uses `SoftDeleteManager`, so for soft-deleted jobs the lookup raises `DoesNotExist`, `_prev_term_base_id` defaults to `None`, and the `post_save` handler at [`apps/jobs/signals.py:87-129`](apps/jobs/signals.py#L87-L129) misreads `None → current_value` as "term_base just got set" and queues TB matching.

The fix in `backfill_identifiers` is to never call `save()` — `bulk_update` bypasses all signals. The pre-existing signal bug is still in the codebase (it can fire on any other save path that touches a soft-deleted Job) but is **out of scope** of the identifier work and is captured under Known Technical Debt.

---

## Critical Rules for Developers

1. **Always use `--pool=threads`** for Celery workers — asyncio inside tasks.
2. **Never bypass `SoftDeleteManager`** — use `all_objects` explicitly only when you need deleted records.
3. **Use `JobQualitySnapshot`** for scoring, never the live `QualityFramework` — the snapshot is frozen at job creation.
4. **Go through service layer** — don't write complex ORM logic in views; put it in the appropriate service.
5. **Decrypt API keys at task time** — never store decrypted keys in memory between tasks.
6. **Undo = hard delete** — `UndoService` cascades hard deletes; there is no recovery path.
7. **Checkpoint writes go to Redis** — DB checkpoint fields are read-only fallback, don't write to them expecting Redis to pick them up.
8. **`ai_models.yml` is the model registry** — when adding a new model, update this file and run `update_models_production.py`.
9. **Both `CustomUser` and `CustomerUser`** flow through `DualUserJWTAuthentication` — check which type you're dealing with in permission logic.
10. **Scorecard generation is synchronous** — the `/scorecard/<id>/` endpoint blocks; don't call it from high-traffic paths without caching.
11. **Vendor count surfaces share one filter** — any endpoint that exposes a job-level segment count to a vendor (R2 list, segments-index, my-jobs, notifications, vendor active-jobs) must subtract `_locked_everywhere_segment_orders(job)`. Don't recompute the filter inline; reuse the helper.
12. **List-style FileUpload queries must filter `archived_at__isnull=True`** — otherwise files that were merged-into-something else appear in pickers and cause confusion / `FILE_NOT_FOUND` later. By-id lookups must NOT apply the filter (downloads of archived ids must keep working until cleanup).
13. **Fix parser bugs in v2, not v1.** The `GenericFileParser` at [`apps/lqa/processors/v2/generic_parser.py`](apps/lqa/processors/v2/generic_parser.py) is the canonical parser. If a file produces wrong `Source` / `Target` / `Original Target` / tag-map values, the fix belongs there (and in `processors/v2/file_helpers.py` for shared simplifiers). The legacy v1 `parse_file` modules — except `processors.sdlxliff` which already delegates to v2 — should not get new edge-case logic; either delegate to v2 or stay frozen. Only `create_original_target` / `insert_updated_targets` (write-back, used for scorecard generation) still live in v1.
14. **TM suppression runs SYNC inside `ai_processing_task` before `complete_job_processing`** — must complete before the error-count check at `stage_completion_service.complete_ai_processing_stage` decides whether to skip later stages. Don't `.delay()` it. See "Translation Memory (References)".
15. **Any new error-count filter on `AIProcessingResult` must exclude `error_N_is_tm_suppressed=True`** — otherwise rescued errors leak back into segment-skip math. The canonical filter lives at `complete_ai_processing_stage`. If you add a new place that counts AI errors (analytics, scorecard, exports), copy that filter shape.
16. **Don't read `LQASegment.source_text/target_text` for TM matching** — `LQASegment` is empty in the active AI flow; segments live in `context_data["segments_data"]`. Layer 1 receives `segment_sources: list[str]` from the caller. Layer 2 reads `AIProcessingResult.original_source / original_target` directly.
17. **Don't remove `worker_hijack_root_logger = False` or the `setup_logging` signal handler in `config/celery.py`** — `logs/tm_suppression.log` will silently stop being written. The signal handler MUST call `logging.config.dictConfig(settings.LOGGING)` so named loggers (including `apps.translation_memory.report`) get their handlers attached when Celery starts.
18. **Don't remove the `root` logger config from `settings.LOGGING`** — once `worker_hijack_root_logger = False` is set, Celery framework logs (Redis crash, ready, mingle, task received) only reach the console and `celery.log` via the explicit root config. Without it, framework logs disappear.
19. **Don't bypass `save()` with `bulk_create` on the 10 uuid-bearing models** — `bulk_create` skips the model save() override, so rows would land with `uuid=NULL`. Either call `assign_uuid_if_missing(instance)` per row first, or avoid `bulk_create` on Client / Project / Job / FileUpload / CustomUser / TermBaseConfig / StyleGuideConfig / TranslationMemoryConfig / QualityFramework / AIProvider. See "Public Identifiers (uuid + slug)".
20. **Never change a row's `uuid`** — uuids are stable public identifiers. The `backfill_identifiers --force` flag explicitly preserves uuid (only slug is regenerated). If a downstream system has cached / referenced a row's uuid, changing it breaks them.

---

## Scorecard Excel Structure

Generated by `ScorecardService` using openpyxl:
- **Overview sheet**: job metadata, aggregate score, pass/fail status
- **Error detail rows**: one row per error (segment × error slot)
- **Breakdown sheets**: by severity, by category
- **Live Excel formulas**: COUNTIF, COUNTIFS for dynamic subtotals (not pre-calculated)

---

## Analytics Dashboard

Client-scoped rollups computed live by `ClientAnalyticsService` (`apps/clients/services/analytics_service.py`). Powers the `/api/clients/<id>/analytics/*` endpoints.

- **Summary** — KPIs (job count, pass rate, avg score, volume).
- **Error breakdown** — MQM matrix (category × severity). Language-level rollup rows are **pinned** on the quality matrix.
- **Quality trend** — time series; uses the **final-stage** quality score (not AI-only) so edits through review stages are reflected.
- **Risk matrix** — segments/jobs with recurring high-severity errors.
- **Jobs efficiency** — throughput + cost per job (uses `Job.actual_cost`).

When extending: go through `ClientAnalyticsService` and pass `client_id` + filter params — do not build ad-hoc aggregation queries in the view layer.

---

## Cost Estimation & Pricing

`ModelPricing` (`apps/ai_providers/models.py`) stores per-model input/output + cache read/write costs per 1M tokens, plus context window and max output. Refreshed daily from LiteLLM via the `update_model_pricing` Celery task (queue: `default`), registered by `setup_pricing_task`.

`CostEstimationService` (`apps/lqa/services/cost_estimation_service.py`) computes:
- **Pre-job estimate** — from file segments + selected model(s), before start (`POST /api/lqa/cost-estimate/`).
- **Per-job actual/estimated** — reads `Job.estimated_cost` and `Job.actual_cost` (`GET /api/lqa/jobs/<id>/cost-estimate/`).

When adding a new model to `ai_models.yml`, also ensure a `ModelPricing` row exists (LiteLLM sync usually picks it up within 24h; for immediate use, create manually).

---

## Celery Task Inventory

| Task | Module | Queue | Purpose |
|------|--------|-------|---------|
| `ai_processing_task` | `apps/lqa/tasks.py` | `ai` | Main dual-agent AI loop (asyncio.gather) |
| `extract_file_headers_task` | `apps/lqa/tasks.py` | default | Parse header row for wizard column mapping |
| `send_job_assignment_email` | `apps/lqa/tasks.py` | default | Notify assignee when job stage opens |
| `get_ai_processing_status_task` | `apps/lqa/tasks.py` | default | Async status poll helper |
| `run_term_base_matching` | `apps/jobs/tasks.py` | default | Fuzzy-match all source segments to TB |
| `cleanup_old_deleted_records` | `apps/jobs/tasks.py` | default | Purge soft-deleted rows past retention |
| `cleanup_archived_file_uploads` | `apps/lqa/tasks.py` | default | Reclaim disk for `FileUpload` rows soft-archived by the merger past retention (default 30 days). Row stays for lineage; `file_source` bytes deleted. Wire daily via Django admin → Periodic Tasks. |
| `update_model_pricing` | `apps/ai_providers/tasks.py` | default | Daily LiteLLM pricing sync |
| `send_user_invitation_email` | `apps/users/tasks.py` | default | Internal user invites |
| `cleanup_expired_invitations` | `apps/users/tasks.py` | default | Expire stale invite tokens |
| `send_customer_invitation_email` | `apps/clients/tasks.py` | default | Customer-user invites |
| `send_customer_welcome_email` | `apps/clients/tasks.py` | default | Customer-user welcome |
| `send_password_reset_email` | `apps/authentication/tasks.py` | default | Password reset emails |
| `process_style_guide_ai_task` | `apps/style_guide/tasks.py` | default | AI extraction from uploaded style guide |
| `process_style_guide_file_task` | `apps/style_guide/tasks.py` | default | Raw file → structured rules |
| `cleanup_old_style_guides_task` | `apps/style_guide/tasks.py` | default | Retention purge |
| `process_term_base_file_task` | `apps/term_base/tasks.py` | default | TB file ingestion |

---

## Prompts System

`Prompt` model stores versioned system + user prompts. Categories (from `PROMPT_CATEGORIES` in `apps/lqa/models.py`): `lqa` (Agent 1/2), `style_guide`, `term_base`, `general`.

`PromptHistory` tracks every change with diff for audit.

`PromptService` loads the active prompt for a category and formats it with runtime variables (source text, target text, term base entries, style guide rules, language pair, etc.). `EnhancedPromptService` layers in TB/style-guide context for the AI pipeline.

**Redis caching**: prompts are cached in Redis to avoid per-segment DB hits. The cache is **cleared automatically on deploy** (see `fix/prompt-cache-clear-on-deploy`), and `load_lqa_prompts` preserves existing prompt content — it only seeds missing rows.

Prompts are managed via admin UI or management commands, not hardcoded.

---

## Fuzzy Term Base Matching

`TermBaseMatchingService` runs during job start (before AI processing):
- Input: all source segments
- Process: Levenshtein distance + RapidFuzz `partial_ratio`
- Threshold: configurable per `LQAConfiguration` (default 85%)
- Output: `LQASegment.term_base_matches` (JSON list of matched entries)

During AI processing, `LQATermBaseService` injects these matches into Agent prompts as context.

---

## Style Guide Processing

`StyleGuideConfig` stores uploaded style guide files. An AI extraction task (`style_guide` prompt category) parses the document and extracts structured rules (tone, formality, terminology preferences, etc.). These rules are injected into Agent prompts when a style guide is selected for a job.

---

## Translation Memory (References)

> The user-facing name is **"References"** (under `Clients → Resources` and the job-creation wizard). Internal name is **Translation Memory (TM)**. Plan: rename the FE tab to "Translation Memory" once vendor-side display lands.

A two-layer feature that makes AI scoring *consistency-aware* — past-approved translations are not re-flagged as errors.

### The two layers

1. **Layer 1 — pre-AI prompt injection.** Before each AI call, the prompt is augmented with TM rows whose `source` appears in the file's segments (pre-filtered, so prompt size is bounded by file size, not TM size). The model is instructed: *"If a source phrase below was previously translated as the listed edited_target, you must keep it consistent — do not flag the segment as an error if its target matches the established translation."*
2. **Layer 2 — post-AI suppression.** After AI persists `AIProcessingResult` rows, every result is checked: if the segment's `original_target` (normalized) equals ANY TM `edited_target_normalized` in the linked TM, **all populated error slots** on that result are soft-flagged with `error_N_is_tm_suppressed=True`, plus FK to the matching TM entry (first one wins if multiple TM rows share the same target) and timestamp. **Target-only matching** — source is logged for context but not part of the match decision. Original error data is preserved for analytics.

### Match semantics

- **Target-only matching**: suppression fires when the file's target equals **any** TM `edited_target` (normalized). The source is **not** part of the match — it's shown for context in the report but doesn't gate the decision. Trade-off: a common short target (e.g. `"Bonjour"`) can rescue unrelated segments that happen to share that translation; this is the client's chosen rule.
- **Loose-exact (NFKC + punctuation + whitespace normalization)**: both sides go through `normalize_for_tm_match()` before comparison, so typographic apostrophes (`’` ↔ `'`), curly quotes (`“ ”` ↔ `"`), en/em-dashes (`–`/`—` ↔ `-`), non-breaking / thin / narrow spaces (↔ regular space), and Unicode compatibility variants (CJK fullwidth, etc.) all match their ASCII equivalents. Multiple internal whitespace collapses to single space. Edge whitespace trimmed.
- **Case-sensitive**: `"Hello" == "hello"` does NOT match. Translations are case-meaningful.
- **Whole-segment match** (no fuzzy / partial / phrase-level matching in v1) — the entire normalized target must equal an entry's normalized `edited_target`.
- **Language-pair-scoped**: a TM uploaded as EN→FR is only selectable for EN→FR jobs. The job-create serializer rejects mismatches with `LANGUAGE_MISMATCH`.
- **Old TMs benefit at read-time**: the punctuation/whitespace normalization shipped after initial v1. Existing TM entries have their old (strip-only) `*_normalized` columns on disk, but `_build_lookup` re-applies `normalize_for_tm_match` when reading them — so Layer 2 suppression works for old AND new TMs with no migration or re-upload required. Layer 1 (prompt context) queries `source_normalized__in=...` directly against the DB, so it benefits only for newly-uploaded TMs (acceptable — prompt context is best-effort, not exact).

### Key files

- App: [`apps/translation_memory/`](apps/translation_memory/) — `models.py`, `services.py`, `views.py`, `serializers.py`, `urls.py`, `admin.py`. Flat layout (per "2–3 files per feature" preference; this is the minimum for a Django app).
- Models: `TranslationMemoryConfig`, `TranslationMemoryEntry` (indexed `source_normalized`), `JobTranslationMemory` (one-to-one job linkage). `Job.translation_memory` is also a direct FK on `Job` for symmetry with `term_base` / `style_guide`.
- Suppression columns on `AIProcessingResult` (migrations `0018_*`, `0019_*`): per slot N ∈ {1,2,3} — `error_N_is_tm_suppressed: Bool(default=False, db_index=True)`, `error_N_suppressed_by_tm: FK→TranslationMemoryEntry(null=True, on_delete=SET_NULL)`, `error_N_tm_suppressed_at: DateTime(null=True)`. Flat columns (not JSON) so the existing error-count `Q(error_N_category__isnull=False)` filter at `complete_ai_processing_stage` extends cleanly.
- Sync call site: [`apps/lqa/tasks.py`](apps/lqa/tasks.py) — `TMSuppressionService.apply_to_job(job)` runs inside `ai_processing_task` **before** `QueueService.complete_job_processing(...)`. Wrapped in try/except — a TM-service bug never blocks AI completion.
- Error-count filter update: [`apps/lqa/services/stage_completion_service.py`](apps/lqa/services/stage_completion_service.py) — the `complete_ai_processing_stage` Q-filter excludes `error_N_is_tm_suppressed=True` so a fully-rescued segment counts as zero-error and the "skip all stages if 0 errors" path triggers correctly.
- Prompt wiring: `enhanced_prompt_service.format_lqa_prompt_with_term_base/format_agent_1_prompt_enhanced/format_agent_2_prompt_enhanced` accept `translation_memory_context: str = ""` and substitute `$translation_memory` in the prompt template.
- Layer 1 plumbing: [`apps/lqa/services/ai_processing_service.py`](apps/lqa/services/ai_processing_service.py) — four call sites build `segment_sources = [s["Source"] for s in segments_data]` and pass it through `_build_task_config*` to `TranslationMemoryMatchingService.build_prompt_context(job, segment_sources)`.

### Why suppression must be SYNC (not `.delay()`)

`stage_completion_service.complete_ai_processing_stage` counts non-blank `error_N_category` on `AIProcessingResult` to decide "skip all stages if 0 errors". If TM suppression takes the count from 5 → 0, we want the whole pipeline to skip. So suppression runs **synchronously** between AI persistence and `complete_job_processing` — ordering matters.

### Why we read `AIProcessingResult.original_source/target` (NOT `LQASegment`)

`LQASegment` is **not populated in the active AI flow** — segments live in `context_data["segments_data"]`. Don't loop over `LQASegment.objects.filter(job=job)` inside TM code; you'll get 0 rows and the layer will silently no-op. Both layers read from the AI source-of-truth:

- **Layer 1** receives `segment_sources: list[str]` from the caller (built from `segments_data`).
- **Layer 2** walks `AIProcessingResult.objects.filter(job=...)` and reads `ai.original_source` / `ai.original_target` directly.

### XLSX upload — header-row + multi-sheet detection

Real customer files are scorecard-style: data on sheet 2, header on row 4 (with a "LQA QUALITY SCORECARD" title row above). Both client and server implement the same heuristic:

1. **Scan all sheets** (`pd.ExcelFile(...).sheet_names` server, `workbook.SheetNames` client).
2. **For each sheet, scan first 8 rows** — pick the row with the most unique non-empty cells as the header. (A title row has 1 cell; the actual header has ~5+ unique values — it wins.)
3. **Backend**: `_detect_data_location(file_path)` in `apps/translation_memory/services.py` — returns `(sheet_name, header_row_index)`.
4. **Frontend**: `readHeadersSmart(file)` in `frontend/components/clients/upload-tm-modal.tsx` and `frontend/components/job-creation/translation-memory-step.tsx` — reads via the `xlsx` npm package, applies the same logic.

### Two-phase upload API

```
POST  /api/translation-memory/upload/                   # Phase 1: receive XLSX,
                                                        #   save to media/translation_memories/,
                                                        #   detect headers, return extracted_headers
  multipart: file, name, client_id, source_language_id, target_language_id
  → 201: { id, extracted_headers: [...], file_name }

POST  /api/translation-memory/<id>/column-selection/    # Phase 2: user picks src + trg columns,
                                                        #   bulk-create normalized entries
  body: { src_header: "Source", trg_header: "Edited Target" }
  → 200: { id, name, entries_count, is_processed: true }

GET   /api/translation-memory/list/?client_id=X[&source_language_id=Y&target_language_id=Z]
GET   /api/translation-memory/<id>/                     # Detail with sample entries

PATCH /api/translation-memory/<id>/                     # Partial update: name, description,
                                                        #   src_header, trg_header (last two
                                                        #   re-run load_entries; drops old
                                                        #   entries, suppression audit FKs go
                                                        #   NULL but is_tm_suppressed survives)
  body: { name?, description?, src_header?, trg_header? }
  → 200: TM detail

PUT   /api/translation-memory/<id>/replace-file/        # Replace the XLSX; preserves id +
                                                        #   metadata; clears entries + columns;
                                                        #   user must re-select columns next
  multipart: file
  → 200: { id, file_name, extracted_headers: [...], is_processed: false }

POST  /api/translation-memory/<id>/delete/              # Soft delete (is_deleted=True);
                                                        #   on-disk file + entries preserved
                                                        #   so audit FKs from old jobs resolve
  → 200: { success: true, id, message: "Translation memory deleted" }
```

**Immutable fields**: PATCH does NOT allow changing `client`, `source_language`, or `target_language` — those would invalidate jobs that already reference this TM. Soft-delete + re-upload is the only way to "move" a TM to a different language pair.

`POST /api/jobs/create/` accepts `translation_memory_id` and `skip_translation_memory` alongside the existing `term_base_id` / `skip_term_base` pattern. Validation rejects language-pair mismatches with `LANGUAGE_MISMATCH`.

### Per-job suppression report (`logs/tm_suppression.log`)

The TM service writes a **human-readable** report for every job. The intent is auditing for clients (non-engineers) — what AI flagged, what TM rescued, why. Format example:

```
================================================================================
JOB 866 — TM SUPPRESSION REPORT — 2026-05-10 14:32
TM: "Acme EN→FR Glossary v2" (id=12, 248 entries)
================================================================================
BEFORE: AI flagged 17 errors across 14 segments
AFTER:  10 errors across 8 segments  (rescued: 7 errors on 7 segments)

Per-segment rescue detail:
--------------------------------------------------------------------------------
Segment #4
  Source/Target (in file):
    src: "Click here to continue"
    tgt: "Cliquez ici pour continuer"
  TM rescue match:
    TM 'source' (= file source):           "Click here to continue"
    TM 'edited_target' (= file target):    "Cliquez ici pour continuer"
  AI errors rescued (3): [Accuracy/Major, Style/Minor, Terminology/Major]
...
```

Both sides of the match are labelled explicitly so the reader doesn't have to remember which column is which.

### Logging architecture (Celery + named loggers)

Two-layer defense in [`config/celery.py`](config/celery.py) so the report logger inside Celery tasks actually reaches `logs/tm_suppression.log`. Without this, Celery silently overwrites Django's logger setup and the report file stays empty.

1. `app.conf.worker_hijack_root_logger = False` — stops Celery from overwriting Django's root logger setup.
2. `@setup_logging.connect` signal handler — connecting any handler to this signal is Celery's documented way of saying "I'll configure logging myself"; we call `dictConfig(settings.LOGGING)` so all named loggers (including `apps.translation_memory.report`) get their handlers attached. Includes a `django.setup()` guard for workers that fire the signal before Django is ready.

`settings.LOGGING` defines:
- `tm_suppression_file` handler — `RotatingFileHandler(logs/tm_suppression.log, maxBytes=10MB, backupCount=5)`.
- `apps.translation_memory.report` logger — propagates to `tm_suppression_file` only; never to console.
- `root` logger configured with `console + celery_file` handlers — restores Celery framework log visibility (Redis crash, ready, mingle, task received) which disappeared when `worker_hijack_root_logger=False` removed Celery's default root-logger setup.

> **Don't `.delete()` `worker_hijack_root_logger = False`** — Celery will start hijacking again and the TM report goes silent.
> **Don't remove the `root` logger config from `settings.LOGGING`** — Celery framework logs disappear (no console, no `celery.log`).

### Frontend integration

- **Resources tab**: [`frontend/components/clients/resources-tab.tsx`](frontend/components/clients/resources-tab.tsx) adds a "References" sub-tab next to TermBase and Style Guides. Upload modal: [`frontend/components/clients/upload-tm-modal.tsx`](frontend/components/clients/upload-tm-modal.tsx) (single-form: name + file + source-lang + target-lang + column dropdowns).
- **Wizard step (single-file flow)**: [`frontend/components/job-creation/translation-memory-step.tsx`](frontend/components/job-creation/translation-memory-step.tsx) — `Existing` / `Upload` radio (mirrors TermBase). In Upload mode, runs client-side header detection then POSTs upload + column-selection back-to-back, auto-selects the new TM, switches back to Existing.
- **Wizard step (multi-file flow)**: [`frontend/components/job-creation-multi/sections/translation-memory-section.tsx`](frontend/components/job-creation-multi/sections/translation-memory-section.tsx) — same component wrapped in the multi-file context; rendered between Style Guide and Quality Framework sections in [`frontend/components/job-creation-multi/file-tab-config-panel.tsx`](frontend/components/job-creation-multi/file-tab-config-panel.tsx). The `TabFormData.translationMemory` shape lives in `types.ts`; the `translation_memory_id` field flows through `payload.ts`.
- **Service layer**: [`frontend/services/translationMemoryService.ts`](frontend/services/translationMemoryService.ts) + React Query hooks at [`frontend/reactQuery/hooks/use-translation-memory.ts`](frontend/reactQuery/hooks/use-translation-memory.ts).

### Test files (end-to-end manual verification)

`documents/files_testing_bulk/_generate_tm_test_files.py` regenerates two paired XLSX files designed to trigger every rescue scenario:

- **Group A** — segments whose `(source, target)` match a TM row → AI flags errors → TM rescues.
- **Group B** — clean segments with no TM coverage → AI doesn't flag → no rescue (proves we don't false-positive).
- **Group C** — wrongly translated segments not in TM → AI flags → no rescue (proves we don't suppress legitimate AI errors).
- **Group D** — segments sharing source with a TM row but with a *different* target → no rescue (proves the match is `(source, target)` AND-pair, not source-only).

### Test invariants

When changing TM code, manually verify:

1. **Upload phase 1** → returns the right header list for a 3-column XLSX (and survives multi-sheet + title-row scorecard files).
2. **Column selection phase 2** → creates exactly N entries with whitespace-trimmed normalization (`"  Hello  "` → `"Hello"`); raw values preserved on `source_raw` / `edited_target_raw` for audit.
3. **Language-pair mismatch on job create** → 400 `LANGUAGE_MISMATCH`.
4. **Layer 1**: `build_prompt_context(job, segment_sources)` returns only TM rows whose source appears in file segments; no overlap → `""`; no TM linked → `""`.
5. **Layer 2**: `apply_to_job(job)` flips all populated error slots to `is_tm_suppressed=True` for matching `(original_source, original_target)` pairs; idempotent on second run (only flips False→True, never un-suppresses).
6. **Case sensitivity**: AI segment `("Hello", "Bonjour")` with TM row `("Hello", "bonjour")` (case-different target) → no suppression.
7. **Whitespace tolerance**: TM `("Hello", "Bonjour")` rescues AI `("  Hello", "Bonjour  ")`.
8. **End-to-end**: TM rescues N errors → `complete_ai_processing_stage` count decreases by N → if total reaches 0, all later stages skip.
9. **Report format**: `logs/tm_suppression.log` contains BEFORE/AFTER counts and per-segment rescue detail with "Source/Target (in file)" + "TM 'edited_target' (= file target)" labels. NOT RESCUED entries also surface the TM's approved `edited_target` for that source (if the source is in the TM) so reviewers can compare side-by-side what differed.
10. **Logging**: Restart Celery, run a job with a TM attached → `logs/tm_suppression.log` is written AND `logs/celery.log` still has framework logs (Redis crash/ready/mingle/task received).

### v1 scope notes (out of scope, deferred)

- **Vendor-side TM display** (linguists viewing TM context per segment) — explicitly deferred; "first we only care to pass reference to AI".
- **`.TMX` format** — XLSX only in v1.
- **Renaming the FE tab from "References" to "Translation Memory"** — stays as "References" until the team is ready.
- **CSV/TSV/XLS file inputs** — XLSX only initially; trivial to add later by reusing the v2 `GenericFileParser` path.
- **Fuzzy / partial matching** — exact-match only.
- **Cross-job TM analytics dashboard** — the audit columns `error_N_suppressed_by_tm` + `error_N_tm_suppressed_at` make this trivial to add later.
- **Updating R1/R2/Arbitrator suppression columns** — not needed; FirstReview/Translation/Reviewer2/Arbitrator are created lazily from `AIProcessingResult` and inherit the suppression at copy-time.
