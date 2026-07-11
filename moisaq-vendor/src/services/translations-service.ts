/**
 * Translations API service.
 * Endpoint: GET /api/lqa/translations/:jobId/?page=1&page_size=200
 * Submit Endpoint: POST /api/lqa/translations/:jobId/
 * Submit Job Endpoint: POST /api/lqa/translations/:jobId/submit/
 */

import { apiClient } from "@/lib/axios-config";
import type {
  SubmitFirstReviewPayload,
  SubmitFirstReviewResponse,
} from "./submit-first-review-service";

// Re-export types for use in hooks
export type { SubmitFirstReviewPayload, SubmitFirstReviewResponse };

/** Raw segment item from translations API (snake_case). */
export interface TranslationSegmentRaw {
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
  error_1_is_error?: boolean | null;
  action_1: string | null;
  error_2_category: string | null;
  error_2_severity: string | null;
  error_2_is_error?: boolean | null;
  action_2: string | null;
  error_3_category: string | null;
  error_3_severity: string | null;
  error_3_is_error?: boolean | null;
  action_3: string | null;
  comment_1: string | null;
  comment_2: string | null;
  comment_3: string | null;
  has_error?: { value: boolean; source: "ai" | "manual" | null };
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
export interface TranslationSegment {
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
  error1IsError: boolean | null;
  action1: string | null;
  error2Category: string | null;
  error2Severity: string | null;
  error2IsError: boolean | null;
  action2: string | null;
  error3Category: string | null;
  error3Severity: string | null;
  error3IsError: boolean | null;
  action3: string | null;
  comment1: string | null;
  comment2: string | null;
  comment3: string | null;
  hasError?: { value: boolean; source: "ai" | "manual" | null };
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

/** Job info from translations response. */
export interface TranslationJobInfo {
  id: number;
  name: string;
  status: string;
  stages: string;
}

export interface TranslationsResponse {
  results: TranslationSegmentRaw[];
  next: string | null;
  previous: string | null;
  count: number;
  job_name?: string | null;
  languages?: string | null;
  source_language?: string | null;
  target_language?: string | null;
  job_info: TranslationJobInfo;
  counts?: import("./first-reviews-service").SegmentCounts;
}

function toTranslationSegment(raw: TranslationSegmentRaw): TranslationSegment {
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
    error1IsError: raw.error_1_is_error ?? null,
    action1: raw.action_1 ?? null,
    error2Category: raw.error_2_category,
    error2Severity: raw.error_2_severity,
    error2IsError: raw.error_2_is_error ?? null,
    action2: raw.action_2 ?? null,
    error3Category: raw.error_3_category,
    error3Severity: raw.error_3_severity,
    error3IsError: raw.error_3_is_error ?? null,
    action3: raw.action_3 ?? null,
    comment1: raw.comment_1 ?? null,
    comment2: raw.comment_2 ?? null,
    comment3: raw.comment_3 ?? null,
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
 * Fetches translation segments for a job.
 */
export async function getTranslations(
  jobId: string | number,
  page: number = 1,
  pageSize: number = 200
): Promise<{
  segments: TranslationSegment[];
  jobInfo: TranslationJobInfo;
  jobName: string;
  languages: string;
  sourceLanguage: string;
  targetLanguage: string;
  count: number;
  next: string | null;
  previous: string | null;
  counts?: import("./first-reviews-service").SegmentCounts;
}> {
  const { data } = await apiClient.get<TranslationsResponse>(
    `/api/lqa/translations/${jobId}/`,
    {
      params: { page, page_size: pageSize },
    }
  );

  const segments = (data.results ?? []).map(toTranslationSegment);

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
 * Fetches a single translation segment for a job.
 */
export async function getTranslationSegment(
  jobId: string | number,
  segmentOrder: number
): Promise<TranslationSegment> {
  const { data } = await apiClient.get<TranslationSegmentRaw>(
    `/api/lqa/translations/${jobId}/segment/${segmentOrder}/`
  );

  return toTranslationSegment(data);
}

/**
 * Submit a translation for a segment.
 * Endpoint: POST /api/lqa/translations/<job_id>/
 *
 * @param jobId - The job ID
 * @param payload - The translation payload with segment_id, actions and optional edits
 * @returns Response with segment action and status
 *
 * @example
 * await submitTranslation(353, {
 *   ai_processing_result_id: 7016,
 *   segment_id: 1,
 *   action_1: "accept",
 *   action_2: "reject"
 * });
 */
export async function submitTranslation(
  jobId: string | number,
  payload: SubmitFirstReviewPayload
): Promise<SubmitFirstReviewResponse> {
  const { data } = await apiClient.post<SubmitFirstReviewResponse>(
    `/api/lqa/translations/${jobId}/`,
    payload
  );

  return data;
}

/**
 * Submit the entire translation job (final submission).
 * Endpoint: POST /api/lqa/translations/<job_id>/submit/
 *
 * @param jobId - The job ID
 * @returns Response indicating success
 *
 * @example
 * await submitTranslationJob(353);
 */
export async function submitTranslationJob(
  jobId: string | number
): Promise<{ success: boolean; message: string }> {
  const { data } = await apiClient.post<{ success: boolean; message: string }>(
    `/api/lqa/translations/${jobId}/submit/`,
    {}
  );

  return data;
}
