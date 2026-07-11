/**
 * Segments index API service.
 * Endpoint: GET /api/lqa/segments-index/:jobId/?role=&filter=&search=&page=&page_size=
 */

import { apiClient } from "@/lib/axios-config";

export type SegmentIndexFilter = "all" | "error" | "no_error" | "remaining";
export type SegmentIndexRole = "reviewer" | "translator" | "reviewer2" | "arbitrator";

export function toApiRole(roleName: string): SegmentIndexRole {
  if (roleName === "reviewer1") return "reviewer";
  if (roleName === "translator") return "translator";
  if (roleName === "reviewer2") return "reviewer2";
  return "arbitrator";
}

export interface SegmentIndexCounts {
  all: number;
  error: number;
  no_error: number;
  by_source: { ai: number; manual: number };
  remaining: number;
}

export interface SegmentIndexPagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  has_next: boolean;
  has_previous: boolean;
  next: string | null;
  previous: string | null;
  next_page: number | null;
  previous_page: number | null;
}

interface SegmentIndexResponseRaw {
  pagination: SegmentIndexPagination;
  job_id: number;
  role: string;
  filter_applied: string;
  counts: SegmentIndexCounts;
  segments: {
    segment_order: number;
    error_source: "ai" | "manual" | null;
    error_count: number;
  }[];
}

export interface SegmentIndexItem {
  segmentOrder: number;
  errorSource: "ai" | "manual" | null;
  errorCount: number;
}

export interface SegmentIndexResponse {
  pagination: SegmentIndexPagination;
  jobId: number;
  role: string;
  filterApplied: string;
  counts: SegmentIndexCounts;
  segments: SegmentIndexItem[];
}

export async function getSegmentsIndex(
  jobId: string | number,
  params: {
    role: SegmentIndexRole;
    filter?: SegmentIndexFilter;
    search?: string;
    page?: number;
    pageSize?: number;
  }
): Promise<SegmentIndexResponse> {
  const { data } = await apiClient.get<SegmentIndexResponseRaw>(
    `/api/lqa/segments-index/${jobId}/`,
    {
      params: {
        role: params.role,
        filter: params.filter ?? "all",
        ...(params.search ? { search: params.search } : {}),
        page: params.page ?? 1,
        page_size: params.pageSize ?? 100,
      },
    }
  );

  return {
    pagination: data.pagination,
    jobId: data.job_id,
    role: data.role,
    filterApplied: data.filter_applied,
    counts: data.counts,
    segments: data.segments.map((s) => ({
      segmentOrder: s.segment_order,
      errorSource: s.error_source,
      errorCount: s.error_count,
    })),
  };
}
