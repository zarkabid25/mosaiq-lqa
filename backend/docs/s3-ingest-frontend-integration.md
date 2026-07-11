# S3 ingest — frontend integration guide

> **Audience**: frontend engineer wiring the existing S3 modal in
> `multi-file-job-creation-page.tsx` to the real backend endpoints.
> The modal UI is already built; only the data layer needs swapping
> from mock to real.
>
> **Backend PR**: feat/s3-ingest-backend → staging.
> **Backend spec**: [`backend/docs/superpowers/specs/2026-05-20-s3-ingest-backend-design.md`](superpowers/specs/2026-05-20-s3-ingest-backend-design.md)
> **Local dev (no Docker)**: [`backend/docs/s3-ingest-local-dev.md`](s3-ingest-local-dev.md)

---

## 1. What's already in place vs. what you're doing

| Side | Status |
|---|---|
| Backend endpoints | ✅ Shipped behind `S3_INGEST_ENABLED` flag |
| FE modal UI | ✅ Already built (this PR keeps it) |
| FE mock data + handlers | ❌ **Your job to replace** |
| FE polling for queued imports | ❌ **Your job to add** |

The three backend endpoints to integrate with:

```
POST /api/projects/<project_id>/s3/list/                              200
POST /api/projects/<project_id>/s3/import/                            202
GET  /api/projects/<project_id>/s3/imports/<file_upload_id>/status/   200
```

All three require `Authorization: Bearer <JWT>` and the user must have
access to `<project_id>` (same project-membership rules as the rest of
the app — admin / project_manager / 'client' role with matching
ClientProfile / CustomerUser scoped to their client).

---

## 2. Endpoint contracts (verbatim)

### 2.1 `POST /api/projects/<project_id>/s3/list/`

Resolves the pasted URL into `(bucket, prefix, region)` and returns the
supported files at that prefix.

**Request body**:
```json
{
  "bucket_url": "s3://mosaiq-dev-test/q4-2026/source-files/",
  "region": "eu-west-1"
}
```
- `bucket_url` — `s3://...` or `https://<bucket>.s3.<region>.amazonaws.com/...` or `https://s3.<region>.amazonaws.com/<bucket>/...`
- `region` — optional override; otherwise inferred from the URL or `get_bucket_location`

**200 OK**:
```json
{
  "bucket": "mosaiq-dev-test",
  "prefix": "q4-2026/source-files/",
  "files": [
    {
      "key": "q4-2026/source-files/sample.csv",
      "name": "sample.csv",
      "size": 106,
      "modified": "2026-05-20T10:01:03Z"
    },
    {
      "key": "q4-2026/source-files/sample.xliff",
      "name": "sample.xliff",
      "size": 485,
      "modified": "2026-05-20T10:01:03Z"
    }
  ]
}
```

The backend already filters by supported extensions (`.xliff`,
`.mqxliff`, `.mxliff`, `.sdlxliff`, `.xtmxliff`, `.xlf`, `.xlsx`,
`.xls`, `.csv`, `.tsv`) and caps at 1000 entries — render whatever it
returns.

### 2.2 `POST /api/projects/<project_id>/s3/import/`

Takes the selected keys (from the modal checkboxes), pre-creates
`FileUpload` stub rows synchronously, returns the IDs. The actual
download happens in a Celery worker — you'll need to poll the status
endpoint to know when each one is ready.

**Request body**:
```json
{
  "bucket": "mosaiq-dev-test",
  "region": "us-east-1",
  "keys": [
    "q4-2026/source-files/sample.csv",
    "q4-2026/source-files/sample.xliff"
  ]
}
```
- `region` is optional (same as list endpoint)
- `keys` is 1–100 strings; the user's selected files

**202 Accepted**:
```json
{
  "imports": [
    { "key": "q4-2026/source-files/sample.csv",   "status": "queued",   "file_upload_id": 123 },
    { "key": "q4-2026/source-files/sample.xliff", "status": "deduped",  "file_upload_id": 99  },
    { "key": "q4-2026/source-files/huge.xlsx",    "status": "rejected", "error": { "code": "s3_size_cap_exceeded", "message": "..." } }
  ]
}
```

Three possible per-key statuses:

| status | What it means | What to do |
|---|---|---|
| `queued` | New import — download is enqueued. | Start polling `/status/`. |
| `deduped` | Same `(bucket, key, etag)` was already imported into this project. The existing `file_upload_id` is returned. | Treat as instantly ready (no polling needed). |
| `rejected` | Per-key failure (size cap, missing object, etc.) — `error` is set, no `file_upload_id`. | Show the error inline next to the file row; don't poll. |

**A partial-success response is normal** — the whole request still
returns 202 even if some keys are rejected. Don't treat a mixed
response as an error.

### 2.3 `GET /api/projects/<project_id>/s3/imports/<file_upload_id>/status/`

Poll while `status === "queued"`.

**200 OK**:
```json
{
  "file_upload_id": 123,
  "parse_status": "pending",
  "error": null
}
```

`parse_status` transitions:

| Value | Meaning |
|---|---|
| `pending` | Worker hasn't finished downloading + parsing yet. **Keep polling.** |
| `validated` | Download + extension/magic check OK. ✅ **Stop polling.** Hand off to the existing job-creation pipeline as if it came from drag-and-drop. |
| `failed` | Terminal failure. **Stop polling.** `error` is populated with `{code, message}`. |
| `parsed` | Full parse complete (later stage). Treat the same as `validated`. |

Note: this endpoint stays open even if the feature flag is later
flipped off — rows queued before the flip can finish processing.

---

## 3. Error envelope — codes and recommended UX

Every 4xx / 5xx returns this exact shape:

```json
{ "error": { "code": "<machine_code>", "message": "<human_message>", "details": { ... } } }
```

The backend `message` is generic (won't expose internals). **Map by
code** to your customer-facing copy. Suggested mapping:

| HTTP | code | Suggested FE message |
|---|---|---|
| 400 | `invalid_bucket_url` | "That doesn't look like a valid S3 bucket URL. Use `s3://bucket/prefix/` or the HTTPS form." |
| 400 | `bucket_wrong_region` | "Bucket is in a different region. Pick the right region above and try again." |
| 400 | `bucket_list_too_large` | "More than 1000 files at that prefix — narrow the prefix and try again." |
| 400 | `s3_size_cap_exceeded` | "File is too large to import (limit 200 MB)." (Inline, per-file in the import response.) |
| 403 | `bucket_access_denied` | "MosAIQ doesn't have read access to that bucket. Contact support to onboard it." |
| 403 | (DRF default — no `code`) | "You don't have access to this project." |
| 404 | `bucket_not_found` | "Bucket or object not found. Check the URL." |
| 502 | `bucket_upstream_error` | "Couldn't reach S3. Try again in a minute." |
| 503 | `feature_disabled` | "S3 import is coming soon. Stay tuned!" (Or hide the button entirely.) |

The `feature_disabled` 503 is what you'll see in **prod for now**
(flag stays off until SRE provisions the IAM role). Local dev with
LocalStack/moto_server has it on.

---

## 4. Code to swap in `multi-file-job-creation-page.tsx`

Today's mock state ([`multi-file-job-creation-page.tsx`](../../frontend/components/job-creation-multi/multi-file-job-creation-page.tsx)):

```ts
// REMOVE these — they're only test fixtures
const S3_MOCK_FILES: S3BucketFile[] = [ ... ];
const S3_DEFAULT_SELECTION = new Set<string>([ ... ]);
```

### 4.1 `handleS3Submit` — call the list endpoint

**Before** (line ~135):
```ts
const handleS3Submit = () => {
  const trimmed = s3BucketUrl.trim();
  if (!trimmed) return;
  const { bucket, path } = parseS3Url(trimmed);
  setS3Connection({ ... });
  setS3SelectedFiles(new Set(S3_DEFAULT_SELECTION));
  closeS3Dialog();
};
```

**After**:
```ts
const handleS3Submit = async () => {
  const trimmed = s3BucketUrl.trim();
  if (!trimmed) return;

  try {
    setS3Loading(true);
    const { bucket, prefix, files } = await s3IngestService.listFiles(
      projectId,
      { bucket_url: trimmed, region: s3Region || undefined },
    );
    setS3Connection({
      name: s3ConnectionName || bucket,
      bucket,
      path: prefix,
      region: s3Region || "us-east-1",
    });
    setS3Files(files);
    setS3SelectedFiles(new Set(files.map(f => f.key))); // default: all
    closeS3Dialog();
  } catch (err) {
    setS3Error(humanMessageFromError(err));
  } finally {
    setS3Loading(false);
  }
};
```

Note: the backend returns `key` (full prefix + name); use `key` as the
selection identity, not `name` (mocks used `name` but keys can collide
across folders).

### 4.2 `handleS3Import` — call the import endpoint + start polling

**Before** (line ~183):
```ts
const handleS3Import = () => {
  toast.info(`${s3SelectedFiles.size} file(s) queued from S3. Import coming soon.`);
  setS3Connection(null);
  setS3SelectedFiles(new Set(S3_DEFAULT_SELECTION));
};
```

**After**:
```ts
const handleS3Import = async () => {
  if (!s3Connection || s3SelectedFiles.size === 0) return;

  try {
    setS3Importing(true);
    const { imports } = await s3IngestService.importKeys(projectId, {
      bucket: s3Connection.bucket,
      region: s3Connection.region,
      keys: Array.from(s3SelectedFiles),
    });

    // Surface rejected files inline (size cap, etc.); don't poll those.
    const rejected = imports.filter(i => i.status === "rejected");
    if (rejected.length > 0) {
      rejected.forEach(r =>
        toast.error(`${r.key}: ${r.error?.message ?? "rejected"}`)
      );
    }

    // queued + deduped both have file_upload_id; deduped is instantly ready.
    const queued = imports.filter(i => i.status === "queued" && i.file_upload_id);
    const deduped = imports.filter(i => i.status === "deduped" && i.file_upload_id);

    // Hand the deduped ones directly to the existing addFiles flow.
    deduped.forEach(d => addFilesFromBackendId(d.file_upload_id!));

    // Poll the queued ones; promote to addFiles when each goes 'validated'.
    queued.forEach(q => pollUntilReady(projectId, q.file_upload_id!));

    setS3Connection(null);
    setS3SelectedFiles(new Set());
  } catch (err) {
    toast.error(humanMessageFromError(err));
  } finally {
    setS3Importing(false);
  }
};
```

`addFilesFromBackendId` / `pollUntilReady` are helpers you'll add — see
the service skeleton in §5.

### 4.3 Render real files (not the mock array)

Replace every `S3_MOCK_FILES` reference with the `s3Files` state set in
4.1:

```diff
-  {S3_MOCK_FILES.length} files
+  {s3Files.length} files

-  {s3SelectedFiles.size === S3_MOCK_FILES.length ? "Clear all" : "Select all"}
+  {s3SelectedFiles.size === s3Files.length ? "Clear all" : "Select all"}

-  {S3_MOCK_FILES.map((file) => { ... })}
+  {s3Files.map((file) => { ... })}
```

Selection identity changes from `file.name` to `file.key` for the
reasons in 4.1.

### 4.4 Drop the local `parseS3Url`

The backend parses the URL itself. You can keep `parseS3Url` for
client-side preview (showing "bucket: X, prefix: Y" before submit), but
**don't** use it as the source of truth — submit the raw `bucket_url`
to the list endpoint and use whatever it returns. If the user pastes a
malformed URL the backend returns `400 invalid_bucket_url` with the
explanation.

---

## 5. Skeleton files to create

### 5.1 `frontend/services/s3IngestService.ts`

```ts
import { apiRequest } from "./api";

export type S3BucketFile = {
  key: string;
  name: string;
  size: number;
  modified: string; // ISO 8601
};

export type S3ListRequest = {
  bucket_url: string;
  region?: string;
};

export type S3ListResponse = {
  bucket: string;
  prefix: string;
  files: S3BucketFile[];
};

export type S3ImportEntry = {
  key: string;
  status: "queued" | "deduped" | "rejected";
  file_upload_id?: number;
  error?: { code: string; message: string; details?: unknown };
};

export type S3ImportRequest = {
  bucket: string;
  region?: string;
  keys: string[];
};

export type S3ImportResponse = { imports: S3ImportEntry[] };

export type S3ParseStatus = "pending" | "validated" | "parsed" | "failed";

export type S3ImportStatus = {
  file_upload_id: number;
  parse_status: S3ParseStatus;
  error: { code: string; message: string } | null;
};

export const s3IngestService = {
  listFiles(projectId: number, body: S3ListRequest) {
    return apiRequest<S3ListResponse>({
      method: "POST",
      url: `/api/projects/${projectId}/s3/list/`,
      data: body,
    });
  },

  importKeys(projectId: number, body: S3ImportRequest) {
    return apiRequest<S3ImportResponse>({
      method: "POST",
      url: `/api/projects/${projectId}/s3/import/`,
      data: body,
    });
  },

  getImportStatus(projectId: number, fileUploadId: number) {
    return apiRequest<S3ImportStatus>({
      method: "GET",
      url: `/api/projects/${projectId}/s3/imports/${fileUploadId}/status/`,
    });
  },
};
```

### 5.2 `frontend/reactQuery/hooks/use-s3-ingest.ts`

```ts
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  s3IngestService,
  type S3ImportRequest,
  type S3ListRequest,
} from "@/services/s3IngestService";

export function useS3ListMutation(projectId: number) {
  return useMutation({
    mutationFn: (body: S3ListRequest) =>
      s3IngestService.listFiles(projectId, body),
  });
}

export function useS3ImportMutation(projectId: number) {
  return useMutation({
    mutationFn: (body: S3ImportRequest) =>
      s3IngestService.importKeys(projectId, body),
  });
}

// Poll every 2s while parse_status === "pending".
export function useS3ImportStatus(
  projectId: number,
  fileUploadId: number | null,
) {
  return useQuery({
    enabled: fileUploadId !== null,
    queryKey: ["s3-import-status", projectId, fileUploadId],
    queryFn: () =>
      s3IngestService.getImportStatus(projectId, fileUploadId as number),
    refetchInterval: (query) =>
      query.state.data?.parse_status === "pending" ? 2000 : false,
  });
}
```

### 5.3 Polling helper (inside the component, or extracted)

```ts
async function pollUntilReady(
  projectId: number,
  fileUploadId: number,
  onReady: (id: number) => void,
  onFailed: (id: number, error: { code: string; message: string }) => void,
) {
  while (true) {
    const status = await s3IngestService.getImportStatus(projectId, fileUploadId);
    if (status.parse_status === "validated" || status.parse_status === "parsed") {
      onReady(fileUploadId);
      return;
    }
    if (status.parse_status === "failed") {
      onFailed(fileUploadId, status.error ?? { code: "unknown", message: "" });
      return;
    }
    await new Promise(r => setTimeout(r, 2000));
  }
}
```

If you prefer to keep state in React Query, use `useS3ImportStatus`
inside a per-file component that mounts when the import starts and
unmounts when `parse_status !== "pending"`.

---

## 6. Wiring imported files into the existing job pipeline

Files imported from S3 land as ordinary `FileUpload` rows —
indistinguishable downstream from drag-and-drop uploads. The existing
multi-file job context (`useMultiFileJob`) already has an `addFiles`
listener that takes `FileUpload` data.

For each successful import, fetch the FileUpload via the existing
endpoint (`GET /api/lqa/file-upload/<file_id>/`) and feed it into
`addFiles`, OR have the FE call a thin "attach existing FileUpload to
this draft" endpoint if you've already built one. Either way the
downstream flow (column mapping, AI provider config, etc.) is unchanged
from the drag-and-drop path.

---

## 7. Local testing checklist (no AWS account required)

The backend has a no-Docker local dev path documented in
[`backend/docs/s3-ingest-local-dev.md`](s3-ingest-local-dev.md):

```bash
# Terminal 1
./scripts/start_local_s3.sh

# Terminal 2
./Virtualenv/bin/python scripts/seed_local_s3.py

# Terminal 3
export AWS_S3_ENDPOINT_URL=http://localhost:4566
export AWS_ACCESS_KEY_ID=test
export AWS_SECRET_ACCESS_KEY=test
export S3_INGEST_ENABLED=True
./Virtualenv/bin/python manage.py runserver
./Virtualenv/bin/celery -A config worker --pool=threads --concurrency=4
```

With that running, in the FE:

- [ ] Open Create Job → S3 import modal
- [ ] Paste `s3://mosaiq-dev-test/q4-2026/source-files/` → click Fetch files
- [ ] List response renders both seeded files (`sample.csv`, `sample.xliff`)
- [ ] Select both → click Import → 202 with two `queued` entries
- [ ] Status endpoint flips `pending → validated` within a couple of seconds
- [ ] Files appear as tabs in the multi-file job UI, ready for column mapping
- [ ] Re-import the same files → response has `deduped`, not `queued`, with the same `file_upload_id`s
- [ ] Paste a bad URL (`ftp://nope/`) → 400 `invalid_bucket_url`
- [ ] Paste a non-existent bucket → 404 `bucket_not_found`
- [ ] Set `S3_INGEST_ENABLED=False`, restart Django → 503 `feature_disabled`

---

## 8. What you do NOT need to change

- **The modal layout / styling** — keep the existing JSX, only swap the
  data behind it.
- **`parseS3Url`** for client-side preview — fine to keep as cosmetic
  validation. Just don't use it as the source of truth.
- **`useMultiFileJob` context** — files from S3 plug into the same
  `addFiles` listener as drag-and-drop.
- **Authentication / interceptors** — the existing `apiRequest` already
  attaches the JWT and handles refresh.

---

## 9. Open questions / handoff notes

- **Region UX**: the modal currently has a `region` text field. We
  recommend leaving it optional (backend falls back to
  `get_bucket_location`). If the user pastes a virtual-hosted URL with
  a region in it, you could pre-fill the field.
- **Per-file size**: list response includes `size` in bytes — consider
  pre-warning users before import if any selected file is > 200 MB
  (the per-file cap), so they don't get a `rejected` on submit.
- **Default selection**: the mock had "first 3 files selected by
  default". Spec is silent on this — recommend selecting **none** by
  default for real listings so users explicitly opt in.

---

## 10. Reference

- Backend design spec: [`backend/docs/superpowers/specs/2026-05-20-s3-ingest-backend-design.md`](superpowers/specs/2026-05-20-s3-ingest-backend-design.md)
- Backend implementation guide: [`backend/docs/s3-upload-implementation.md`](s3-upload-implementation.md)
- Local dev workflow: [`backend/docs/s3-ingest-local-dev.md`](s3-ingest-local-dev.md)
- Existing modal: [`frontend/components/job-creation-multi/multi-file-job-creation-page.tsx`](../../frontend/components/job-creation-multi/multi-file-job-creation-page.tsx)
- API client base: [`frontend/services/api.ts`](../../frontend/services/api.ts)
