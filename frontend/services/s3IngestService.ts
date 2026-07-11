import { apiRequest } from "./api";

// Mirrors backend serializer shape (apps/s3_ingest/serializers.py).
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

export type S3ImportStatus = "queued" | "deduped" | "rejected";

export type S3ImportEntry = {
  key: string;
  status: S3ImportStatus;
  file_upload_id?: number;
  error?: { code: string; message: string; details?: unknown };
};

export type S3ImportRequest = {
  bucket: string;
  region?: string;
  keys: string[];
};

export type S3ImportResponse = { imports: S3ImportEntry[] };

// Backend transitions: pending -> validated | parsed | failed.
// Treat `parsed` the same as `validated` (terminal-ready).
export type S3ParseStatus = "pending" | "validated" | "parsed" | "failed";

export type S3ImportStatusResponse = {
  file_upload_id: number;
  parse_status: S3ParseStatus;
  error: { code: string; message: string } | null;
};

export const s3IngestService = {
  listFiles(projectId: number, body: S3ListRequest): Promise<S3ListResponse> {
    return apiRequest<S3ListResponse>(
      `/projects/${projectId}/s3/list/`,
      "POST",
      body,
    );
  },

  importKeys(projectId: number, body: S3ImportRequest): Promise<S3ImportResponse> {
    return apiRequest<S3ImportResponse>(
      `/projects/${projectId}/s3/import/`,
      "POST",
      body,
    );
  },

  getImportStatus(
    projectId: number,
    fileUploadId: number,
  ): Promise<S3ImportStatusResponse> {
    return apiRequest<S3ImportStatusResponse>(
      `/projects/${projectId}/s3/imports/${fileUploadId}/status/`,
      "GET",
    );
  },
};
