import { apiRequest, apiRequestUpload, type UploadProgress } from "./api";
import type { Resource } from "@/types/resources";

// Mirrors backend serializer shape (apps/translation_memory/serializers.py).
export type TranslationMemoryItem = {
  id: number;
  name: string;
  description?: string | null;
  client?: number | null;
  source_language?: number | null;
  target_language?: number | null;
  source_language_code?: string | null;
  target_language_code?: string | null;
  src_header?: string | null;
  trg_header?: string | null;
  is_processed: boolean;
  is_default?: boolean;
  entries_count: number;
  file_name?: string | null;
  created_by?: number | null;
  created_by_name?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  // present on detail responses
  sample_entries?: Array<{ id: number; source_raw: string; edited_target_raw: string }>;
  extracted_headers?: string[];
  processing_error?: string | null;
};

// Phase 1 (POST /upload/) returns this — `extracted_headers` drives the
// column-picker UI in phase 2.
export type UploadTranslationMemoryResponse = {
  id: number;
  name: string;
  file_name: string;
  extracted_headers: string[];
  is_processed: boolean;
  error?: string;
};

export type UploadTranslationMemoryPayload = {
  file: File;
  name: string;
  description?: string;
  client_id: number;
  source_language_id: number;
  target_language_id: number;
};

// Phase 2 (POST /<id>/column-selection/) — picks src/trg columns and
// triggers backend bulk-load of TranslationMemoryEntry rows.
export type ColumnSelectionPayload = {
  src_header: string;
  trg_header: string;
};

export type ColumnSelectionResponse = {
  id: number;
  name: string;
  is_processed: boolean;
  entries_count: number;
  src_header: string;
  trg_header: string;
};

export type TranslationMemoryListResponse = TranslationMemoryItem[];

/**
 * Map a backend Translation Memory row to the shared `Resource` UI shape so
 * the existing Resources table in clients-detail can render it without a
 * second list component.
 */
export function mapTranslationMemoryToResource(
  item: TranslationMemoryItem,
): Resource {
  const langs = [
    item.source_language_code || "",
    item.target_language_code || "",
  ].filter(Boolean);
  return {
    id: item.id,
    name: item.name,
    uploadedBy: item.created_by_name || "—",
    uploadDate: item.created_at ? item.created_at.slice(0, 10) : "",
    status: item.is_processed ? "Active" : "Processing",
    languages: langs,
    srcHeader: item.src_header || null,
    trgHeader: item.trg_header || null,
    isSaved: Boolean(item.is_processed),
    isDefault: Boolean(item.is_default),
  };
}

/** Phase 1: upload XLSX, return extracted column headers. */
export async function uploadTranslationMemory(
  payload: UploadTranslationMemoryPayload,
  token?: string,
  options?: { onUploadProgress?: (progress: UploadProgress) => void },
): Promise<UploadTranslationMemoryResponse> {
  const formData = new FormData();
  formData.append("file", payload.file);
  formData.append("name", payload.name);
  if (payload.description !== undefined) {
    formData.append("description", payload.description);
  }
  formData.append("client_id", String(payload.client_id));
  formData.append("source_language_id", String(payload.source_language_id));
  formData.append("target_language_id", String(payload.target_language_id));

  return apiRequestUpload(
    "/translation-memory/upload/",
    "POST",
    formData,
    {
      token,
      onUploadProgress: options?.onUploadProgress,
    },
  ) as Promise<UploadTranslationMemoryResponse>;
}

/** Phase 2: tell backend which columns are source / edited_target. */
export async function selectTranslationMemoryColumns(
  tmId: number,
  payload: ColumnSelectionPayload,
  token?: string,
): Promise<ColumnSelectionResponse> {
  return apiRequest(
    `/translation-memory/${tmId}/column-selection/`,
    "POST",
    payload,
    token,
  ) as Promise<ColumnSelectionResponse>;
}

/** List TMs for a client, optionally filtered to a language pair. The wizard
 * dropdown uses the language-pair filter so users only see usable TMs. */
export async function listTranslationMemories(
  params: {
    client_id?: number;
    source_language_id?: number;
    target_language_id?: number;
  },
  token?: string,
): Promise<TranslationMemoryListResponse> {
  const qs = new URLSearchParams();
  if (params.client_id) qs.append("client_id", String(params.client_id));
  if (params.source_language_id) qs.append("source_language_id", String(params.source_language_id));
  if (params.target_language_id) qs.append("target_language_id", String(params.target_language_id));
  const url = qs.toString()
    ? `/translation-memory/list/?${qs.toString()}`
    : `/translation-memory/list/`;
  return apiRequest(url, "GET", undefined, token) as Promise<TranslationMemoryListResponse>;
}

export async function getTranslationMemory(
  tmId: number,
  token?: string,
): Promise<TranslationMemoryItem> {
  return apiRequest(
    `/translation-memory/${tmId}/`,
    "GET",
    undefined,
    token,
  ) as Promise<TranslationMemoryItem>;
}

export async function deleteTranslationMemory(
  tmId: number,
  token?: string,
): Promise<void> {
  await apiRequest(
    `/translation-memory/${tmId}/delete/`,
    "POST",
    undefined,
    token,
  );
}

export type UpdateTranslationMemoryPayload = {
  name?: string;
  description?: string;
  src_header?: string;
  trg_header?: string;
  is_default?: boolean;
};

// PUT /<id>/replace-file/ — same response shape as the initial upload, since
// the backend extracts headers again so the FE can drive a fresh column pick.
export type ReplaceTranslationMemoryFileResponse = UploadTranslationMemoryResponse;

/**
 * Partial update for a TM. Metadata-only edits (name/description) are cheap;
 * sending src_header + trg_header together triggers a destructive entry
 * rebuild on the backend — see TM_PATCH_INTEGRATION.md for side-effects.
 */
export async function updateTranslationMemory(
  tmId: number,
  payload: UpdateTranslationMemoryPayload,
  token?: string,
): Promise<TranslationMemoryItem> {
  return apiRequest(
    `/translation-memory/${tmId}/`,
    "PATCH",
    payload,
    token,
  ) as Promise<TranslationMemoryItem>;
}

/**
 * PUT /<id>/replace-file/ — swap the underlying XLSX while keeping the TM id.
 * The backend clears existing entries and returns the freshly extracted
 * headers so the caller can drive a column re-selection (POST column-selection).
 */
export async function replaceTranslationMemoryFile(
  tmId: number,
  file: File,
  token?: string,
  options?: { onUploadProgress?: (progress: UploadProgress) => void },
): Promise<ReplaceTranslationMemoryFileResponse> {
  const formData = new FormData();
  formData.append("file", file);

  return apiRequestUpload(
    `/translation-memory/${tmId}/replace-file/`,
    "PUT",
    formData,
    {
      token,
      onUploadProgress: options?.onUploadProgress,
    },
  ) as Promise<ReplaceTranslationMemoryFileResponse>;
}

export default {
  uploadTranslationMemory,
  selectTranslationMemoryColumns,
  listTranslationMemories,
  getTranslationMemory,
  deleteTranslationMemory,
  updateTranslationMemory,
  replaceTranslationMemoryFile,
  mapTranslationMemoryToResource,
};
