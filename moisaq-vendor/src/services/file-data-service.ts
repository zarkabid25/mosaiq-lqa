/**
 * File Data (Context) API service.
 * Endpoint: GET /api/jobs/:jobId/file-data/?page=1&page_size=50
 */

import { apiClient } from "@/lib/axios-config";
import type { ContextRow } from "@/types";

export interface FileDataSegmentRaw {
  segment_order: number;
  source_text: string;
  target_text: string;
}

export interface FileDataResponse {
  success: boolean;
  data: {
    file_data?: FileDataSegmentRaw[];
    segments?: FileDataSegmentRaw[];
    pagination?: FileDataPaginationRaw;
  };
}

export interface FileDataPaginationRaw {
  current_page?: number;
  total_pages?: number;
  total_items?: number;
  page_size?: number;
  has_next?: boolean;
  has_previous?: boolean;
  next_page?: number | null;
  previous_page?: number | null;
}

export interface FileDataPagination {
  currentPage: number;
  totalPages: number;
  totalItems: number;
  pageSize: number;
  hasNext: boolean;
  hasPrevious: boolean;
  nextPage: number | null;
  previousPage: number | null;
}

export interface GetFileDataParams {
  page?: number;
  pageSize?: number;
  sourceSearch?: string;
  targetSearch?: string;
}

export interface FileDataResult {
  rows: ContextRow[];
  pagination: FileDataPagination;
}

function toContextRow(raw: FileDataSegmentRaw): ContextRow {
  return {
    index: raw.segment_order ?? 0,
    source: raw.source_text ?? "",
    target: raw.target_text ?? "",
  };
}

/**
 * Fetches file data (segments) for a job - used for Full Context sidebar.
 */
export async function getFileData(
  jobId: string | number,
  params: GetFileDataParams = {}
): Promise<FileDataResult> {
  const page = params.page ?? 1;
  const pageSize = params.pageSize ?? 50;
  const sourceSearch = params.sourceSearch?.trim();
  const targetSearch = params.targetSearch?.trim();

  const { data } = await apiClient.get<FileDataResponse>(
    `/api/jobs/${jobId}/file-data/`,
    {
      params: {
        page,
        page_size: pageSize,
        ...(sourceSearch ? { source_search: sourceSearch } : {}),
        ...(targetSearch ? { target_search: targetSearch } : {}),
      },
    }
  );

  const fileData = data?.data?.file_data ?? data?.data?.segments ?? [];
  const rows = fileData.map(toContextRow);
  const rawPagination = data?.data?.pagination;

  const currentPage = Number(rawPagination?.current_page ?? page);
  const totalPages = Number(rawPagination?.total_pages ?? currentPage);
  const nextPage =
    rawPagination?.next_page != null ? Number(rawPagination.next_page) : null;
  const previousPage =
    rawPagination?.previous_page != null
      ? Number(rawPagination.previous_page)
      : null;

  const hasNext =
    rawPagination?.has_next ??
    (nextPage != null ? true : currentPage < totalPages);
  const hasPrevious =
    rawPagination?.has_previous ??
    (previousPage != null ? true : currentPage > 1);

  return {
    rows,
    pagination: {
      currentPage,
      totalPages,
      totalItems: Number(rawPagination?.total_items ?? rows.length),
      pageSize: Number(rawPagination?.page_size ?? pageSize),
      hasNext,
      hasPrevious,
      nextPage: hasNext ? (nextPage ?? currentPage + 1) : null,
      previousPage: hasPrevious ? (previousPage ?? currentPage - 1) : null,
    },
  };
}
