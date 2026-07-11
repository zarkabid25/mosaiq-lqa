# M-Editor Public API — CLAUDE.md

> **Purpose**: Complete context document for AI-assisted development of the `apps/mqm_editor` Django app — the public, unauthenticated API surface that **Argos's M-Editor product** consumes to run LQA jobs against MosAIQ-LQA's AI pipeline. Read this before touching any file in `apps/mqm_editor/` or any code path the M-Editor flow depends on.

---

## What This Is

`apps/mqm_editor` is **not a product feature for internal users**. It's a public API layer that lets an external client (Argos's **M-Editor** translation editor) submit a batch of translations, get them scored by MosAIQ-LQA's two-agent AI pipeline, and download the per-segment LQA findings.

Argos's M-Editor never sees the internal MosAIQ-LQA UI. The contract between them and us is the JSON spec at [`documents/mqm-editor/Api List.yml`](../../../documents/mqm-editor/Api%20List.yml) (currently **v1.0.6**).

**Phase 1 posture (current):**
- Fully public — no authentication on any endpoint
- No human-in-the-loop — jobs skip Reviewer 1 / Translator / Reviewer 2 / Arbitrator stages
- No webhooks — Argos polls a status endpoint
- Two-agent AI pipeline only (no third agent; the original spec mentioned three but the legacy pipeline runs two)

**This app owns no Django models.** It reuses `apps.jobs.Job`, `apps.lqa.FileUpload`, `apps.clients.Client`, `apps.projects.Project`, `apps.quality.QualityFramework`, `apps.term_base.TermBaseConfig`, `apps.style_guide.StyleGuideConfig`. All M-Editor activity is attributed to a single seeded system user (`m_editor_system@aurix.local`) so operators can filter every M-Editor row with one user lookup.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Framework | Django 4.2.25 + Django REST Framework 3.16.1 |
| File parsing | v2 `GenericFileParser` (`apps/lqa/processors/v2/`) — canonical for JSON/CSV/XLSX/XLIFF |
| AI pipeline | Reuses internal `JobStartService` + `QueueService` + `ai_processing_task` (Celery) |
| Auth | None (Phase 1) — every view sets `authentication_classes = []` + `AllowAny` |
| Spec | OpenAPI 3.0.3 in [`documents/mqm-editor/Api List.yml`](../../../documents/mqm-editor/Api%20List.yml) |
| Swagger | Auto-generated via `drf-yasg`, tagged `"MQM Editor (Public API)"` |

---

## Repository Layout

```
apps/mqm_editor/
├── __init__.py
├── apps.py
├── admin.py
├── views.py                       # 8 public endpoints + helpers
├── serializers.py                 # Request/response shapes + status enum
├── urls.py                        # Mounted at /api/m-editor/
├── migrations/
│   └── 0001_seed_system_user.py   # Seeds m_editor_system@aurix.local
├── management/
│   └── commands/
│       └── provision_meditor_tenant.py  # Idempotent tenant provisioning
└── tests/
    └── test_endpoints.py          # E2E happy + error paths

Cross-app touches (other apps own this code, but M-Editor depends on it):
├── apps/lqa/processors/v2/generic_parser.py   # JSON parser (_parse_json, _headers_json)
├── apps/lqa/processors/v2/file_helpers.py     # .json extension/MIME/magic-bytes registration
├── apps/jobs/services/job_start_service.py    # _load_json_file + .json branch in _update_existing_file
├── apps/jobs/services/job_service.py          # calculate_word_count_from_source_column .json branch
├── apps/lqa/models.py                         # AIProcessingQueue._get_total_segments_from_job .json branch
└── apps/lqa/views.py                          # _read_original_file_data .json branch (FE file-details)
```

---

## The 8 Public Endpoints

All endpoints are mounted under `/api/m-editor/` and require **no Authorization header**.

### 1. `POST /api/m-editor/file-upload/`
Upload an `InputBatchFile` JSON (also accepts legacy CSV/XLSX, though Argos uses JSON exclusively).

**Request:** multipart form, `file` (binary) + optional `include_hidden_rows` (boolean, Excel only).

**Response (201):**
```json
{
  "id": 2472,
  "file_name": "argos_test.json",
  "headers": ["Source", "Target"],
  "file_type": "json"
}
```

**Errors:** `INVALID_REQUEST_BODY` (400), `FILE_PARSE_FAILED` (400), `INTERNAL_ERROR` (500).

### 2. `GET /api/m-editor/ai-providers/`
Flat list of all models from `ai_models.yml`, one entry per `(provider, model)` pair. `is_active` reflects whether an `AIProvider` DB row exists for that provider AND its quota isn't exceeded.

**Response (200):** array of `{model_id, provider, model_name, is_active}`.

### 3. `GET /api/m-editor/clients/{tms_client_id}/quality-frameworks/`
List `QualityFramework` rows for the client resolved by `tms_client_id`. The `clientId` in each item echoes the input string.

**Response (200):** array of `{id (int), clientId (string), name, is_default, createdAt}`.
**404 `UNKNOWN_TMS_CLIENT_ID`** if the string doesn't resolve.

### 4. `GET /api/m-editor/clients/{tms_client_id}/term-bases/`
Same shape pattern. Items include `source_language` / `target_language` (BCP-47 codes or null).

### 5. `GET /api/m-editor/clients/{tms_client_id}/style-guides/`
Same shape as `/term-bases/`.

### 6. `POST /api/m-editor/jobs/`
Create an LQA job and kick off AI processing immediately.

**Request body** (matches spec `JobCreateRequest`):
```json
{
  "projectId": "umar_jj_project",     // tms_project_id
  "clientId": "umar_arshad_client",   // tms_client_id
  "batch_file_id": 2472,              // FileUpload.id from /file-upload/
  "quality_framework": 6,             // QualityFramework.id
  "ai_provider_model_1": "gpt-5-nano",
  "ai_provider_model_2": "gemini-3.1-pro-preview",
  "source_language": "en",            // optional
  "target_language": "fr"             // optional
}
```

**Optional fields:** `ai_batch_size` (defaults to platform value 700), `assignement_id` (spec typo intentional, per Q3), `arbitrator` (silently ignored — removed from spec in v1.0.4 but DRF accepts unknown fields).

**Response (201):**
```json
{
  "jobId": "Kx7aB2nQ",
  "clientId": "umar_arshad_client",
  "projectId": "umar_jj_project",
  "status": "ai_processing",
  "ai_provider_model_1": "gpt-5-nano",
  "ai_provider_model_2": "gemini-3.1-pro-preview",
  "createdAt": "2026-05-21T...",
  "response_file_id": null
}
```

**Errors:** `INVALID_REQUEST_BODY` (400), `UNKNOWN_TMS_CLIENT_ID` (404), `UNKNOWN_TMS_PROJECT_ID` (404), `UNKNOWN_BATCH_FILE_ID` (404), `UNKNOWN_OR_WRONG_QUALITY_FRAMEWORK` (404), `PROJECT_CLIENT_MISMATCH` (409), `INTERNAL_ERROR` (500).

### 7. `GET /api/m-editor/jobs/{jobId}/`
Poll a job's status. `jobId` is the value returned in #6 (matches `Job.uuid`). Only jobs owned by the M-Editor system user are visible — internal-flow jobs return 404.

**Response shape identical to #6.** `status` transitions:
```
created → ai_processing → completed
```



`response_file_id` is `null` until `status === "completed"`, then carries the job's `result_file_uuid` — an 8-char base62 nanoid that's **deliberately UNRELATED to `jobId`**. Example: `jobId="KIUFaCXs"`, `response_file_id="Qw9pZx2L"` — two different ids for two different resources (the job and its result file). Feed `response_file_id` verbatim into `GET /file-download/{fileId}/` with `Accept: application/json`.

**Why a separate id, not a prefixed `result_<jobId>`?** Argos's generated clients kept conflating `jobId` and `response_file_id` when they shared the same value (or were derived from each other via a string concat). A fully independent identifier removes the ambiguity at the schema level — no parsing, no prefix-stripping, no "are these the same thing?" confusion.

**Legacy compat:** the download endpoint also accepts `result_<jobUuid>` (the v1.0.6 shape) and bare `<jobUuid>` (v1.0.7–v1.0.8) for callers that have old ids cached. Resolution order: `Job.result_file_uuid` first, then fall back to `Job.uuid`. The response body always echoes the canonical `result_file_uuid` when the job has one, so old callers learn the new id. Pre-migration jobs with `result_file_uuid IS NULL` keep echoing `result_<jobUuid>` to avoid round-trip breakage.

### 8. `GET /api/m-editor/file-download/{fileId}/`
**Two id shapes:**
- **Integer** (e.g. `2472`) → streams raw `FileUpload` bytes as `application/octet-stream`. Works for archived rows too (until the cleanup cron deletes the bytes; CLAUDE.md backend rule #12).
- **`result_<jobId>`** (e.g. `result_Kx7aB2nQ`) → returns the spec `OutputBatchResultFile` JSON.

Result file response (200):
```json
{
  "id": "result_Kx7aB2nQ",
  "results": [
    {
      "segmentSig": "seg_1",
      "targetId": "tid-001",
      "status": "updated",
      "suggestion": "Le <g1>point d'accès API</g1> ...",
      "issues": [
        { "category": "Terminology", "severity": "major", "comment": "..." }
      ]
    },
    ...
  ]
}
```

### Bonus: `GET /api/m-editor/_demo/run-full-flow/`
Internal-only demo endpoint — hits every M-Editor endpoint end-to-end and returns a JSON trace with curl commands. Argos doesn't use this. Useful for sales demos and manual smoke testing.

### Bonus: `POST /api/m-editor/_test/tag-tenant/`
Test-only utility. Given internal `Client.id` and `Project.id`, ensures both rows carry `tms_client_id` / `tms_project_id`. Auto-generates fresh values (`meditor-c-<nanoid>` / `meditor-p-<nanoid>`) for any side that's currently null; returns existing values unchanged when already set (idempotent). The HTTP analogue of `manage.py provision_meditor_tenant` for already-existing rows — saves a Django shell when an operator needs to expose a customer tenant to Argos quickly. Not part of the Argos contract; the `_test/` URL prefix marks it as a utility. To re-roll a tag, null out the field via Django shell first: `client.tms_client_id = None; client.save(update_fields=["tms_client_id"])`. See `documents/superpowers/specs/2026-05-22-meditor-test-tag-tenant-design.md` for the design rationale.

```bash
curl -X POST http://localhost:8000/api/m-editor/_test/tag-tenant/ \
  -H 'Content-Type: application/json' \
  -d '{"client_id": 2, "project_id": 27}'
```

Response shape:
```json
{
  "client": {"id": 2, "name": "Acme", "tms_client_id": "meditor-c-a1B2c3D4", "was_generated": true},
  "project": {"id": 27, "project_name": "Acme Localization", "tms_project_id": "meditor-p-X9y8Z7w6", "was_generated": false}
}
```

---

## Core Concepts

### Tenant Resolution (`tms_client_id` / `tms_project_id`)

Argos doesn't know our internal integer IDs. Instead, every M-Editor job references the tenant via two free-form strings:
- `tms_client_id` (string, up to 64 chars) — stored on `Client.tms_client_id` (DB-unique when present)
- `tms_project_id` (string, up to 64 chars) — stored on `Project.tms_project_id` (DB-unique when present)

When Argos sends `clientId: "umar_arshad_client"`, the backend does `Client.objects.get(tms_client_id="umar_arshad_client", is_deleted=False)` and resolves to the internal `Client.id`.

**Two ways to provision a tenant:**

1. **Tag an EXISTING client+project** (preferred for real customers — surfaces the customer's real data via M-Editor):
   ```python
   client = Client.objects.get(id=2)
   client.tms_client_id = "umar_arshad_client"
   client.save(update_fields=["tms_client_id"])
   project = Project.objects.get(id=27)
   project.tms_project_id = "umar_jj_project"
   project.save(update_fields=["tms_project_id"])
   ```

2. **Create a dedicated M-Editor tenant** (for fresh testing / pilots):
   ```bash
   python manage.py provision_meditor_tenant \
     --tms-client-id argos_client_1 \
     --tms-project-id argos_meditor_proj_1
   ```
   Idempotent. Creates `Client` + `ClientProfile` (linking the M-Editor system user) + `Project`. Lists existing tagged tenants first.

**Project↔Client consistency:** `MEditorJobCreateView` rejects `clientId` / `projectId` pairs where the project's `ClientProfile.client` doesn't match the client (`409 PROJECT_CLIENT_MISMATCH`). Prevents an Argos client from creating jobs against another tenant's project.

### Status Lifecycle (3 states)

```
created → ai_processing → completed
```

| Value | Meaning |
|---|---|
| `created` | Job persisted, AI kickoff not yet fired (or failed silently) |
| `ai_processing` | Celery `ai_processing_task` is running — Agent 1 + Agent 2 are sequential within this single state. No per-agent boundary at the DB level. |
| `completed` | Both agents finished, `AIProcessingResult` rows written, `QualityResult` computed. `response_file_id` becomes non-null. |

**Read-time translation only** — see `_translate_status_to_meditor` in `views.py`. The underlying legacy pipeline writes more verbose values (`"running"`, `"in-progress"`, `"queued"`, `"ai_completed"`, `"failed"`, `"model_failed"`, etc.) to `Job.ai_processing_status`; we collapse them at serialization time.

**Failure states currently surface as `created`** — a contract gap flagged in the v1.0.6 review (see "Known issues" below).

### M-Editor JSON Format (`InputBatchFile` → `OutputBatchResultFile`)

**Input** — what Argos uploads via `POST /file-upload/`:

```json
{
  "id": "argos_batch_001",
  "sourceLanguage": "en-US",
  "targetLanguage": "fr-FR",
  "segments": [
    {
      "segmentSig": "seg_12345_en_fr_001",
      "source": { "content": "Click <g1>here</g1> to continue.", "wordCount": 4 },
      "target": { "content": "Cliquez <g1>ici</g1> pour continuer.", "targetId": "tid-001" },
      "term": [{ "source": "endpoint", "target": "point d'accès" }]
    }
  ]
}
```

The v2 parser at `apps/lqa/processors/v2/generic_parser.py::_parse_json` extracts:
- `segments[].segmentSig` → `Segment ID` (DataFrame column)
- `segments[].source.content` → `Source` (and `Original Source`)
- `segments[].target.content` → `Target` (and `Original Target`)
- `segments[].target.targetId` → `Target ID` (preserved for round-trip)
- `segments[].source.wordCount`, `segments[].term` — currently dropped (Phase 1)

**Output** — what `GET /file-download/result_<jobId>/` returns:

```json
{
  "id": "result_Kx7aB2nQ",
  "results": [
    {
      "segmentSig": "seg_12345_en_fr_001",
      "targetId": "tid-001",
      "status": "updated",
      "suggestion": "Cliquez <g1>ici</g1> pour continuer.",
      "issues": [
        { "category": "Terminology", "severity": "major", "comment": "..." }
      ]
    }
  ]
}
```

Built by `_build_result_items(job)` in `views.py`. **Iterates the INPUT batch file's segments** (in order) and joins each to its `AIProcessingResult` row by 1-indexed `segment_order`, recovering `segmentSig` / `targetId` from the input. Maps:
- `AIProcessingResult.edited_target` → `suggestion`
- `AIProcessingResult.error_N_category` → `issues[].category`
- `AIProcessingResult.error_N_severity` → `issues[].severity` (lowercased to match spec enum `[major, minor, neutral, critical]`)
- `AIProcessingResult.rationale_N` → `issues[].comment`
- **TM-suppressed slots are dropped** (CLAUDE.md backend rule #15 — `error_N_is_tm_suppressed=True` → skipped)

**Segment-complete by construction (see B9):** because the loop is driven by the INPUT segments — not by the rows that happen to exist — the output always has exactly one item per input segment. A segment with **no** row (AI found it clean, OR the pipeline never wrote one) is emitted as a `no_error` placeholder, never dropped. This subsumes the old "Phase 1 fallback / no AI rows yet" branch: with zero rows, every segment falls through to the placeholder. `_batch_id_for_job(job)` adds the input batch's id (from `FileUpload.headers["batch_id"]`, falling back to re-reading the file's top-level `id`) to the `OutputBatchResultFile` as `batch_id` (spec v1.0.9).

### AI Pipeline Integration (the two-step dance)

`MEditorJobCreateView.post` does **two** kickoff calls in sequence (matches what the internal LQA UI does):

```python
# Step 1: file load + segment_order + status flip to "running"
JobStartService.start_job(job.id)

# Step 2: actual Celery dispatch via ai_processing_task.apply_async
QueueService.add_jobs_to_queue([{"job_id": job.id}])
```

`JobStartService.start_job` internally calls a method named `add_job_to_queue` on `QueueService` that **doesn't exist** (pre-existing bug, logged as silent warning). The explicit second call to `add_jobs_to_queue` (plural — note the different signature) is what actually dispatches Celery. Don't remove either call.

**Both calls are wrapped in `try/except` and are non-fatal** — if AI kickoff fails, the job row is already persisted, the API caller already has a `jobId`, and Argos can poll for status / retry. Errors get logged for ops visibility.

**For AI to actually fire, the following must all be true:**
1. `Job.ai1_provider` AND `Job.ai2_provider` (FK to `AIProvider`) — populated by `_resolve_ai_provider(model_name)` which looks up the provider via `ai_models.yml`
2. `Job.ai1_model_name` AND `Job.ai2_model_name` non-empty strings
3. `Job.source_column == "Source"` AND `Job.target_column == "Target"` (M-Editor jobs don't go through the column-picker UI; we default these explicitly)
4. `AIProvider` rows exist for the resolved providers with valid (non-exceeded) API keys
5. Celery worker is running (`--pool=threads` per backend CLAUDE.md rule #1)

---

## Critical Rules for Developers

1. **Every endpoint sets `authentication_classes = []` + `permission_classes = [AllowAny]`.** Don't add auth without a coordinated migration plan with Argos. The project-wide DRF default is `DualUserJWTAuthentication` + `ApiKeyAuthentication`; M-Editor opts out explicitly.

2. **Every M-Editor row is owned by `m_editor_system@aurix.local`.** Filter by this user to find all M-Editor activity. Seeded by migration `0001_seed_system_user.py`. Never log in as this user (password is set to `"!"` — Django's sentinel for an unusable password).

3. **`tms_client_id` / `tms_project_id` are unique when present** (partial unique indexes). Don't write to these fields directly — use the `provision_meditor_tenant` command or the tagging snippet in "Tenant Resolution" above.

4. **`source_column="Source"` / `target_column="Target"` MUST be set on M-Editor jobs** at creation time. `QueueService.add_jobs_to_queue` rejects jobs without these (its column-config validation). M-Editor jobs don't go through the column-picker UI used by internal LQA jobs, so we set them explicitly in `MEditorJobCreateView`. **If you're tempted to skip this, don't** — the job will get created but never dispatch to Celery.

5. **AI kickoff is the two-step dance.** `JobStartService.start_job` + `QueueService.add_jobs_to_queue`. The former is necessary for file loading + status flip + `LQAFileProcessing` row creation. The latter is what actually fires Celery. Calling only the first one is the silent-failure mode we hit multiple times during the v1 build.

6. **Read-time status translation only.** `_translate_status_to_meditor` is the single place that maps internal pipeline values to the M-Editor enum. Don't try to write M-Editor-specific status values to `Job.status` — the shared task layer would clobber them. **Don't match substrings on `Job.current_step`** to detect AI completion — that field gets set to `"completed"` when the job-creation WIZARD finishes (see `apps/jobs/models.py:622`), long before AI runs. Only trust `Job.ai_processing_status`.

7. **`response_file_id` is null until `status == "completed"`.** Don't populate it early — Argos polls this field as the signal to start downloading. Premature population = Argos downloads an empty result file mid-AI-run.

8. **Result file is built from `AIProcessingResult` rows + the input JSON file** — see `_build_result_items` in `views.py`. The input file is re-parsed on every download request. For batches >500 segments this becomes a hot path; consider caching or materializing as a separate file (currently not implemented).

9. **`segmentSig` and `targetId` MUST round-trip from input to output.** The v2 JSON parser preserves them as `Segment ID` / `Target ID` DataFrame columns. The result-file builder reads them back by joining `AIProcessingResult.segment_order` (1-indexed) to the input file's `segments[]` array by index.

10. **JSON file upload writes `file_upload.headers` with canonical cross-format keys.** `_headers_json` emits `total_row`, `total_rows`, `translation_units`, `total_words`, `total_source_words` — matching what XLSX/CSV/XLIFF parsers emit. **Do not change these key names without auditing every consumer that reads `file_upload.headers`** (at least 3 sites: `MQMAudibleDashboardService._total_segments`, `JobDetailSerializer.get_total_segments`, `apps/lqa/views.py::FileDetailsView.get`).

11. **Severity values are lowercased in `OutputBatchResultItem.issues[].severity`.** Spec enum is `[major, minor, neutral, critical]`. The internal LQA pipeline stores them capitalized (`"Major"`, `"Minor"`, etc.) — `_build_issues_for_result` lowercases at serialization time.

12. **`OutputBatchResultItem.targetId` is `required` in the spec but can be empty string.** For segments where the input JSON had no `target` block (or no `targetId` inside it), we emit `""`. Spec doesn't strictly forbid this but Argos's JSON-schema validator may. Confirm with Argos before strict-validating.

13. **Demo endpoint (`/_demo/run-full-flow/`) provisions a `demo_client` / `demo_project` tenant on first call** and reuses it thereafter. Each call creates one new `FileUpload` + `Job` row. Use `smoke_test_mqm_editor.py --cleanup` to prune.

14. **No model owned by this app.** Don't add migrations to `apps/mqm_editor/migrations/` other than the system-user seed. Schema changes that M-Editor needs go in the owning app (`Client.tms_client_id` is in `clients/migrations/`, `Project.tms_project_id` is in `projects/migrations/`).

---

## Helper Functions in `views.py`

These live alongside the views (would ideally move to `services.py` — see "Known issues" below):

| Helper | Purpose |
|---|---|
| `_system_user()` | Resolve the seeded `m_editor_system@aurix.local` user; raises if migration 0001 hasn't run |
| `_resolve_language(code)` | Best-effort case-insensitive `Language` lookup; returns `None` if missing |
| `_resolve_ai_provider(model_name)` | Map a model string (e.g. `"gpt-5-nano"`) to its `AIProvider` row via `ai_models.yml` |
| `_serialize_job(job, request_body=None)` | Build the spec `JobResponse` from a `Job` row + optional request body (for POST echo) |
| `_translate_status_to_meditor(job)` | Map raw `Job.ai_processing_status` to the M-Editor 3-state enum |
| `_build_result_items(job)` | Build `OutputBatchResultItem[]` from `AIProcessingResult` rows (or Phase 1 stub if none exist) |
| `_build_issues_for_result(ai)` | Map a single `AIProcessingResult`'s 3 error slots to `OutputBatchIssue[]` |
| `_infer_file_type(file_name)` | Map filename → `file_type` enum value for the response (csv/xlsx/xls/json) |
| `_header_names(headers_dict)` | Extract a string-list of column names from the `FileUpload.headers` JSON |

---

## Files M-Editor Depends On (Cross-App)

These aren't in `apps/mqm_editor/` but the M-Editor flow doesn't work without them. **If you change any of these, regression-test the M-Editor end-to-end flow.**

| File | What M-Editor depends on |
|---|---|
| `apps/lqa/processors/v2/generic_parser.py` | `_parse_json`, `_headers_json`, `_load_json` — the entire JSON parsing pipeline |
| `apps/lqa/processors/v2/file_helpers.py` | `.json` extension in `SUPPORTED_EXTENSIONS`, MIME allowlist, magic-byte check |
| `apps/jobs/services/job_start_service.py` | `_load_json_file` (calls v2 GenericFileParser); `.json` branch in `_update_existing_file` (no-op — critical, see "Bug log" below); `.json` branch in `_load_file_to_dataframe` |
| `apps/jobs/services/job_service.py` | `.json` branch in `calculate_word_count_from_source_column` |
| `apps/lqa/models.py::AIProcessingQueue` | `.json` branch in `_get_total_segments_from_job` |
| `apps/lqa/views.py::FileDetailsView` | `.json` branch in `_read_original_file_data` (powers the FE's "FULL SCOPE" card) |
| `apps/clients/models.py::Client` | `tms_client_id` field + unique-when-present constraint |
| `apps/projects/models.py::Project` | `tms_project_id` field + unique-when-present constraint |
| `apps/jobs/models.py::Job` | `Job.user` (M-Editor system user), `Job.source_column` / `target_column`, `Job.ai_processing_status`, all the stage status fields |
| `apps/lqa/models.py::AIProcessingResult` | The output payload of the AI pipeline that powers the result file download |
| `apps/quality/models.py::QualityFramework` | Argos picks one of these by id; rows must be client-scoped |
| `apps/term_base/models.py::TermBaseConfig` | Argos can list these per client (read-only — Argos doesn't create them) |
| `apps/style_guide/models.py::StyleGuideConfig` | Same as TermBase |
| `apps/ai_providers/models.py::AIProvider` | `_resolve_ai_provider` looks these up by provider string (`openai` / `anthropic` / `google`) |

---

## Spec — `documents/mqm-editor/Api List.yml`

Versioned. **Current: v1.0.6.** Changelog inline at the top of the file:

| Version | What changed |
|---|---|
| 1.0.1 | Initial spec — four-state status enum, `ai_provider_model_3` present, `arbitrator` field present, URLs scattered across `/api/lqa/`, `/api/ai-providers/`, `/api/jobs/m-editor/`, `/api/quality/clients/.../quality-frameworks` |
| 1.0.2 | Moved all paths under `/api/mqm-editor/*` to avoid colliding with internal endpoints |
| 1.0.3 | Removed `ai_provider_model_3` from `JobCreateRequest` and `JobResponse`. Confirmed two-agent pipeline. |
| 1.0.4 | `response_file_id` becomes `null` until `status == "completed"`. Removed `arbitrator` field from `JobCreateRequest`. |
| 1.0.5 | URL namespace rename from `/api/mqm-editor/*` → `/api/m-editor/*` (matches the M-Editor product name). |
| 1.0.6 | Status enum collapsed from 4 states (`created / ai_1_processing / ai_2_processing / completed`) to 3 (`created / ai_processing / completed`). The legacy pipeline doesn't distinguish Agent 1 from Agent 2 at the DB level; the previous 4-state contract promised something we couldn't honestly observe. |

**Argos's spec-generated client should target v1.0.6.** Any client generated from v1.0.5 or earlier will:
- Expect a 4-state status enum (will fail on `ai_processing` since their generated enum doesn't include it)
- Try to send `arbitrator` (silently ignored by us, fine)
- Try to send `ai_provider_model_3` (silently ignored, fine)

---

## Bug Log — What We Hit and Why (Anti-Regression Reference)

Every entry here is a real bug we tripped over during the v1 build. Re-introducing any of these will silently break Argos's flow.

### B1. Premature `completed` status (fixed v1.0.6)
**Symptom:** API returns `status: "completed"` while Agent 2 is mid-flight.
**Root cause:** `_translate_status_to_meditor` was loosely matching `"completed" in job.current_step`. But `Job.current_step` gets set to `"completed"` when the **job-creation wizard** finishes (see `apps/jobs/models.py:622`), long before AI runs.
**Fix:** Only trust `Job.ai_processing_status == "completed"`. Drop all `current_step` substring matches.
**Don't re-introduce:** Any "is this completed?" check that reads `current_step`. That field overloads three concepts (wizard step, AI stage, review stage).

### B2. File corruption — JSON written as CSV (fixed)
**Symptom:** Second attempt to start a job on the same JSON file fails with `CorruptFileError: File does not start with a JSON object or array`.
**Root cause:** `JobStartService._update_existing_file` had a fall-through `else: df.to_csv(original_path, ...)` clause that overwrote the original `.json` file with CSV content (keeping the `.json` extension). On second job-start, the magic-byte check correctly rejected the CSV-as-JSON.
**Fix:** Added an explicit `elif file_extension == ".json": pass` branch — JSON files are never rewritten. The AI pipeline reads segments from in-memory `context_data["segments_data"]` (CLAUDE.md backend rule #16), not from disk, so persisting `segment_order` back to disk was unnecessary anyway.
**Don't re-introduce:** Don't add any "write the segment_order back to disk for JSON" logic.

### B3. AI never dispatches — wrong method name (pre-existing in JobStartService)
**Symptom:** Job created, `status: "ai_processing"` returned, but Celery logs show nothing. `AIProcessingResult.count() == 0` forever.
**Root cause:** `JobStartService.start_job` internally calls `QueueService.add_job_to_queue` (singular) which **doesn't exist** — the actual method is `add_jobs_to_queue` (plural, takes a list). The AttributeError gets caught by a broad `except Exception` and logged as a warning. Pre-existing bug that affects internal LQA jobs too — they work because the internal UI also calls `QueueService.add_jobs_to_queue` separately.
**Fix:** `MEditorJobCreateView.post` calls **both** `JobStartService.start_job(job.id)` (for file loading + status flip) AND `QueueService.add_jobs_to_queue([{"job_id": job.id}])` (for the actual Celery dispatch). Don't remove either call.
**Don't re-introduce:** Trusting that `JobStartService.start_job` enqueues. It doesn't.

### B4. Queue add silently rejected — missing `source_column` (fixed)
**Symptom:** Job created, `JobStartService.start_job` succeeds, but `QueueService.add_jobs_to_queue` returns `success=False` with no clear error. `AIProcessingQueue.count() == 0`.
**Root cause:** `add_jobs_to_queue` has a validation: `if not job.source_column or not job.target_column: fail`. M-Editor jobs don't go through the column-picker UI used by internal LQA jobs, so these fields were never set.
**Fix:** `MEditorJobCreateView` sets `source_column="Source"` / `target_column="Target"` explicitly in `job_kwargs`. The v2 JSON parser always emits these column names.
**Don't re-introduce:** Don't omit these in `job_kwargs`. The values are M-Editor-specific defaults tied to the v2 JSON parser's output schema.

### B5. AI never starts — missing AIProvider FKs (fixed)
**Symptom:** `JobStartService.start_job` returns `ai_processing_started=False` even though models were supplied.
**Root cause:** `JobStartService.start_job` only enqueues when `job.ai1_provider AND job.ai2_provider AND ai1_model_name AND ai2_model_name`. We were setting model names (strings) but not the FKs to `AIProvider` rows.
**Fix:** `_resolve_ai_provider(model_name)` looks up the provider via `ai_models.yml` (maps model → provider string) then queries `AIProvider.objects.filter(provider=provider_name).first()`. Set `job_kwargs["ai1_provider"]` / `ai2_provider"]` to the resolved rows.
**Don't re-introduce:** Don't pass only model name strings without resolving the provider FKs.

### B6. `0 Words` / `0 Segments` in the FE job-detail UI (fixed)
**Symptom:** FE shows `FULL SCOPE: 0 Words / 0 Segments` and `ANALYSIS SCOPE: 0 Words / 0 Segments` for M-Editor jobs.
**Root cause:** Four-layered bug:
1. `FileUpload.headers` for JSON files emitted `segment_count` but not the canonical `total_row` / `total_rows` / `translation_units` keys that downstream consumers read.
2. `JobService.calculate_word_count_from_source_column` had no `.json` branch — fell through to `else: return None`.
3. `AIProcessingQueue._get_total_segments_from_job` had no `.json` branch — fell through to `LQASegment.objects.filter(job=job).count()` which is 0 for M-Editor jobs.
4. `apps/lqa/views.py::_read_original_file_data` (powers the FE's FULL SCOPE card) had no `.json` branch — returned `None`.
**Fix:** All four sites patched. `_headers_json` now emits canonical keys (so the headers-readers work without per-format dispatch). The three file-readers each got their own `.json` branch using `GenericFileParser`.
**Don't re-introduce:** Any new "count words/segments for a file" function should route through `GenericFileParser` instead of having its own format dispatch.

### B7. `ai_provider_model_3` round-tripped on POST but null on GET (resolved by removal)
**Symptom:** POST `/jobs/` returned ai3 in the response; GET `/jobs/<id>/` returned null. Inconsistent.
**Root cause:** `ai_provider_model_3` was echoed from the request body on POST but not persisted at the DB level. GET had nothing to read.
**Initial fix:** Added `Job.ai3_model_name` column (migration 0015), set from `job_kwargs`, read on GET.
**Final fix:** Decided the third agent isn't actually in scope for the 2-agent M-Editor pipeline. Removed the field entirely (migration 0016 reverses 0015). Spec bumped to v1.0.3 with the field removed.
**Don't re-introduce:** Don't add `ai_provider_model_3` back without a real third-agent implementation. The legacy AI pipeline runs two agents.

### B8. `ai_batch_size` required in spec but unused by us
**Symptom:** Argos has to send `ai_batch_size: 700` in every POST `/jobs/` body for no reason.
**Root cause:** Spec marked it required; impl validated and accepted but `Job.ai_batch_size` already has a `default=700` at the model level.
**Fix:** `ai_batch_size` is **optional** in `JobCreateRequestSerializer`. If sent, the value is honored; if omitted, the platform default applies. Documented as a deviation in the spec changelog.
**Don't re-introduce:** Don't mark it required again.

### B9. Result file dropped the first N segments (only the tail came back)
**Symptom:** A 137-segment batch downloaded as only 37 results, and the first result was input segment #101 — the leading ~100 segments were silently missing.
**Root cause:** Two compounding issues in the AI pipeline + result builder:
  1. The async pipeline's resume path (`_process_job_async_with_context_and_progress`) trusted the **Redis checkpoint** (`_A1_DONE_KEY` / `_A2_DONE_KEY`) to decide which segments to skip. That checkpoint records Agent-1 *detection* and advances every 50 completions — **before** `AIProcessingResult` rows are persisted (rows are written at end-of-run by `_save_pipeline_results` + `_ensure_all_segments_have_results`). When `ai_processing_task` hits a transient DB-connection error it **auto-retries with `resume=True`** (`apps/lqa/tasks.py`); the resume then removed the ~100 checkpointed-but-never-persisted segments from the DataFrame, so they never got a row. The oddly-specific "100" is the checkpoint granularity — two writes of 50 for a 137-segment file.
  2. `_build_result_items` emitted **one item per existing row**, so missing rows = silently missing output segments.
**Fix:**
  - Resume now derives its skip-set from **persisted `AIProcessingResult` rows** (`AIProcessingService._persisted_segment_orders`), NOT the Redis checkpoint. A segment is "done" only when its result is durable; anything without a row is reprocessed (self-healing). Only the `resume=True` paths change — the normal completion path is untouched.
  - `_build_result_items` is now driven by the **input segments**, emitting a `no_error` placeholder for any segment with no row — so a missing row can never drop a segment from Argos's file.
**Don't re-introduce:**
  - Don't make resume skip segments based on the Redis checkpoint (or any "detected" signal that isn't a persisted row).
  - Don't iterate `AIProcessingResult` rows to build the result file; iterate the input segments and look up rows by `segment_order`.
**Note (blast radius):** the resume change is in the shared AI pipeline, so it also closes the same latent loss for **internal** pause/resume jobs. Because results persist only at end-of-run, a resumed job reprocesses from the last durable state (slower, but correct). There's no automated harness for the async pipeline; the fix is covered by unit tests on `_persisted_segment_orders` + the result-builder completeness test in `tests/test_endpoints.py` (`ResultFileSegmentCompletenessTests`, `AIProcessingResumeSkipSetTests`). **Verify internal pause/resume on staging.**

---

## Testing

### Unit + integration tests
[`apps/mqm_editor/tests/test_endpoints.py`](tests/test_endpoints.py) covers:
- AI providers list (with and without `AIProvider` rows)
- Quality frameworks per client (happy + 404)
- Term bases per client (happy + 404)
- Style guides per client (happy + 404)
- Job create (happy + every error path)
- Job detail (happy + 404)
- File download (integer id happy path)

**Gaps the audit flagged (not yet implemented):**
- JSON upload happy path (only test is the integer file-id download)
- `_translate_status_to_meditor` regression test (the wizard-completed-but-AI-mid-flight case → must return `ai_processing`, not `completed`)
- `_build_result_items` (both branches: with `AIProcessingResult` rows, and Phase 1 stub)
- `_build_issues_for_result` (severity normalization, TM suppression skip)
- Result-file download (`result_<jobId>`)
- AI kickoff path with mocked `JobStartService` + `QueueService`

### End-to-end smoke test
[`backend/scripts/smoke_test_mqm_editor.py`](../../scripts/smoke_test_mqm_editor.py) — hits the live server (HTTP, no auth header) and walks through all 8 endpoints. Uses a deterministic `smoke_client_1` / `smoke_proj_1` tenant. Pre-provisions via Django ORM; pass `--cleanup` to delete the tenant + uploaded files + created jobs after.

```bash
./Virtualenv/bin/python scripts/smoke_test_mqm_editor.py --base-url http://localhost:8000
```

### Manual demo
`GET /api/m-editor/_demo/run-full-flow/` exercises every endpoint end-to-end and returns a JSON trace with curl commands. Useful for showing Argos's team what the API behavior looks like.

---

## Known Issues / Phase 2 Work

### Layering (from feature review)
1. **`MEditorJobCreateView.post` is ~220 lines** — does 8 distinct things (validate, resolve client, resolve project, check consistency, resolve file, resolve QF, resolve languages, build job, kick off AI). Extract to `apps/mqm_editor/services.py::MEditorJobService.create_job(body)`. Views become HTTP-only.
2. **Module-level helpers in `views.py` should be service methods** — `_resolve_language`, `_resolve_ai_provider`, `_serialize_job`, `_translate_status_to_meditor`, `_build_result_items`, `_build_issues_for_result`. Move to `services.py` or `transforms.py`.
3. **Lazy imports inside view methods** — there's no actual circular dependency. Lift to top-level for clarity.

### ORM efficiency (from feature review)
1. **`_serialize_job` walks `project.client.client` without `select_related`** — triggers 3 follow-up queries (Job → Project → ClientProfile → Client) on every GET. Fix: add `.select_related("project__client__client", "user")` to job lookups.
2. **`Client.objects.get(tms_client_id=..., is_deleted=False)` repeated in 5 endpoints** — extract `_resolve_meditor_client(tms_client_id) -> Client` helper.
3. **`_build_result_items` re-reads the input file on every download** — for batches >500 segments this is hot. Cache in Redis or materialize the result JSON to disk once when AI completes.

### Contract gaps (from feature review)
1. **Failure states surface as `created`** — `ai_processing_status="failed"` / `"model_failed"` / `"cancelled"` all map to `created` in the M-Editor enum. Argos can't detect a failed job; it'll poll forever. **Either add `failed` to the enum (v1.0.7) or include a `last_error` field in JobResponse.**
2. **`OutputBatchResultItem.targetId` may be `""`** — spec says it's required and `format: uuid`. Empty string is technically a string but Argos's strict JSON-schema validator may reject. Confirm with Argos.
3. **No throttling** — public, unauthenticated endpoints. A misbehaving Argos client could DOS file-upload. Add `AnonRateThrottle` before v2.
4. **No pagination** on list endpoints (`/quality-frameworks/`, `/term-bases/`, `/style-guides/`, `/ai-providers/`). Add `StandardPagination`.

### Cosmetic
1. **`SWAGGER_TAG = "MQM Editor (Public API)"`** — stale after the URL rename. Update to `"M-Editor (Public API)"` for consistency with the spec.
2. **`operation_id="mqm_editor_*"`** — Argos's generated client class names will be `MqmEditor*` not `MEditor*`. Cosmetic but inconsistent.

### Schema follow-ups
1. **File-reading is distributed across 4+ sites with per-format dispatches** — each new format requires updating every site. The whack-a-mole pattern. **Cleanest fix: route every file-read through `GenericFileParser`** (already canonical for JSON). Touches:
   - `apps/jobs/services/job_service.py::calculate_word_count_from_source_column`
   - `apps/lqa/models.py::AIProcessingQueue._get_total_segments_from_job`
   - `apps/lqa/views.py::_read_original_file_data`
   - Any future "open and re-parse" call

---

## Environment Setup

### Local
```bash
# 1. Start the dev server
cd backend
./Virtualenv/bin/python manage.py runserver

# 2. Provision a test tenant
./Virtualenv/bin/python manage.py provision_meditor_tenant \
  --tms-client-id argos_client_1 \
  --tms-project-id argos_meditor_proj_1

# 3. Start Celery (required for AI processing to actually run)
./Virtualenv/bin/celery -A config.celery worker --pool=threads --concurrency=4 -Q ai,default

# 4. Hit the public API
curl -s http://localhost:8000/api/m-editor/ai-providers/ | python3 -m json.tool
```

### Staging
Coolify-managed container. To provision a tenant on staging:
```bash
# from the staging server
docker exec -it <django-web-container> bash -l
python manage.py provision_meditor_tenant --tms-client-id <id> --tms-project-id <id>
exit
```
Container name format: `sxrbpdpgdu15va77l75kxqfn-*` (the Python web container on port 8000 — not the Celery worker `k11z6ln8z1vb1svqo1toiy7i-*` or the uvicorn service).

---

## Decision Log (Phase 1 — locked)

| Decision | Why |
|---|---|
| **Phase 1 is fully public (no auth)** | Argos's M-Editor doesn't have JWT issuance against our backend; deferring auth to v2 unblocks integration |
| **Single system user owns all M-Editor rows** | Operators can filter every M-Editor row with one `User(email=...)` lookup; simpler than per-tenant user creation |
| **Tenant identified by free-form `tms_*_id` strings** | Argos owns their own identity scheme; we don't impose ours. Strings are stored on existing `Client` / `Project` tables to avoid a parallel tenant model |
| **Two-agent pipeline (not three)** | The internal LQA flow is two-agent; M-Editor matches that. Spec previously had `ai_provider_model_3` — removed in v1.0.3 |
| **3-state status enum** (`created → ai_processing → completed`) | The legacy pipeline doesn't distinguish Agent 1 vs Agent 2 at the DB level. Honest reflection of observable state |
| **`response_file_id` null until `completed`** | Prevents Argos from polling the download endpoint mid-AI-run with a half-baked result file |
| **JSON parser owns the canonical header keys** (`total_row`, `total_words`, etc.) | Avoids per-consumer format dispatch for the 3+ sites that read `file_upload.headers` |
| **AI kickoff is intentionally non-fatal** | Job row gets persisted regardless of kickoff success — Argos gets a `jobId` immediately, can poll / retry. Silent kickoff failure is logged for ops |
| **No webhooks** | Argos polls. Cleaner contract for v1; webhooks deferred to v2 when we add auth |

---

## Contact / Ownership

- **External integrator:** Argos's M-Editor team (their architect is the spec author of `Api List.yml`)
- **Spec document:** [`documents/mqm-editor/`](../../../documents/mqm-editor/) — README, ADR, requirements, meeting notes, plan
- **Internal owners:** Backend team (the same folks who own the LQA pipeline this app wraps)

When in doubt about the contract, **read the spec first** — it's the source of truth for what Argos's client expects, and any deviation here needs to be either reflected in the spec or documented as a known deviation in this file.
