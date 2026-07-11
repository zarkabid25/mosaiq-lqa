/**
 * First reviews API service.
 * Endpoint: GET /api/lqa/first-reviews/:jobId/?page=1&page_size=200
 */

import { apiClient } from "@/lib/axios-config";

export interface SegmentCounts {
  all: number;
  error: number;
  no_error: number;
  by_source: { ai: number; manual: number };
  remaining: number;
}

export interface HasError {
  value: boolean;
  source: "ai" | "manual" | null;
}

/** Raw segment item from first-reviews API (snake_case). */
export interface FirstReviewSegmentRaw {
  id: number | null;
  job: number;
  segment_order: number;
  ai_processing_result_id: number;
  reviewer_name: string | null;
  action: string;
  action_display: string;
  segment_status: string;
  processing_status?: string;
  source_text: string;
  target_text: string;
  lqa_status?: string;
  edited_target: string;
  rationale?: string;
  rationale_1: string | null;
  rationale_2: string | null;
  rationale_3: string | null;
  error_1_category: string | null;
  error_1_severity: string | null;
  action_1: string | null;
  error_2_category: string | null;
  error_2_severity: string | null;
  action_2: string | null;
  error_3_category: string | null;
  error_3_severity: string | null;
  action_3: string | null;
  has_error?: HasError;
  reviewed_at: string | null;
  previous_segment_order?: number | null;
  next_segment_order?: number | null;
  current_index?: number | null;
  total_segments?: number | null;
  completed_segments_count?: number | null;
  can_submit_job?: boolean;
  created_at?: string;
  updated_at?: string;
}

/** Normalized segment for UI. */
export interface FirstReviewSegment {
  id: number | null;
  jobId: number;
  segmentOrder: number;
  aiProcessingResultId: number;
  reviewerName: string | null;
  action: string;
  actionDisplay: string;
  segmentStatus: string;
  processingStatus?: string;
  sourceText: string;
  targetText: string;
  lqaStatus?: string;
  editedTarget: string;
  rationale?: string;
  rationale1: string | null;
  rationale2: string | null;
  rationale3: string | null;
  error1Category: string | null;
  error1Severity: string | null;
  action1: string | null;
  error2Category: string | null;
  error2Severity: string | null;
  action2: string | null;
  error3Category: string | null;
  error3Severity: string | null;
  action3: string | null;
  hasError?: HasError;
  reviewedAt: string | null;
  previousSegmentOrder?: number | null;
  nextSegmentOrder?: number | null;
  currentIndex?: number | null;
  totalSegments?: number | null;
  completedSegmentsCount?: number | null;
  canSubmitJob?: boolean;
  createdAt?: string;
  updatedAt?: string;
}

/** Job info from first-reviews response. */
export interface FirstReviewJobInfo {
  id: number;
  name: string;
  status: string;
  stages: string;
}

export interface FirstReviewsResponse {
  results: FirstReviewSegmentRaw[];
  next: string | null;
  previous: string | null;
  count: number;
  job_name?: string | null;
  languages?: string | null;
  source_language?: string | null;
  target_language?: string | null;
  job_info: FirstReviewJobInfo;
  counts?: SegmentCounts;
}

function toFirstReviewSegment(raw: FirstReviewSegmentRaw): FirstReviewSegment {
  return {
    id: raw.id,
    jobId: raw.job,
    segmentOrder: raw.segment_order,
    aiProcessingResultId: raw.ai_processing_result_id,
    reviewerName: raw.reviewer_name,
    action: raw.action,
    actionDisplay: raw.action_display,
    segmentStatus: raw.segment_status,
    processingStatus: raw.processing_status,
    sourceText: raw.source_text ?? "",
    targetText: raw.target_text ?? "",
    lqaStatus: raw.lqa_status,
    editedTarget: raw.edited_target ?? "",
    rationale: raw.rationale,
    rationale1: raw.rationale_1 ?? null,
    rationale2: raw.rationale_2 ?? null,
    rationale3: raw.rationale_3 ?? null,
    error1Category: raw.error_1_category,
    error1Severity: raw.error_1_severity,
    action1: raw.action_1 ?? null,
    error2Category: raw.error_2_category,
    error2Severity: raw.error_2_severity,
    action2: raw.action_2 ?? null,
    error3Category: raw.error_3_category,
    error3Severity: raw.error_3_severity,
    action3: raw.action_3 ?? null,
    hasError: raw.has_error,
    reviewedAt: raw.reviewed_at,
    previousSegmentOrder: raw.previous_segment_order ?? null,
    nextSegmentOrder: raw.next_segment_order ?? null,
    currentIndex: raw.current_index ?? null,
    totalSegments: raw.total_segments ?? null,
    completedSegmentsCount: raw.completed_segments_count ?? null,
    canSubmitJob: raw.can_submit_job ?? false,
    createdAt: raw.created_at,
    updatedAt: raw.updated_at,
  };
}

/**
 * Fetches first-reviews segments for a job.
 */
export async function getFirstReviews(
  jobId: string | number,
  page: number = 1,
  pageSize: number = 200
): Promise<{
  segments: FirstReviewSegment[];
  jobInfo: FirstReviewJobInfo;
  jobName: string;
  languages: string;
  sourceLanguage: string;
  targetLanguage: string;
  count: number;
  next: string | null;
  previous: string | null;
  counts?: SegmentCounts;
}> {
  const { data } = await apiClient.get<FirstReviewsResponse>(
    `/api/lqa/first-reviews/${jobId}/`,
    {
      params: { page, page_size: pageSize },
    }
  );

  const segments = (data.results ?? []).map(toFirstReviewSegment);

  return {
    segments,
    jobInfo: data.job_info ?? { id: 0, name: "", status: "", stages: "" },
    jobName: data.job_name ?? data.job_info?.name ?? "",
    languages: data.languages ?? "",
    sourceLanguage: data.source_language ?? "",
    targetLanguage: data.target_language ?? "",
    count: data.count ?? 0,
    next: data.next ?? null,
    previous: data.previous ?? null,
    counts: data.counts,
  };
}

/**
 * Fetches a single first-review segment for a job.
 */
export async function getFirstReviewSegment(
  jobId: string | number,
  segmentOrder: number
): Promise<FirstReviewSegment> {
  const { data } = await apiClient.get<FirstReviewSegmentRaw>(
    `/api/lqa/first-reviews/${jobId}/segment/${segmentOrder}/`
  );

  return toFirstReviewSegment(data);
}
