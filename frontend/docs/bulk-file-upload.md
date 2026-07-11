# Bulk File Upload — Frontend Integration

This doc covers how the job-creation **Job Details** step (step 0) uploads source files through the new bulk endpoint, how the response is adapted into the existing pipeline, and the UX changes that ship alongside.

---

## Endpoint

`POST /api/lqa/file-upload/bulk/` — multipart/form-data, 1–50 files per request, ≤ 1 GB each.

Supported extensions: `.csv, .tsv, .xlsx, .xliff, .xlf, .mqxliff, .sdlxliff`.

Step 0 only ever uploads one file at a time, so the frontend always sends a batch of size 1 and reads `response.files[0]`.

## Service

[`services/jobService.ts`](../services/jobService.ts)

```ts
uploadDocumentBulk(
  files: File | File[],
  options?: {
    onUploadProgress?: (p: UploadProgress) => void;
    include_hidden_rows?: boolean;   // default false
    include_repetition?: boolean;    // default false
  }
): Promise<BulkFileUploadResponse>
```

Types exported from the same module:

- `BulkFileUploadResponse` — `{ group_id, total_files, parse_status, files: BulkFileUploadFileResult[] }`
- `BulkFileUploadFileResult` — `{ id, file_name, parse_status, format, headers, error }`

The single-file `uploadDocument()` is preserved for other call sites; only step 0 has been migrated.

## Response adapter

The bulk per-file payload has a different shape than the legacy single-upload response, so `adaptBulkFileToLegacyResponse()` in [`components/job-creation/job-details-step.tsx`](../components/job-creation/job-details-step.tsx) reshapes it before handing it off to the unchanged downstream pipeline (sheet/column extraction, XLIFF mapping, draft-job creation, column auto-selection).

Format-specific handling:

| Format           | Adapter behavior                                                                                                                              |
|------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|
| `xlsx`           | Flattens `headers.sheets = { Sheet1: { columns, segment_count } }` into `{ Sheet1: [columns] }`; `total_segments` = sum of each sheet's count. |
| `csv` / `tsv`    | Passes `headers.columns` through as-is; `total_segments` = `headers.segment_count`.                                                            |
| `xliff` family\* | Emits virtual `["source", "target"]` columns (see below); `total_segments` = `headers.segment_count`.                                          |

\* `xliff, xlf, mqxliff, mxliff, sdlxliff`.

### Why virtual columns for XLIFF

XLIFF files have an inherent source/target structure with no spreadsheet columns to pick, so the bulk API returns neither `columns` nor `sheets` for them — only `segment_count`, `source_language`, `target_language`, and `xliff_version`.

Without intervention that leaves `responseHeaders.columns` empty, which causes:

- `getXliffUploadMapping()` resolves `sourceColumn` / `targetColumn` to empty strings.
- `isStepValid(0)` in [`components/job-creation-flow.tsx`](../components/job-creation-flow.tsx) fails the `hasColumnMapping` check.
- The **Next** button stays disabled after a successful XLIFF upload.

The adapter now injects `["source", "target"]` as virtual columns for XLIFF-family formats. `findBestColumn()` inside `getXliffUploadMapping` picks them up, yielding `sourceCol="source"` / `targetCol="target"`, and the step can be completed. This matches the behavior the old single-file endpoint used to provide.

## Error handling

Two distinct failure paths, both surfacing the backend's `error_code` alongside its `message`:

1. **Per-file parse failure** (HTTP 201 with `files[0].parse_status === "failed"`):
   - No DB row / no stored bytes.
   - Frontend reads `files[0].error.error_code` + `files[0].error.message`.
2. **Request-level failure** (HTTP 400/401/415/422/500):
   - Frontend reads `payload.error_code` + `payload.message` from the rejection object.

In both cases the user sees `"<ERROR_CODE>: <message>"` (e.g. `CORRUPT_FILE: XML syntax error: ...`) in two places:

- A toast via `toast.error()`.
- An inline red hint beneath the progress bar inside the dropzone.

When an error is set, the dropzone border turns red (`border-red-400`) — there is no separate top banner.

### Error codes to expect

| Code                  | Typical cause                                                             |
|-----------------------|---------------------------------------------------------------------------|
| `VALIDATION_FAILED`   | Unsupported extension / oversize file / batch > 50 files / missing files. |
| `UNSUPPORTED_FORMAT`  | Extension outside the allow-list at parse time.                           |
| `CORRUPT_FILE`        | Malformed XML, truncated ZIP, bad encoding, MIME mismatch.                |
| `PARSE_ERROR`         | Generic fallback.                                                         |

## Glossary-dropdown chip (Term Base step)

Unrelated to upload but shipped in the same PR — each row of the **existing glossary** dropdown renders a language-pair chip on the far right.

- Chip text: `src_header → trg_header` (falls back to `source_language → target_language`). Hidden if either side is missing.
- Rendered with `SelectPrimitive.Item` directly (not shadcn's `SelectItem` wrapper) so the chip is a **sibling outside** `ItemText` and can reach the row's right edge via `ml-auto shrink-0`.
- Glossary names are hard-truncated at **24 characters** with `…`; the full name is available on hover via the native `title` attribute. This guarantees the chip never collides with or gets pushed off by long names.

## Assumptions / Out of scope

- The project is expected to have pre-selected source/target languages — they're auto-populated around [`job-details-step.tsx:465`](../components/job-creation/job-details-step.tsx#L465). Empty language dropdowns will keep **Next** disabled even after a successful upload; that's pre-existing behavior.
- Only `JobDetailsStep` (step 0) was migrated. The unused `FileUploadStep` component is untouched.
- Step 0 currently enforces single-file upload on the UI — extending to multi-file would mean iterating `bulkRes.files[]` and tracking an array of `uploaded_file_id`s instead of a single one.

## Files changed

- [`services/jobService.ts`](../services/jobService.ts) — added `uploadDocumentBulk`, `BulkFileUploadResponse`, `BulkFileUploadFileResult`.
- [`components/job-creation/job-details-step.tsx`](../components/job-creation/job-details-step.tsx) — response adapter, upload call migration, error surfacing, red-border dropzone.
- [`components/job-creation/term-base-step.tsx`](../components/job-creation/term-base-step.tsx) — language-pair chip + name truncation in existing-glossary dropdown.
