import { useMutation, useQuery } from "@tanstack/react-query";
import {
  s3IngestService,
  type S3ImportRequest,
  type S3ImportResponse,
  type S3ImportStatusResponse,
  type S3ListRequest,
  type S3ListResponse,
} from "@/services/s3IngestService";

const s3StatusKey = (projectId: number, fileUploadId: number) =>
  ["s3-import-status", projectId, fileUploadId] as const;

/** Fetch S3 file listing for a pasted bucket URL. */
export const useS3ListMutation = (projectId: number) =>
  useMutation<S3ListResponse, Error, S3ListRequest>({
    mutationFn: (body) => s3IngestService.listFiles(projectId, body),
  });

/** Kick off backend import of the user-selected keys. */
export const useS3ImportMutation = (projectId: number) =>
  useMutation<S3ImportResponse, Error, S3ImportRequest>({
    mutationFn: (body) => s3IngestService.importKeys(projectId, body),
  });

/**
 * Poll a single import's status every 2s while `parse_status === "pending"`.
 * Mount the hook from a per-file component (or pass `enabled=false` to pause).
 * Returns native React Query state — `data?.parse_status` is the source of truth.
 */
export const useS3ImportStatus = (
  projectId: number,
  fileUploadId: number | null,
) =>
  useQuery<S3ImportStatusResponse>({
    enabled: fileUploadId !== null,
    queryKey: s3StatusKey(projectId, fileUploadId ?? -1),
    queryFn: () =>
      s3IngestService.getImportStatus(projectId, fileUploadId as number),
    refetchInterval: (query) =>
      query.state.data?.parse_status === "pending" ? 2000 : false,
  });
