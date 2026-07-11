import {
  apiRequest,
  apiRequestBlob,
  apiRequestUpload,
  type BlobResponse,
  type UploadProgress,
} from "./api";
import type { ProjectType } from "@/types/projects";

// Job Current Status API
export interface JobCurrentStatus {
  id: number;
  name: string;
  status: string;
  overall_status?: string;
  current_stage?: string;
  current_stage_status?: string;
  stages: Array<{
    name: string;
    status: "completed" | "in-progress" | "pending" | "failed";
    totalTasks: number;
    completedTasks: number;
    agents: Array<{
      name: string;
      completed: number;
      total: number;
    }>;
  }>;
  progress: number;
  updated_at: string;
}

export interface JobCurrentStatusResponse {
  success: boolean;
  data: JobCurrentStatus[];
  message?: string;
}

export async function getJobsCurrentStatus(
  jobIds: number[],
): Promise<JobCurrentStatusResponse> {
  try {
    // Gracefully handle empty input
    if (!Array.isArray(jobIds) || jobIds.length === 0) {
      return { success: true, data: [] };
    }
    const response = (await apiRequest(
      `/jobs/${jobIds.join(",")}/current-status/`,
      "GET",
    )) as any;

    // Handle the actual API response structure
    let data: JobCurrentStatus[] = [];

    if (response?.success && response?.data && response?.data?.jobs) {
      // Multi-job variant: data.jobs
      data = response.data.jobs.map((job: any) => {
        // Handle draft jobs - they don't have all_stages
        const stages = job.all_stages
          ? Object.values(job.all_stages).map((stage: any) => ({
              name: stage.stage_name,
              status: stage.status,
              totalTasks: 1,
              completedTasks: stage.status === "completed" ? 1 : 0,
              agents: [],
            }))
          : [];

        // For draft jobs, use current_stage_status as status since overall_status doesn't exist
        const status = job.is_draft
          ? job.current_stage_status
          : job.overall_status;

        return {
          id: job.job_id,
          name: job.job_name,
          status: status,
          overall_status: job.overall_status,
          current_stage: job.current_stage,
          current_stage_status: job.current_stage_status,
          stages,
          progress: job.workflow_progress?.percentage ?? 0,
          updated_at: new Date().toISOString(),
        };
      });
    } else if (
      response?.success &&
      response?.data &&
      response?.data?.all_stages
    ) {
      // Single-job variant: data is a single job object
      const job = response.data;
      const stages = Object.values(job.all_stages).map((stage: any) => ({
        name: stage.stage_name,
        status: stage.status,
        totalTasks: 1,
        completedTasks: stage.status === "completed" ? 1 : 0,
        agents: [],
      }));
      // For draft jobs, use current_stage_status as status since overall_status doesn't exist
      const status = job.is_draft
        ? job.current_stage_status
        : job.overall_status;
      data = [
        {
          id: job.job_id,
          name: job.job_name,
          status: status,
          overall_status: job.overall_status,
          current_stage: job.current_stage,
          current_stage_status: job.current_stage_status,
          stages,
          progress: job.workflow_progress?.percentage ?? 0,
          updated_at: new Date().toISOString(),
        },
      ];
    } else if (Array.isArray(response)) {
      // Already normalized array
      data = response as JobCurrentStatus[];
    }

    return {
      success: true,
      data: data,
    };
  } catch (error: any) {
    // Avoid noisy empty-object logs; surface a concise message instead
    const message =
      (error && (error.message || error.payload?.detail)) ||
      "Failed to fetch jobs current status";
    console.warn("Error fetching jobs current status:", message);
    return {
      success: false,
      data: [],
      message,
    };
  }
}

export type JobBasicStepPayload = {
  job_name: string;
  source_language_id: number;
  target_language_id: number;
  source_column: string;
  target_column: string;
  file_upload_id: number;
  ai1_provider_id: number;
  ai1_model_name: string;
  ai2_provider_id: number;
  ai2_model_name: string;
  project_id: number;
  term_base_id?: number;
  skip_term_base?: boolean;
  style_guide_id?: number;
  quality_framework_id?: number;
  reviewer_id?: number;
  translator_id?: number;
  arbitrator_id?: number;
  all_segment?: boolean;
  initial_row_number?: number;
  final_row_number?: number;
  percentage?: number;
  number_of_words?: number;
};

export type JobBasicStepResponse = {
  status?: string;
  success?: boolean;
  data: {
    id: number;
    name: string;
    status?: string;
    current_step?: string;
    completed_steps?: string[];
    total_words_count?: number;
  };
  message?: string;
};

export type JobProject = {
  id: number;
  project_name: string;
  project_type?: ProjectType;
};

export type JobDetailsResponse = {
  data: {
    id: number;
    name: string;
    source_language: number;
    target_language: number;
    user: number | null;
    project: JobProject | null;
    project_type?: ProjectType;
    current_step: string;
    completed_steps: string[];
  };
};

export type Job = {
  id: number;
  name: string;
  source_language: number;
  target_language: number;
  user: number | null;
  project: JobProject | null;
  project_type?: ProjectType;
  current_step: string;
  completed_steps: string[];
};

export type SourceFileUpdatePayload = {
  file: number;
  name: string;
  src_column: string;
  trg_column: string;
  is_include_hidden_rows: boolean;
  job: number;
};

export type CreateTermBasePayload = {
  // When attaching a newly uploaded file as termbase
  name?: string;
  file?: number;
  src_header?: string;
  trg_header?: string;
  // API expects these names in other parts of the app
  fuzzy_score?: number;
  minimum_fuzzy_length?: number;
  // When selecting an existing saved termbase
  term_base_id?: number;
  // When skipping term base
  skip_term_base?: boolean;
};

export type CreateStyleGuidePayload = {
  name: string;
  src: string;
  file?: number;
  text?: string;
  style_guide?: number;
};

export type StyleGuideUploadPayload = {
  files: File[];
  client_id: number;
  source_language_id: number;
  target_language_id: number;
};

export type StyleGuideUploadResponse = {
  success: boolean;
  style_guide_id?: number;
  status?: string;
  name?: string;
  file_count?: number;
  extracted_text?: string;
  data?: {
    id: number;
    name: string;
    files: Array<{
      id: number;
      name: string;
      url: string;
    }>;
  };
  message?: string;
};

export type StyleGuideUpdatePayload = {
  name?: string;
  content_backup?: string;
  is_saved?: boolean;
};

export type StyleGuideUpdateResponse = {
  success: boolean;
  message?: string;
};

export type AiProvider = {
  id: number;
  provider: string;
  provider_display: string;
  models: string[];
  models_count: number;
  api_base_url: string;
  is_exceeded: boolean;
};

export type AiProvidersResponse = {
  success: boolean;
  data: AiProvider[];
  count: number;
};

export type JobAgentConfigPayload = {
  agent1: {
    provider: string;
    model: string;
    temperature: number;
    batchSize: number;
  };
  agent2: {
    provider: string;
    model: string;
    temperature: number;
    batchSize: number;
  };
};

export async function createJob(
  jobPayloadData: JobBasicStepPayload,
): Promise<JobBasicStepResponse> {
  return apiRequest("/jobs/create/", "POST", jobPayloadData);
}

// Draft Job Creation API
export interface CreateDraftJobPayload {
  job_name: string;
  project_id: number;
  file_upload_id?: number;
}

export interface CreateDraftJobResponse {
  status?: string; // API returns "success" as string
  success?: boolean; // Alternative format
  data: {
    id: number;
    name: string;
    project_id: number;
    wizard_progress: number;
    is_draft: boolean;
    current_step: string;
    current_step_display: string;
    can_submit: boolean;
    created_at: string;
  };
  message: string;
}

export async function createDraftJob(
  payload: CreateDraftJobPayload,
): Promise<CreateDraftJobResponse> {
  return apiRequest("/jobs/draft/", "POST", payload);
}

// List All Draft Jobs
export interface DraftJobSummary {
  id: number;
  name: string;
  project_id: number;
  wizard_progress: number;
  current_step_display: string;
  can_submit: boolean;
  updated_at: string;
}

export interface GetDraftJobsResponse {
  status?: string; // API returns "success" as string
  success?: boolean; // Alternative format
  data: DraftJobSummary[];
  message: string;
}

export async function getDraftJobs(): Promise<GetDraftJobsResponse> {
  return apiRequest("/jobs/drafts/", "GET");
}

// Get Single Draft Job
export interface DraftJobFileUpload {
  id: number;
  original_name: string;
  file_url: string;
  file_size_mb?: number | null;
}

export interface DraftJobState {
  id: number;
  name: string;
  project_id: number;
  source_language_id: number | null;
  target_language_id: number | null;
  source_language: { id: number; name: string; code: string } | null;
  target_language: { id: number; name: string; code: string } | null;
  file_upload_id: number | null;
  file_upload: DraftJobFileUpload | null;
  file_upload_data?: any;
  source_column: string | null;
  target_column: string | null;
  all_segment?: boolean;
  initial_row_number?: number | null;
  final_row_number?: number | null;
  percentage?: number | null;
  number_of_words?: number | null;
  term_base_id: number | null;
  style_guide_id: number | null;
  translation_memory_id?: number | null;
  quality_framework_id: number | null;
  reviewer_id: number | null;
  translator_id: number | null;
  arbitrator_id: number | null;
  ai1_provider_id: number | null;
  ai1_model_id: number | null;
  ai1_model_name: string | null;
  ai2_provider_id: number | null;
  ai2_model_id: number | null;
  ai2_model_name: string | null;
  wizard_progress: number;
  is_draft: boolean;
  current_step: string;
  completed_steps: string[];
  last_completed_step: string;
  last_completed_step_display: string;
  progress: number;
  can_submit: boolean;
  created_at: string;
  updated_at: string;
}

export interface GetDraftJobResponse {
  status?: string; // API returns "success" as string
  success?: boolean; // Alternative format
  data: DraftJobState;
  message: string;
}

export async function getDraftJob(id: number): Promise<GetDraftJobResponse> {
  return apiRequest(`/jobs/draft/${id}/`, "GET");
}

export type JobWizardBootstrapSectionKey =
  | "project_source_languages"
  | "project_target_languages"
  | "project_style_guides"
  | "users"
  | "ai_providers"
  | "ai_default_models"
  | "quality_frameworks"
  | "translation_memories";

export type JobWizardBootstrapSection<TResponse = any> = {
  key: JobWizardBootstrapSectionKey | string;
  endpoint: string;
  status: number;
  response: TResponse;
};

export type JobWizardBootstrapResponse = {
  success: boolean;
  client_id: number;
  project_id: number;
  paginated_section?: string | null;
  sections: JobWizardBootstrapSection[];
};

export type JobWizardBootstrapParams = {
  // The backend derives client_id from project_id. clientId is accepted
  // for back-compat but is no longer required.
  clientId?: number;
  projectId: number;
  section?: "users" | "project_style_guides";
  offset?: number;
  limit?: number;
  users_search?: string;
  users_role?: string;
  users_status?: string;
  users_ordering?: string;
  users_has_projects?: boolean;
  users_date_from?: string;
  users_date_to?: string;
};

export async function getJobWizardBootstrap(
  params: JobWizardBootstrapParams,
): Promise<JobWizardBootstrapResponse> {
  const queryParams = new URLSearchParams({
    project_id: String(params.projectId),
  });

  if (params.clientId !== undefined) {
    queryParams.append("client_id", String(params.clientId));
  }
  if (params.section) queryParams.append("section", params.section);
  if (params.offset !== undefined) queryParams.append("offset", String(params.offset));
  if (params.limit !== undefined) queryParams.append("limit", String(params.limit));
  if (params.users_search) queryParams.append("users_search", params.users_search);
  if (params.users_role) queryParams.append("users_role", params.users_role);
  if (params.users_status) queryParams.append("users_status", params.users_status);
  if (params.users_ordering) queryParams.append("users_ordering", params.users_ordering);
  if (params.users_has_projects !== undefined) {
    queryParams.append("users_has_projects", String(params.users_has_projects));
  }
  if (params.users_date_from) queryParams.append("users_date_from", params.users_date_from);
  if (params.users_date_to) queryParams.append("users_date_to", params.users_date_to);

  return apiRequest(`/jobs/wizard-bootstrap/?${queryParams.toString()}`, "GET");
}

export function getJobWizardBootstrapSection<TResponse = any>(
  bootstrap: JobWizardBootstrapResponse | undefined,
  key: JobWizardBootstrapSectionKey,
): TResponse | undefined {
  return bootstrap?.sections?.find((section) => section.key === key)
    ?.response as TResponse | undefined;
}

// Update Draft Job (Partial Update)
export interface UpdateDraftJobPayload {
  job_name?: string;
  source_language_id?: number;
  target_language_id?: number;
  file_upload_id?: number;
  source_column?: string;
  target_column?: string;
  all_segment?: boolean;
  initial_row_number?: number;
  final_row_number?: number;
  percentage?: number;
  number_of_words?: number;
  term_base_id?: number;
  skip_term_base?: boolean;
  style_guide_id?: number;
  translation_memory_id?: number | null;
  skip_translation_memory?: boolean;
  quality_framework_id?: number;
  reviewer_id?: number;
  translator_id?: number;
  arbitrator_id?: number;
  ai1_provider_id?: number;
  ai1_model_name?: string;
  ai2_provider_id?: number;
  ai2_model_name?: string;
}

export interface UpdateDraftJobResponse {
  status?: string; // API returns "success" as string
  success?: boolean; // Alternative format
  data: DraftJobState;
  message: string;
}

export async function updateDraftJob(
  id: number,
  payload: UpdateDraftJobPayload,
): Promise<UpdateDraftJobResponse> {
  return apiRequest(`/jobs/draft/${id}/`, "PATCH", payload);
}

export async function getJobDetails(
  jobId: number,
): Promise<JobDetailsResponse> {
  return apiRequest(`/jobs/${jobId}/`, "GET");
}

// Types for job score / detailed job metrics response
export type JobScorePerson = {
  id: number;
  email?: string;
  display_name?: string;
  role?: string;
};

export type JobScoreStage = {
  name: string;
  status: string;
  is_current?: boolean;
};

export type JobScoreStageProgress = {
  total_stages: number;
  completed_stages: number;
  failed_stages: number;
  in_progress_stages: number;
  pending_stages: number;
  stages: JobScoreStage[];
};

export type JobScoreData = {
  id: number;
  name: string;
  status?: string;
  stages?: string | string[];
  current_step?: string;
  completed_steps?: string[];
  source_language?: number;
  target_language?: number;
  project?: JobProject | null;
  reviewer?: JobScorePerson | null;
  translator?: JobScorePerson | null;
  arbitrator?: JobScorePerson | null;
  created_by?: JobScorePerson | null;
  initial_row_number?: number;
  final_row_number?: number;
  ai_processing_status?: string | null;
  reviewer_1_status?: string | null;
  translator_status?: string | null;
  reviewer_2_status?: string | null;
  arbitrator_status?: string | null;
  all_stage_statuses?: Record<string, string>;
  current_stage_status?: string | null;
  stage_progress?: JobScoreStageProgress;
  quality_framework_scores?: Record<string, number | null>;
};

export type JobScore = {
  status?: string;
  message?: string;
  data: JobScoreData;
  meta?: {
    timestamp?: string;
    request_id?: string;
    version?: string;
  };
};

/**
 * Fetch job score / detailed metrics for a single job.
 * Backend route expected: GET /jobs/{jobId}/score/
 * Falls back to the generic job details endpoint if score endpoint is not available.
 */
export async function getJobScore(jobId: number): Promise<any> {
  try {
    return await apiRequest(`/jobs/${jobId}`, "GET");
  } catch (err) {
    console.warn("Error fetching job score:", err);
    throw err;
  }
}

// Job -> Project info for breadcrumbs
export interface JobProjectInfoResponse {
  success: boolean;
  job_id: number;
  project_name?: string;
  project_id?: number;
  created_by?: {
    id?: number;
    email?: string;
    display_name?: string;
    role?: string;
  };
}

export async function getJobProjectInfo(
  jobId: number,
): Promise<JobProjectInfoResponse> {
  const res = (await apiRequest(`/jobs/${jobId}/project/`, "GET")) as any;
  // Normalize to the expected structure
  if (res && typeof res === "object" && "success" in res) {
    return {
      success: Boolean(res.success),
      job_id: res.job_id ?? jobId,
      project_name:
        res.project_name ?? res.project?.name ?? res.data?.project_name,
      project_id: res.project_id ?? res.project?.id ?? res.data?.project_id,
      created_by: res.created_by ?? res.data?.created_by ?? undefined,
    };
  }
  return {
    success: true,
    job_id: res?.job_id ?? jobId,
    project_name: res?.project_name ?? res?.project?.name,
    project_id: res?.project_id ?? res?.project?.id,
    created_by: res?.created_by ?? undefined,
  };
}

export type V2BulkUploadErrorCode =
  | "UNSUPPORTED_FORMAT"
  | "VALIDATION_FAILED"
  | "CORRUPT_FILE"
  | "PARSE_ERROR";

export type V2BulkUploadFileError = {
  error_code: V2BulkUploadErrorCode | string;
  message: string;
  details?: Record<string, unknown> | null;
};

export type V2BulkUploadFileItem = {
  id: number | null;
  file_name: string;
  parse_status: "validated" | "failed" | string;
  format: string;
  headers: Record<string, any>;
  error: V2BulkUploadFileError | null;
};

// Slim shape returned by GET /lqa/file-upload/<id>/ — used by the S3
// ingest flow to refetch a parsed FileUpload so the multi-file context
// can build a FileTab from it via buildFileUploadMetaFromResponse.
// Matches FileUploadResponseSerializer; only the fields the caller
// actually consumes are typed here.
export type FileUploadFetchResponse = {
  id: number;
  file_name: string;
  headers: Record<string, any>;
};

export async function getFileUpload(
  fileUploadId: number,
): Promise<FileUploadFetchResponse> {
  return apiRequest<FileUploadFetchResponse>(
    `/lqa/file-upload/${fileUploadId}/`,
    "GET",
  );
}

export type V2BulkUploadResponse = {
  group_id: string;
  total_files: number;
  parse_status: "completed" | "partial" | "failed" | string;
  files: V2BulkUploadFileItem[];
};

export type V2BulkUploadOptions = {
  includeHiddenRows?: boolean;
  includeRepetition?: boolean;
};

export async function uploadDocumentsBulkV2(
  files: File[],
  bulkOptions?: V2BulkUploadOptions,
  options?: {
    onUploadProgress?: (progress: UploadProgress) => void;
  },
): Promise<V2BulkUploadResponse> {
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));
  if (bulkOptions?.includeHiddenRows !== undefined) {
    formData.append(
      "include_hidden_rows",
      bulkOptions.includeHiddenRows ? "true" : "false",
    );
  }
  if (bulkOptions?.includeRepetition !== undefined) {
    formData.append(
      "include_repetition",
      bulkOptions.includeRepetition ? "true" : "false",
    );
  }
  return apiRequestUpload<V2BulkUploadResponse>(
    "/lqa/file-upload/bulk/",
    "POST",
    formData,
    options,
  );
}

export interface BulkFileUploadFileResult {
  id: number | null;
  file_name: string;
  parse_status: "validated" | "failed";
  format: string;
  headers: Record<string, any>;
  error: {
    error_code: string;
    message: string;
    details?: Record<string, any>;
  } | null;
}

export interface BulkFileUploadResponse {
  group_id: string;
  total_files: number;
  parse_status: "completed" | "partial" | "failed";
  files: BulkFileUploadFileResult[];
}

export type MergeFileUploadsRequest = {
  file_ids: number[];
  output_name?: string;
};

export type MergeFileUploadsErrorCode =
  | "FILE_NOT_FOUND"
  | "MIXED_FORMATS"
  | "UNSUPPORTED_FORMAT"
  | "INVALID_PARSE_STATUS"
  | "COLUMN_MISMATCH"
  | "MERGE_FAILED";

export type MergeFileUploadsResponse = V2BulkUploadFileItem & {
  file_size?: string;
  total_words?: number;
  merged_from_ids: number[];
};

export async function mergeFileUploads(
  payload: MergeFileUploadsRequest,
): Promise<MergeFileUploadsResponse> {
  return apiRequest<MergeFileUploadsResponse>(
    "/lqa/file-upload/merge/",
    "POST",
    payload,
  );
}

export async function uploadDocumentBulk(
  files: File | File[],
  options?: {
    onUploadProgress?: (progress: UploadProgress) => void;
    include_hidden_rows?: boolean;
    include_repetition?: boolean;
  },
): Promise<BulkFileUploadResponse> {
  const formData = new FormData();
  const fileList = Array.isArray(files) ? files : [files];
  fileList.forEach((f) => formData.append("files", f));
  formData.append(
    "include_hidden_rows",
    String(options?.include_hidden_rows ?? false),
  );
  formData.append(
    "include_repetition",
    String(options?.include_repetition ?? false),
  );
  return apiRequestUpload<BulkFileUploadResponse>(
    "/lqa/file-upload/bulk/",
    "POST",
    formData,
    options,
  );
}

export type TermBaseUploadPayload = {
  file: File;
  client_id: number;
  source_language_id: number;
  target_language_id: number;
  custom_name?: string;
};

export async function uploadTermBase(
  payload: TermBaseUploadPayload,
  options?: {
    onUploadProgress?: (progress: UploadProgress) => void;
  },
): Promise<any> {
  const formData = new FormData();
  formData.append("file", payload.file);
  formData.append("client_id", payload.client_id.toString());
  formData.append("source_language_id", payload.source_language_id.toString());
  formData.append("target_language_id", payload.target_language_id.toString());
  if (payload.custom_name) {
    formData.append("custom_name", payload.custom_name);
  }
  return apiRequestUpload("/term-base/upload/", "POST", formData, options);
}

export type TermBaseListParams = {
  client_id: number;
  source_language_id?: number;
  target_language_id?: number;
  include_data?: boolean;
};

export type TermBase = {
  id: number;
  name: string;
  version: string;
  entry_count: number;
  created_at: string;
  created_by: string;
  is_saved: boolean;
  source_language?: string;
  target_language?: string;
  src_header?: string;
  trg_header?: string;
  is_default?: boolean;
};

export type TermBaseListResponse = {
  success: boolean;
  client_id: string;
  source_language_id: string;
  target_language_id: string;
  available_term_bases: TermBase[];
  count: number;
};

export async function getTermBases(
  params: TermBaseListParams,
): Promise<TermBaseListResponse> {
  // Backend accepts blank source_language_id/target_language_id and
  // returns the full list for the client; emit them as empty strings so
  // the resulting URL matches what the API expects.
  const queryParams = new URLSearchParams({
    client_id: String(params.client_id),
    source_language_id:
      params.source_language_id != null ? String(params.source_language_id) : "",
    target_language_id:
      params.target_language_id != null ? String(params.target_language_id) : "",
  });
  if (params.include_data) {
    queryParams.append("include_data", "true");
  }
  return apiRequest(`/term-base/list/?${queryParams.toString()}`, "GET");
}

export type StyleGuideListParams = {
  client_id: number;
  source_language_id?: number;
  target_language_id?: number;
};

export type StyleGuideListItem = {
  id: number;
  name: string;
  source_language: string;
  target_language: string;
  client: string;
  created_at: string;
  created_by: string;
  entry_count: number;
  is_default: boolean;
};

export type StyleGuideListResponse = {
  status: string;
  message: string;
  data: StyleGuideListItem[];
};

export async function getStyleGuideList(
  params: StyleGuideListParams,
): Promise<StyleGuideListResponse> {
  const queryParams = new URLSearchParams({
    client_id: String(params.client_id),
    source_language_id:
      params.source_language_id != null ? String(params.source_language_id) : "",
    target_language_id:
      params.target_language_id != null ? String(params.target_language_id) : "",
  });
  return apiRequest(`/style-guide/list/?${queryParams.toString()}`, "GET");
}

export type TermBaseUpdateTermsPayload = {
  term_base_id: number;
  name?: string;
  src_header: string;
  trg_header: string;
  is_saved: boolean;
};

export async function updateTermBaseTerms(
  payload: TermBaseUpdateTermsPayload,
): Promise<any> {
  return apiRequest("/term-base/update-terms/", "PUT", payload);
}

export type TermBaseUpdatePayload = {
  term_base_id: number;
  name?: string;
  src_header?: string;
  trg_header?: string;
  is_saved?: boolean;
};

export async function updateTermBase(
  payload: TermBaseUpdatePayload,
): Promise<any> {
  return apiRequest("/term-base/update-terms/", "PUT", payload);
}

export async function updateJobSourceFile(
  payload: SourceFileUpdatePayload,
): Promise<any> {
  return apiRequest("/jobs/source-file-update/", "POST", payload);
}

export async function cancelJobFile(jobId: number): Promise<any> {
  return apiRequest(`/jobs/${jobId}/file/cancel/`, "DELETE");
}

export async function updateJobTermBaseConfig(
  jobId: number,
  payload: CreateTermBasePayload,
): Promise<any> {
  return apiRequest(`/jobs/${jobId}/term-base/update/`, "POST", payload);
}

// Create Style Guide For A Job
export async function createStyleGuide(
  jobId: number,
  payload: CreateStyleGuidePayload,
): Promise<any> {
  return apiRequest(`/jobs/${jobId}/style-guide/create/`, "POST", payload);
}

// Upload Style Guide Files
export async function uploadStyleGuide(
  payload: StyleGuideUploadPayload,
  options?: {
    onUploadProgress?: (progress: UploadProgress) => void;
  },
): Promise<StyleGuideUploadResponse> {
  const formData = new FormData();

  // Append multiple files
  payload.files.forEach((file) => {
    formData.append("files", file);
  });

  // Append required parameters
  formData.append("client_id", payload.client_id.toString());
  formData.append("source_language_id", payload.source_language_id.toString());
  formData.append("target_language_id", payload.target_language_id.toString());

  return apiRequestUpload("/style-guide/upload/", "POST", formData, options);
}

// Update Style Guide (Save Template)
export async function updateStyleGuide(
  styleGuideId: number,
  payload: StyleGuideUpdatePayload,
): Promise<StyleGuideUpdateResponse> {
  return apiRequest(`/style-guide/update/${styleGuideId}/`, "PUT", payload);
}

// Get style guide processing status
export async function getStyleGuideStatus(
  styleGuideId: number,
): Promise<{ status: string }> {
  return apiRequest(`/style-guide/status/${styleGuideId}/`, "GET");
}

// Process style guide with AI
export async function processStyleGuideWithAI(
  styleGuideId: number,
  forceReprocess: boolean = false,
): Promise<any> {
  return apiRequest(`/style-guide/ai-process/`, "POST", {
    style_guide_id: styleGuideId,
    force_reprocess: forceReprocess,
  });
}

// Retrieve processed style guide details
export async function getStyleGuide(styleGuideId: number): Promise<any> {
  return apiRequest(`/style-guide/${styleGuideId}/`, "GET");
}

// Get style guide text content
export async function getStyleGuideText(styleGuideId: number): Promise<any> {
  return apiRequest(`/style-guide/${styleGuideId}/text/`, "GET");
}

export async function getAiProviders(): Promise<AiProvidersResponse> {
  return apiRequest("/ai-providers/", "GET");
}

// Get default models for a provider
export type AiProviderDefaultModelsResponse = {
  success: boolean;
  provider: string;
  models: string[];
};

export async function getAiProviderDefaultModels(
  provider: string,
): Promise<AiProviderDefaultModelsResponse> {
  const queryParams = new URLSearchParams({
    provider: provider,
  });
  return apiRequest(
    `/ai-providers/default-models/?${queryParams.toString()}`,
    "GET",
  );
}

export type AiModelChoice = {
  value: string;
  label: string;
};

export type AiModelChoicesResponse = {
  status: string;
  message: string;
  data: {
    models: AiModelChoice[];
  };
  meta: {
    timestamp: string;
    request_id: string;
    version: string;
  };
};

export async function getAiModelChoices(
  providerName?: string,
): Promise<AiModelChoicesResponse> {
  const query = providerName ? `?provider_name=${providerName}` : "";
  return apiRequest(`/ai-providers/model-choices/${query}`, "GET");
}

export type AiProviderChoice = {
  value: string;
  label: string;
};

export type AiProviderChoicesResponse = {
  success: boolean;
  data: AiProviderChoice[];
};

export async function getAiProviderChoices(): Promise<AiProviderChoicesResponse> {
  return apiRequest("/ai-providers/choices/", "GET");
}

// Create AI Provider Types
export type CreateAiProviderPayload = {
  provider: string;
  api_key: string;
  api_base_url?: string;
};

export type CreateAiProviderModelPayload = {
  name: string;
  rate_limit_rpm?: number;
  rate_limit_tpm?: number;
  status?: string;
  default_parameters?: Record<string, any>;
};

export type CreateAiProviderResponse = {
  success: boolean;
  data: AiProvider;
  message?: string;
};

export async function createAiProvider(
  payload: CreateAiProviderPayload,
): Promise<CreateAiProviderResponse> {
  return apiRequest("/ai-providers/", "POST", payload);
}

// Delete AI Provider Types
export type DeleteAiProviderResponse = {
  status: string;
  message: string;
  data: {
    id: number;
    name: string;
    deleted: boolean;
  };
  meta: {
    timestamp: string;
    request_id: string;
    version: string;
  };
};

export async function deleteAiProvider(
  id: number,
): Promise<DeleteAiProviderResponse> {
  return apiRequest(`/ai-providers/${id}/`, "DELETE");
}

// Update AI Provider Types
export type UpdateAiProviderPayload = {
  name: string;
  api_base_url?: string;
  api_version?: string;
  api_key: string;
  status?: string;
  models: CreateAiProviderPayload[];
};

export type UpdateAiProviderResponse = {
  status: string;
  message: string;
  data: {
    id: number;
    name: string;
    name_display: string;
    api_base_url: string;
    api_version: string;
    api_key: string;
    status: string;
    status_display: string;
    is_deleted: boolean;
    created_at: string;
    updated_at: string;
    models: Array<{
      id: number;
      name: string;
      rate_limit_rpm: number;
      rate_limit_tpm: number;
      status: string;
      default_parameters: Record<string, any>;
      created_at: string;
      updated_at: string;
    }>;
  };
  meta: {
    timestamp: string;
    request_id: string;
    version: string;
  };
};

export async function updateAiProvider(
  id: number,
  payload: UpdateAiProviderPayload,
): Promise<UpdateAiProviderResponse> {
  return apiRequest(`/ai-providers/${id}/`, "PUT", payload);
}

export async function createAiJob(
  jobId: number,
  payload: JobAgentConfigPayload,
): Promise<any> {
  return apiRequest(`/jobs/${jobId}/agent/create/`, "POST", payload);
}

// Removed: getJobStats() which called /jobs/stats/
// Job download API
export async function downloadJobFile(
  jobId: number,
  fileType:
    | "original"
    | "ai_processed"
    | "first_review_processed"
    | "translator_processed"
    | "reviewer2_processed"
    | "arbitrator_processed" = "original",
  token?: string,
): Promise<BlobResponse> {
  const query = new URLSearchParams({ file_type: fileType });
  const url = `/lqa/jobs/${jobId}/download/?${query.toString()}`;
  return apiRequestBlob(url, "GET", undefined, token);
}

// Processing Statistics API
export type ProcessingSource =
  | "ai_processing"
  | "first_reviewer"
  | "translator"
  | "reviewer2"
  | "arbitrator";

export interface ProcessingStatisticsResponse {
  success: boolean;
  data?: any;
  message?: string;
}

export async function getProcessingStatistics(
  jobId: number,
  source: ProcessingSource,
): Promise<ProcessingStatisticsResponse> {
  try {
    const query = new URLSearchParams({ source });
    const res = (await apiRequest(
      `/lqa/jobs/${jobId}/processing-statistics/?${query.toString()}`,
      "GET",
    )) as any;
    return { success: true, data: res };
  } catch (error: any) {
    let message = "Failed to fetch processing statistics";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Download scorecard for a stage
export type ScorecardResultType =
  | "ai_results"
  | "first_review_results"
  | "translator_results"
  | "reviewer2_results"
  | "arbitrator_results";

export async function downloadScorecard(
  jobId: number,
  resultType: ScorecardResultType,
  token?: string,
): Promise<BlobResponse> {
  const query = new URLSearchParams({
    result_type: resultType,
    output_format: "excel",
  });
  const url = `/lqa/scorecard/${jobId}/?${query.toString()}`;
  return apiRequestBlob(url, "GET", undefined, token);
}

export type ErrorReportFileType =
  | "ai_processed"
  | "first_review_processed"
  | "translator_processed"
  | "reviewer2_processed"
  | "arbitrator_processed";

export interface PreviewPagination {
  page: number;
  page_size: number;
  total_rows: number;
  total_pages: number;
}

export interface PreviewTableData {
  job_id?: number;
  job_name?: string;
  result_type?: ScorecardResultType;
  file_type?: ErrorReportFileType;
  headers: string[];
  rows: Record<string, any>[];
  pagination?: PreviewPagination;
}

export interface PreviewTableResponse {
  success: boolean;
  data?: PreviewTableData;
  message?: string;
}

function normalizePreviewResponse(
  response: any,
  fallback: Partial<PreviewTableData>,
): PreviewTableResponse {
  const payload = response?.success && response?.data ? response.data : response;

  return {
    success: true,
    data: {
      job_id: payload?.job_id ?? fallback.job_id,
      job_name: payload?.job_name ?? fallback.job_name,
      result_type: payload?.result_type ?? fallback.result_type,
      file_type: payload?.file_type ?? fallback.file_type,
      headers: Array.isArray(payload?.headers) ? payload.headers : [],
      rows: Array.isArray(payload?.rows) ? payload.rows : [],
      pagination: payload?.pagination,
    },
  };
}

export async function getScorecardPreview(
  jobId: number,
  resultType: ScorecardResultType,
  token?: string,
  page = 1,
  pageSize = 50,
): Promise<PreviewTableResponse> {
  try {
    const query = new URLSearchParams({
      result_type: resultType,
      page: String(page),
      page_size: String(pageSize),
    });
    const response = (await apiRequest(
      `/lqa/scorecard/${jobId}/preview/?${query.toString()}`,
      "GET",
      undefined,
      token,
    )) as any;

    return normalizePreviewResponse(response, {
      job_id: jobId,
      result_type: resultType,
    });
  } catch (error: any) {
    return {
      success: false,
      message: error?.message || "Failed to fetch scorecard preview",
    };
  }
}

export async function getErrorReportPreview(
  jobId: number,
  fileType: ErrorReportFileType,
  token?: string,
  page = 1,
  pageSize = 50,
): Promise<PreviewTableResponse> {
  try {
    const query = new URLSearchParams({
      file_type: fileType,
      page: String(page),
      page_size: String(pageSize),
    });
    const response = (await apiRequest(
      `/lqa/jobs/${jobId}/error-report/preview/?${query.toString()}`,
      "GET",
      undefined,
      token,
    )) as any;

    return normalizePreviewResponse(response, {
      job_id: jobId,
      file_type: fileType,
    });
  } catch (error: any) {
    return {
      success: false,
      message: error?.message || "Failed to fetch error report preview",
    };
  }
}

// Job file details metadata
export interface JobFileDetailsResponse {
  success: boolean;
  data?: {
    job_id: number;
    job_name?: string;
    created_at?: string;
    total_segments: number;
    total_words: number;
    total_file_segments: number;
    total_file_words: number;
    source_language: string;
    target_language: string;
    project_id?: number;
    project_name?: string;
  };
  message?: string;
}

export async function getJobFileDetails(
  jobId: number,
): Promise<JobFileDetailsResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/jobs/${jobId}/file-details/`,
      "GET",
    )) as any;

    // Ensure project information is included if available
    const data = {
      job_id: response.job_id || jobId,
      job_name: response.job_name || response.name,
      created_at: response.created_at,
      total_segments: response.total_segments || 0,
      total_words: response.total_words || 0,
      total_file_segments: response.total_file_segments || 0,
      total_file_words: response.total_file_words || 0,
      source_language: response.source_language || "",
      target_language: response.target_language || "",
      project_id: response.project_id || response.project?.id,
      project_name:
        response.project_name ||
        response.project?.name ||
        response.project?.project_name,
    };

    return { success: true, data };
  } catch (error: any) {
    let message = "Failed to fetch job file details";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// MQM Audible Dashboard API
export type MqmDashboardStepKey = "ai_error_detection" | "mqm_audible_ai";
export type MqmDashboardStepStatus = "pending" | "in_progress" | "completed";

export interface MqmAudibleDashboard {
  job_id: number;
  job_uuid: string | null;
  job_name: string;
  status: string;
  header: {
    created_by: string | null;
    created_at: string | null;
    languages: { source: string | null; target: string | null };
    full_scope: { words: number | null; segments: number | null };
    analysis_scope: { words: number | null; segments: number | null };
    processing_log: { available: boolean; url: string };
  };
  workflow_summary: {
    total_errors: number;
    quality_score: number | null;
    is_pass: boolean | null;
    workflow_progress_percent: number;
  };
  workflow_steps: Array<{
    step: number;
    key: MqmDashboardStepKey;
    label: string;
    description: string;
    status: MqmDashboardStepStatus;
    issues_found?: number;
    last_synced_at?: string | null;
  }>;
  mqm_audible: {
    connected: boolean;
    last_synced_at: string | null;
    total_issues: number;
    partner_url: string | null;
  };
}

export type MqmAudibleDashboardResponse =
  | { success: true; data: MqmAudibleDashboard; meta?: { timestamp?: string } }
  | { success: false; message: string; errorCode?: string };

export async function getMqmAudibleDashboard(
  jobId: number,
): Promise<MqmAudibleDashboardResponse> {
  try {
    const response = (await apiRequest(
      `/jobs/${jobId}/mqm-audible-dashboard/`,
      "GET",
    )) as { status?: string; data?: MqmAudibleDashboard; meta?: { timestamp?: string } };
    if (!response?.data) {
      return { success: false, message: "Empty dashboard response" };
    }
    return { success: true, data: response.data, meta: response.meta };
  } catch (error: any) {
    const payload = error?.payload;
    return {
      success: false,
      message:
        payload?.message ||
        error?.message ||
        "Failed to fetch MQM Audible dashboard",
      errorCode: payload?.error_code,
    };
  }
}

// Job Assignments API
export type AssignmentRole = "reviewer" | "translator" | "arbitrator";

export interface JobAssignmentResponse {
  success: boolean;
  data?: {
    job_id: number;
    job_name: string;
    role: AssignmentRole;
    assignment?: {
      user_id: number;
      email: string;
      display_name: string;
    } | null;
  };
  message?: string;
}

export async function getJobAssignment(
  jobId: number,
  role: AssignmentRole,
): Promise<JobAssignmentResponse> {
  try {
    const query = new URLSearchParams({ role });
    const res = (await apiRequest(
      `/lqa/jobs/${jobId}/assignments/?${query.toString()}`,
      "GET",
    )) as any;
    return res?.success || res?.data ? res : { success: true, data: res };
  } catch (error: any) {
    let message = "Failed to fetch assignment";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

export interface UpdateAssignmentPayload {
  id: number;
}

export async function updateJobAssignment(
  jobId: number,
  role: AssignmentRole,
  payload: UpdateAssignmentPayload,
): Promise<JobAssignmentResponse> {
  try {
    const url = `/lqa/jobs/${jobId}/assignments/?role=${role}`;
    const res = (await apiRequest(url, "PATCH", payload)) as any;
    return res?.success || res?.data ? res : { success: true, data: res };
  } catch (error: any) {
    let message = "Failed to update assignment";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// TB Matches API
export type TbMatch = {
  source: string;
  target: string;
  score?: number;
};

export type TbMatchesResponse = {
  success: boolean;
  data: {
    job_id: number;
    segment_id: string;
    matches: TbMatch[];
  };
};

export async function getTbMatches(
  jobId: number,
  segmentId: string,
): Promise<TbMatchesResponse> {
  const response = (await apiRequest(
    `/term-base/matches/${jobId}/?segment_id=${segmentId}`,
    "GET",
  )) as any;

  // Normalize API response to { data: { job_id, segment_id, matches: TbMatch[] } }
  // Backend returns: { job_id, segment_order, count, tb_matches: [{ matched_source, matched_target, match_score, match_type }] }
  const job_id = response.job_id ?? jobId;
  const segment_id = String(response.segment_order ?? segmentId);
  const rawMatches = Array.isArray(response.tb_matches)
    ? response.tb_matches
    : [];

  const matches: TbMatch[] = rawMatches.map((m: any) => ({
    source: m.matched_source,
    target: m.matched_target,
    score: m.match_score,
  }));

  return {
    success: true,
    data: {
      job_id,
      segment_id,
      matches,
    },
  };
}

// AI Results API
export type AiResult = {
  id: number;
  job: number;
  segment_order: number;
  processing_status: string;
  source_text: string;
  target_text: string;
  lqa_status: string;
  edited_target: string;
  rationale: string;
  error_1_category: string | null;
  error_1_severity: string | null;
  error_2_category: string | null;
  error_2_severity: string | null;
  error_3_category: string | null;
  error_3_severity: string | null;
  created_at: string;
  updated_at: string;
};

export type AiResultsResponse = {
  results: AiResult[];
  next: string | null;
  previous: string | null;
  count: number;
  job_info: {
    id: number;
    name: string;
    status: string;
    stages: string;
  };
};

export async function getAiResults(
  jobId: number,
  url?: string,
  params?: { page?: number; page_size?: number },
): Promise<AiResultsResponse> {
  let endpoint = url || `/lqa/first-reviews/${jobId}/`;

  if (!url && params) {
    const query = new URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    const queryString = query.toString();
    if (queryString) endpoint += `?${queryString}`;
  }

  return apiRequest(endpoint, "GET");
}

// Get specific first-review (Reviewer1) segment
export interface FirstReviewSegmentResponse {
  success: boolean;
  data: AiResult | null;
  message?: string;
}

export async function getFirstReviewSegment(
  jobId: number,
  segmentOrder: number,
): Promise<FirstReviewSegmentResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/first-reviews/${jobId}/segment/${segmentOrder}/`,
      "GET",
    )) as any;

    let segmentData: AiResult | null = null;
    if (response?.success && response?.data) {
      segmentData = response.data as AiResult;
    } else if (response?.results && response.results.length > 0) {
      segmentData = response.results[0] as AiResult;
    } else if (response?.id) {
      segmentData = response as AiResult;
    }

    return { success: true, data: segmentData };
  } catch (error) {
    console.error("Error fetching first review segment:", error);
    return {
      success: false,
      data: null,
      message:
        error instanceof Error
          ? error.message
          : "Failed to fetch first review segment",
    };
  }
}

// First Review (Reviewer1) Action API
export interface FirstReviewActionPayload {
  ai_processing_result_id: number;
  segment_id: number;
  action: "accept" | "reject" | "edit";
  comment?: string;
  edited_target?: string;
  rationale?: string;
}

export interface FirstReviewActionResponse {
  success: boolean;
  data?: any;
  message?: string;
}

export async function submitFirstReviewAction(
  jobId: number,
  payload: FirstReviewActionPayload,
): Promise<FirstReviewActionResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/first-reviews/${jobId}/`,
      "POST",
      payload,
    )) as any;

    return {
      success: true,
      data: response,
    };
  } catch (error: any) {
    console.error("Error submitting first review action:", error);

    let errorMessage = "Failed to submit first review action";
    if (error && typeof error === "object") {
      if (error.message) {
        errorMessage = error.message;
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
      }
    }

    return {
      success: false,
      message: errorMessage,
    };
  }
}

// My Jobs API for Translator Dashboard
export interface MyJob {
  id: number;
  job_name: string;
  project_name: string;
  source_language: string;
  target_language: string;
  job_stage: string;
  total_segments: number;
  completed_tasks: number;
  pending_tasks: number;
  status: "available" | "completed" | "in_progress" | string;
  created_at?: string;
  updated_at?: string;
}

export interface MyJobsResponse {
  success: boolean;
  data: {
    available_jobs: MyJob[];
    completed_jobs: MyJob[];
  };
  message?: string;
}

export interface MyCompletedJobsResponse {
  success: boolean;
  data: MyJob[];
  message?: string;
}

export async function getMyJobs(): Promise<MyJobsResponse> {
  try {
    const response = (await apiRequest("/lqa/my-jobs/", "GET")) as any;

    // If backend already returns partitioned lists, use them directly
    if (response?.available_jobs || response?.completed_jobs) {
      // Map/normalize any items if needed
      const normalize = (job: any): MyJob => {
        const a0 =
          Array.isArray(job.assignments) && job.assignments.length > 0
            ? job.assignments[0]
            : null;
        const normalizedStatus =
          (job.status || "").replace("-", "_") || "in_progress";
        const jobStage =
          job.job_stage || job.stage || a0?.stage_name || a0?.stage || "";

        return {
          id: job.job_id ?? job.id,
          job_name: job.job_name,
          project_name: job.project_name,
          source_language: job.source_language,
          target_language: job.target_language,
          job_stage: jobStage,
          total_segments: job.total_segments ?? a0?.total_segments ?? 0,
          completed_tasks: job.completed_tasks ?? a0?.completed ?? 0,
          pending_tasks: job.pending_tasks ?? a0?.pending ?? 0,
          status: normalizedStatus,
          created_at: job.created_at,
          updated_at: job.updated_at,
        };
      };
      const available = (response.available_jobs || []).map(normalize);
      const completed = (response.completed_jobs || []).map(normalize);
      return {
        success: true,
        data: { available_jobs: available, completed_jobs: completed },
      };
    }

    // Otherwise, assume we received an array of jobs (or wrapped under data/results)
    const rawJobs: any[] = Array.isArray(response)
      ? response
      : Array.isArray(response?.results)
        ? response.results
        : Array.isArray(response?.data)
          ? response.data
          : Array.isArray(response?.jobs)
            ? response.jobs
            : [];

    const toMyJob = (job: any): MyJob => {
      const a0 =
        Array.isArray(job.assignments) && job.assignments.length > 0
          ? job.assignments[0]
          : null;
      const normalizedStatus =
        (job.status || "").replace("-", "_") || "in_progress";
      const jobStage =
        job.job_stage || job.stage || a0?.stage_name || a0?.stage || "";

      return {
        id: job.job_id ?? job.id,
        job_name: job.job_name,
        project_name: job.project_name,
        source_language: job.source_language,
        target_language: job.target_language,
        job_stage: jobStage,
        total_segments: job.total_segments ?? a0?.total_segments ?? 0,
        completed_tasks: job.completed_tasks ?? a0?.completed ?? 0,
        pending_tasks: job.pending_tasks ?? a0?.pending ?? 0,
        status: normalizedStatus,
        created_at: job.created_at,
        updated_at: job.updated_at,
      };
    };

    const normalizedJobs = rawJobs.map(toMyJob);
    const completed_jobs = normalizedJobs.filter(
      (j) =>
        j.status === "completed" ||
        (Array.isArray(response?.assignments) &&
          response.assignments?.[0]?.stage_status === "completed"),
    );
    const available_jobs = normalizedJobs.filter(
      (j) => !completed_jobs.includes(j),
    );

    return { success: true, data: { available_jobs, completed_jobs } };
  } catch (error: any) {
    console.error("Error fetching my jobs:", error);

    let errorMessage = "Failed to fetch jobs";
    if (error && typeof error === "object") {
      if (error.message) {
        errorMessage = error.message;
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
      }
    }

    return {
      success: false,
      data: { available_jobs: [], completed_jobs: [] },
      message: errorMessage,
    };
  }
}

// Completed jobs for Translator Dashboard
export async function getMyCompletedJobs(): Promise<MyCompletedJobsResponse> {
  try {
    const response = (await apiRequest(
      "/lqa/my-completed-jobs/",
      "GET",
    )) as any;

    const normalize = (job: any): MyJob => {
      const a0 =
        Array.isArray(job.assignments) && job.assignments.length > 0
          ? job.assignments[0]
          : null;
      const normalizedStatus =
        (job.status || "").replace("-", "_") || "completed";
      const jobStage =
        job.job_stage || job.stage || a0?.stage_name || a0?.stage || "";

      return {
        id: job.job_id ?? job.id,
        job_name: job.job_name,
        project_name: job.project_name,
        source_language: job.source_language,
        target_language: job.target_language,
        job_stage: jobStage,
        total_segments: job.total_segments ?? a0?.total_segments ?? 0,
        completed_tasks: job.completed_tasks ?? a0?.completed ?? 0,
        pending_tasks: job.pending_tasks ?? a0?.pending ?? 0,
        status: normalizedStatus,
        created_at: job.created_at,
        updated_at: job.updated_at,
      };
    };

    const items: any[] = Array.isArray(response)
      ? response
      : Array.isArray(response?.results)
        ? response.results
        : Array.isArray(response?.data)
          ? response.data
          : Array.isArray(response?.jobs)
            ? response.jobs
            : [];

    return { success: true, data: items.map(normalize) };
  } catch (error: any) {
    console.error("Error fetching my completed jobs:", error);
    let message = "Failed to fetch completed jobs";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, data: [], message };
  }
}

// LQA Accept API
export type LqaAcceptPayload = {
  ai_processing_result_id: number;
  segment_id: number;
  action: string;
};

export type LqaAcceptResponse = {
  success: boolean;
  message?: string;
  data?: any;
};

export async function acceptLqaResult(
  jobId: number,
  payload: LqaAcceptPayload,
): Promise<LqaAcceptResponse> {
  return apiRequest(`/lqa/translations/${jobId}/`, "POST", payload);
}

// LQA Reject API
export type LqaRejectPayload = {
  ai_processing_result_id: number;
  segment_id: number;
  action: string;
};

export type LqaRejectResponse = {
  success: boolean;
  message?: string;
  data?: any;
};

export async function rejectLqaResult(
  jobId: number,
  payload: LqaRejectPayload,
): Promise<LqaRejectResponse> {
  return apiRequest(`/lqa/translations/${jobId}/`, "POST", payload);
}

// LQA Edit API
export type LqaEditPayload = {
  ai_processing_result_id: number;
  segment_id: number;
  action: string; // "edit"
  edited_target?: string;
  rationale?: string;
  error_1_category?: string;
  error_1_severity?: string;
  error_2_category?: string;
  error_2_severity?: string;
  error_3_category?: string;
  error_3_severity?: string;
};

export type LqaEditResponse = {
  success: boolean;
  message?: string;
  data?: any;
};

export async function editLqaResult(
  jobId: number,
  payload: LqaEditPayload,
): Promise<LqaEditResponse> {
  return apiRequest(`/lqa/translations/${jobId}/`, "POST", payload);
}

// Translator Results API
export interface TranslatorResult {
  id: number;
  job: number;
  segment_order: number;
  segment_status?: "pending" | "completed" | string;
  reviewer_name: string;
  action: string;
  action_display: string;
  source_text: string;
  target_text: string;
  edited_target: string;
  rationale: string;
  comment: string | null;
  error_1_category: string | null;
  error_1_severity: string | null;
  error_2_category: string | null;
  error_2_severity: string | null;
  error_3_category: string | null;
  error_3_severity: string | null;
  reviewed_at: string;
}

export interface TranslatorResultsResponse {
  success: boolean;
  data: {
    count: number;
    next: string | null;
    previous: string | null;
    results: TranslatorResult[];
  };
}

export async function getTranslatorResults(
  jobId: number,
  params?: { page?: number; page_size?: number },
): Promise<TranslatorResultsResponse> {
  try {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));

    const queryString = query.toString();
    const endpoint = `/lqa/translations/${jobId}/${queryString ? `?${queryString}` : ""}`;
    const response = (await apiRequest(endpoint, "GET")) as any;

    // Handle different possible response structures
    let data: {
      count: number;
      next: string | null;
      previous: string | null;
      results: TranslatorResult[];
    };

    if (response.success && response.data) {
      // Response has success wrapper
      data = response.data;
    } else if (response.count !== undefined) {
      // Response is direct data
      data = response;
    } else if (Array.isArray(response)) {
      // Direct array response
      data = {
        count: response.length,
        next: null,
        previous: null,
        results: response,
      };
    } else {
      // Fallback
      data = { count: 0, next: null, previous: null, results: [] };
    }

    return {
      success: true,
      data: data,
    };
  } catch (error) {
    console.error("Error fetching translator results:", error);
    return {
      success: false,
      data: { count: 0, next: null, previous: null, results: [] },
    };
  }
}

// Get individual translator segment
export interface TranslatorSegmentResponse {
  success: boolean;
  data: TranslatorResult | null;
  message?: string;
}

export async function getTranslatorSegment(
  jobId: number,
  segmentOrder: number,
): Promise<TranslatorSegmentResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/translations/${jobId}/segment/${segmentOrder}/`,
      "GET",
    )) as any;

    // Check if we have valid data
    if (!response) {
      throw new Error("Empty response from API");
    }

    // Handle different response structures
    let segmentData: TranslatorResult | null = null;

    if (response.success && response.data) {
      segmentData = response.data;
    } else if (response.results && response.results.length > 0) {
      segmentData = response.results[0];
    } else if (response.id) {
      // Direct segment object
      segmentData = response;
    }

    if (segmentData) {
      return { success: true, data: segmentData };
    }

    // Fallback 1: try filtered list by segment_order
    try {
      const filtered = (await apiRequest(
        `/lqa/translations/${jobId}/?segment_order=${segmentOrder}`,
        "GET",
      )) as any;
      if (
        filtered?.results &&
        Array.isArray(filtered.results) &&
        filtered.results.length > 0
      ) {
        const match =
          filtered.results.find((r: any) => r.segment_order === segmentOrder) ||
          filtered.results[0];
        if (match) {
          return { success: true, data: match };
        }
      }
    } catch (innerErr) {
      console.warn("Fallback (filter by segment_order) failed:", innerErr);
    }

    // Fallback 2: compute page and fetch then find segment
    try {
      const page = Math.max(1, Math.ceil(segmentOrder / 20));
      const pageResp = (await apiRequest(
        `/lqa/translations/${jobId}/?page=${page}`,
        "GET",
      )) as any;
      if (pageResp?.results && Array.isArray(pageResp.results)) {
        const match = pageResp.results.find(
          (r: any) => r.segment_order === segmentOrder,
        );
        if (match) {
          return { success: true, data: match };
        }
      }
    } catch (innerErr2) {
      console.warn("Fallback (page fetch) failed:", innerErr2);
    }

    // If still nothing, return not found with message
    return {
      success: false,
      data: null,
      message: `Segment ${segmentOrder} not found for job ${jobId}`,
    };
  } catch (error: any) {
    console.warn(
      `Error fetching translator segment for job ${jobId}, segment ${segmentOrder}:`,
    );
    console.warn("Error object:", error);

    let errorMessage = `Failed to fetch translator segment for job ${jobId}, segment ${segmentOrder}`;

    if (error && typeof error === "object") {
      if (error.message) {
        errorMessage = error.message;
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
      }
    } else if (error instanceof Error) {
      errorMessage = error.message;
    }

    // Try fallbacks also on error
    try {
      const filtered = (await apiRequest(
        `/lqa/translations/${jobId}/?segment_order=${segmentOrder}`,
        "GET",
      )) as any;
      if (
        filtered?.results &&
        Array.isArray(filtered.results) &&
        filtered.results.length > 0
      ) {
        const match =
          filtered.results.find((r: any) => r.segment_order === segmentOrder) ||
          filtered.results[0];
        if (match) {
          return { success: true, data: match };
        }
      }
    } catch {}

    try {
      const page = Math.max(1, Math.ceil(segmentOrder / 20));
      const pageResp = (await apiRequest(
        `/lqa/translations/${jobId}/?page=${page}`,
        "GET",
      )) as any;
      if (pageResp?.results && Array.isArray(pageResp.results)) {
        const match = pageResp.results.find(
          (r: any) => r.segment_order === segmentOrder,
        );
        if (match) {
          return { success: true, data: match };
        }
      }
    } catch {}

    return { success: false, data: null, message: errorMessage };
  }
}

// Translator Actions API
export interface TranslatorActionPayload {
  segment_id: number;
  action: "accept" | "reject";
  comment?: string | null;
}

export interface TranslatorActionResponse {
  success: boolean;
  message?: string;
  data?: any;
}

export async function submitTranslatorAction(
  jobId: number,
  payload: TranslatorActionPayload,
): Promise<TranslatorActionResponse> {
  try {
    const response = await apiRequest(
      `/lqa/translations/${jobId}/`,
      "POST",
      payload,
    );
    return {
      success: true,
      data: response,
    };
  } catch (error) {
    console.error("Error submitting translator action:", error);
    return {
      success: false,
      message: error instanceof Error ? error.message : "An error occurred",
    };
  }
}

// Translator filters API
export interface TranslatorFiltersResponse {
  success: boolean;
  data?: any;
  message?: string;
}

export async function getTranslatorFilters(
  jobId: number,
  params?: {
    stage?: "translator" | "reviewer2" | "arbitrator" | string;
    segment_order?: number;
    segment_status?: "pending" | "completed";
    source_text?: string;
    action?: "accept" | "reject" | "edit" | "pending";
    page?: number;
    page_size?: number;
  },
): Promise<TranslatorFiltersResponse> {
  try {
    const query = new URLSearchParams();

    // Map stage name to API stage identifier
    const stageMap: Record<string, string> = {
      "first reviewer": "first_reviewer",
      first_reviewer: "first_reviewer",
      "reviewer 1": "first_reviewer",
      reviewer1: "first_reviewer",
      translator: "translator",
      "reviewer 2": "reviewer2",
      reviewer2: "reviewer2",
      arbitrator: "arbitrator",
    };

    const inputStage = (params?.stage || "translator").toString().toLowerCase();
    const stage = stageMap[inputStage] || inputStage;
    query.set("stage", stage);
    if (params?.segment_order !== undefined)
      query.set("segment_order", String(params.segment_order));
    if (params?.segment_status)
      query.set("segment_status", params.segment_status);
    if (params?.source_text) query.set("source_text", params.source_text);
    if (params?.action) query.set("action", params.action);
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));

    const response = (await apiRequest(
      `/lqa/filters/${jobId}/?${query.toString()}`,
      "GET",
    )) as any;
    return { success: true, data: response };
  } catch (error: any) {
    const msg =
      (error &&
        typeof error === "object" &&
        (error.message || error.payload?.detail)) ||
      "Failed to fetch filters";
    console.warn("Translator filters not available:", msg);
    let message = "Failed to fetch filters";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Reviewer 2 interfaces and functions
export interface Reviewer2Result {
  id: number;
  job: number;
  segment_order: number;
  reviewer2: number;
  reviewer2_name: string;
  action: string;
  action_display: string;
  source_text: string;
  target_text: string;
  edited_target: string;
  rationale: string;
  comment: string | null;
  translator_comment: string | null;
  error_1_category: string | null;
  error_1_severity: string | null;
  error_2_category: string | null;
  error_2_severity: string | null;
  error_3_category: string | null;
  error_3_severity: string | null;
  reviewed_at: string;
  updated_at: string;
}

export interface Reviewer2ResultsResponse {
  success: boolean;
  data: {
    count: number;
    next: string | null;
    previous: string | null;
    results: Reviewer2Result[];
  };
}

export interface Reviewer2SegmentResponse {
  success: boolean;
  data: Reviewer2Result;
}

// Get all reviewer 2 results for a job
export async function getReviewer2Results(
  jobId: number,
  params?: { page?: number; page_size?: number },
): Promise<Reviewer2ResultsResponse> {
  try {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));

    const queryString = query.toString();
    const endpoint = `/lqa/reviewer2/${jobId}/${queryString ? `?${queryString}` : ""}`;

    const response = (await apiRequest(endpoint, "GET")) as {
      count: number;
      next: string | null;
      previous: string | null;
      results: Reviewer2Result[];
    };

    return {
      success: true,
      data: response,
    };
  } catch (error) {
    console.error("Error fetching reviewer 2 results:", error);
    return {
      success: false,
      data: {
        count: 0,
        next: null,
        previous: null,
        results: [],
      },
    };
  }
}

// Get specific segment for reviewer 2
export async function getReviewer2Segment(
  jobId: number,
  segmentOrder: number,
): Promise<Reviewer2SegmentResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/reviewer2/${jobId}/segment/${segmentOrder}/`,
      "GET",
    )) as any;

    return {
      success: true,
      data: response.results?.[0] || response, // Handle both array and single object responses
    };
  } catch (error) {
    console.error("Error fetching reviewer 2 segment:", error);
    throw error;
  }
}

// Arbitrator APIs
export type ArbitratorResult = {
  id: number;
  job: number;
  segment_order: number;
  action: string;
  action_display: string;
  arbitrator: number;
  arbitrator_name: string;
  source_text: string;
  target_text: string;
  edited_target: string;
  rationale: string;
  comment: string | null;
  translator_comment: string | null;
  reviewer2_comment: string | null;
  error_1_category: string | null;
  error_1_severity: string | null;
  error_2_category: string | null;
  error_2_severity: string | null;
  error_3_category: string | null;
  error_3_severity: string | null;
  arbitrated_at: string;
  updated_at: string;
};

export type ArbitratorResultsResponse = {
  success: boolean;
  data: {
    count: number;
    next: string | null;
    previous: string | null;
    results: ArbitratorResult[];
  };
  message?: string;
};

export async function getArbitratorResults(
  jobId: number,
  params?: { page?: number; page_size?: number },
): Promise<ArbitratorResultsResponse> {
  try {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));

    const queryString = query.toString();
    const endpoint = `/lqa/arbitrator/${jobId}/${queryString ? `?${queryString}` : ""}`;

    const response = (await apiRequest(endpoint, "GET")) as any;

    // Handle different possible response structures
    let data: {
      count: number;
      next: string | null;
      previous: string | null;
      results: ArbitratorResult[];
    };

    if (response.success && response.data) {
      // Response has success wrapper
      data = response.data;
    } else if (response.count !== undefined) {
      // Response is direct data
      data = response;
    } else {
      // Fallback
      data = { count: 0, next: null, previous: null, results: [] };
    }

    return {
      success: true,
      data: data,
    };
  } catch (error) {
    console.error("Error fetching arbitrator results:", error);
    return {
      success: false,
      data: { count: 0, next: null, previous: null, results: [] },
      message:
        error instanceof Error
          ? error.message
          : "Failed to fetch arbitrator results",
    };
  }
}

export type ArbitratorSegmentResponse = {
  success: boolean;
  data: ArbitratorResult | null;
  message?: string;
};

export async function getArbitratorSegment(
  jobId: number,
  segmentOrder: number,
): Promise<ArbitratorSegmentResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/arbitrator/${jobId}/segment/${segmentOrder}/`,
      "GET",
    )) as any;

    // Check if we have valid data
    if (!response) {
      throw new Error("Empty response from API");
    }

    return {
      success: true,
      data: response.results?.[0] || response,
    };
  } catch (error: any) {
    console.error(
      `Error fetching arbitrator segment for job ${jobId}, segment ${segmentOrder}:`,
    );
    console.error("Error object:", error);

    let errorMessage = `Failed to fetch arbitrator segment for job ${jobId}, segment ${segmentOrder}`;

    if (error && typeof error === "object") {
      if (error.message) {
        errorMessage = error.message;
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
      }
    } else if (error instanceof Error) {
      errorMessage = error.message;
    }

    return {
      success: false,
      data: null,
      message: errorMessage,
    };
  }
}

// File Data API for Full Context
export type FileDataResponse = {
  success: boolean;
  data: {
    segments: Array<{
      id: string;
      source: string;
      target: string;
      [key: string]: any;
    }>;
  };
  message?: string;
};

export async function getFileData(jobId: number): Promise<FileDataResponse> {
  try {
    const response = (await apiRequest(
      `/jobs/${jobId}/file-data/`,
      "GET",
    )) as any;

    return {
      success: true,
      data: response.data || response,
      message: response.message,
    };
  } catch (error) {
    console.error("Error fetching file data:", error);
    return {
      success: false,
      data: { segments: [] },
      message:
        error instanceof Error ? error.message : "Failed to fetch file data",
    };
  }
}

// Server-side full context filtering
export type FileDataFilterParams = {
  filter_column: "source" | "target";
  filter_value: string;
  filter_type?: "exact" | "contains";
};

export async function filterFileData(
  jobId: number,
  params: FileDataFilterParams,
): Promise<FileDataResponse> {
  try {
    const query = new URLSearchParams({
      filter_column: params.filter_column,
      filter_value: params.filter_value,
      filter_type: params.filter_type || "contains",
    });
    const response = (await apiRequest(
      `/jobs/${jobId}/file-data/filters/?${query.toString()}`,
      "GET",
    )) as any;
    return {
      success: true,
      data: response.data || response,
      message: response.message,
    };
  } catch (error) {
    console.error("Error filtering file data:", error);
    return {
      success: false,
      data: { segments: [] },
      message:
        error instanceof Error ? error.message : "Failed to filter file data",
    };
  }
}

// Reviewer2 Actions API
export interface Reviewer2ActionPayload {
  segment_id: number;
  action: "pending" | "accept" | "reject" | "edit";
  reviewer2_edited_target?: string;
  reviewer2_rationale?: string;
  comment?: string;
  reviewer2_error_1_category?: string;
  reviewer2_error_1_severity?: string;
  reviewer2_error_2_category?: string;
  reviewer2_error_2_severity?: string;
  reviewer2_error_3_category?: string;
  reviewer2_error_3_severity?: string;
}

export type Reviewer2ActionResponse = {
  success: boolean;
  message: string;
  data?: any;
};

export async function submitReviewer2Action(
  jobId: number,
  payload: Reviewer2ActionPayload,
): Promise<Reviewer2ActionResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/reviewer2/${jobId}/`,
      "POST",
      payload,
    )) as any;

    return {
      success: true,
      message: response.message || "Action submitted successfully",
      data: response.data,
    };
  } catch (error) {
    console.error("Error submitting Reviewer2 action:", error);
    return {
      success: false,
      message:
        error instanceof Error
          ? error.message
          : "Failed to submit Reviewer2 action",
    };
  }
}

// Arbitrator Action API Types and Functions
export interface ArbitratorActionPayload {
  segment_id: number;
  action: "accept" | "reject" | "edit";
  arbitrator_edited_target?: string;
  arbitrator_rationale?: string;
  comments?: string;
  arbitrator_error_1_category?: string;
  arbitrator_error_1_severity?: string;
  arbitrator_error_2_category?: string;
  arbitrator_error_2_severity?: string;
  arbitrator_error_3_category?: string;
  arbitrator_error_3_severity?: string;
}

export interface ArbitratorActionResponse {
  success: boolean;
  data?: any;
  message?: string;
}

export async function submitArbitratorAction(
  jobId: number,
  payload: ArbitratorActionPayload,
): Promise<ArbitratorActionResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/arbitrator/${jobId}/`,
      "POST",
      payload,
    )) as any;

    return {
      success: true,
      data: response,
      message: "Arbitrator action submitted successfully",
    };
  } catch (error: any) {
    console.error("Error submitting arbitrator action:", error);
    return {
      success: false,
      message: error?.message || "Failed to submit arbitrator action",
    };
  }
}

// Submit First Reviewer Stage
export interface SubmitStageResponse {
  success: boolean;
  data?: any;
  message?: string;
}

export async function submitFirstReviewerStage(
  jobId: number,
): Promise<SubmitStageResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/first-reviews/${jobId}/submit/`,
      "POST",
    )) as any;
    return { success: true, data: response };
  } catch (error: any) {
    let message = "Failed to submit first reviewer stage";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Submit Translator Stage
export async function submitTranslatorStage(
  jobId: number,
): Promise<SubmitStageResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/translations/${jobId}/submit/`,
      "POST",
    )) as any;
    return { success: true, data: response };
  } catch (error: any) {
    let message = "Failed to submit translator stage";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Submit Reviewer2 Stage
export async function submitReviewer2Stage(
  jobId: number,
): Promise<SubmitStageResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/reviewer2/${jobId}/submit/`,
      "POST",
    )) as any;
    return { success: true, data: response };
  } catch (error: any) {
    let message = "Failed to submit reviewer2 stage";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Submit Arbitrator Stage
export async function submitArbitratorStage(
  jobId: number,
): Promise<SubmitStageResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/arbitrator/${jobId}/submit/`,
      "POST",
    )) as any;
    return { success: true, data: response };
  } catch (error: any) {
    let message = "Failed to submit arbitrator stage";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Accept assignment API
export type AssignmentStage =
  | "reviewer1"
  | "translator"
  | "reviewer2"
  | "arbitrator";

export async function acceptJobAssignment(
  jobId: number,
  stage: AssignmentStage,
): Promise<SubmitStageResponse> {
  try {
    const response = (await apiRequest(
      `/lqa/jobs/${jobId}/assignments/accept/`,
      "POST",
      { stage },
    )) as any;
    return { success: true, data: response };
  } catch (error: any) {
    let message = "Failed to accept assignment";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// Submit Reviewer2 Stage
// (duplicate removed)

// Delete Job API
export interface DeleteJobResponse {
  success: boolean;
  message?: string;
  data?: any;
}

export async function deleteJob(jobId: number): Promise<DeleteJobResponse> {
  try {
    const response = (await apiRequest(`/jobs/${jobId}/`, "DELETE")) as any;
    return {
      success: true,
      data: response,
      message: response?.message || "Job deleted successfully",
    };
  } catch (error: any) {
    console.error("Error deleting job:", error);
    let message = "Failed to delete job";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return {
      success: false,
      message,
    };
  }
}

// Bulk Delete Jobs API
export interface BulkDeleteJobsResponse {
  success: boolean;
  message?: string;
  data?:
    | {
        deleted?: number[];
        failed?: Array<{ id: number; error: string }>;
      }
    | any;
}

export async function bulkDeleteJobs(
  jobIds: number[],
): Promise<BulkDeleteJobsResponse> {
  try {
    const response = (await apiRequest("/jobs/bulk-delete/", "DELETE", {
      job_ids: jobIds,
    })) as any;
    return {
      success: true,
      data: response,
      message: response?.message || "Jobs deleted successfully",
    };
  } catch (error: any) {
    console.error("Error bulk deleting jobs:", error);
    let message = "Failed to bulk delete jobs";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

export interface QueueJobsForAiProcessingResponse {
  success: boolean;
  message?: string;
  data?: any;
}

export async function queueJobsForAiProcessing(
  jobIds: number[],
): Promise<QueueJobsForAiProcessingResponse> {
  try {
    const payload = jobIds.map((jobId, index) => ({
      job_id: jobId,
      order: index + 1,
    }));

    const response = (await apiRequest(
      "/jobs/ai-processing/queue/add/",
      "POST",
      payload,
    )) as any;

    return {
      success: true,
      data: response,
      message: response?.message || "Jobs added to AI processing queue",
    };
  } catch (error: any) {
    console.error("Error adding jobs to AI processing queue:", error);
    let message = "Failed to add jobs to AI processing queue";
    if (error && typeof error === "object") {
      if (error.message) message = error.message;
      else if (error.status)
        message = `API Error ${error.status}: ${error.payload?.detail || "Unknown error"}`;
    }
    return { success: false, message };
  }
}

// --- Processing Log Report APIs ---

export interface ProcessingReportResponse {
  success: boolean;
  job_id: number;
  report_path?: string;
  has_report?: boolean;
  message?: string;
  error?: string;
}

export async function generateProcessingReport(
  jobId: number,
): Promise<ProcessingReportResponse> {
  return apiRequest(`/jobs/${jobId}/processing-report/generate/`, "POST");
}

export async function getProcessingReport(
  jobId: number,
): Promise<ProcessingReportResponse> {
  return apiRequest(`/jobs/${jobId}/processing-report/`, "GET");
}

export async function downloadProcessingReport(
  jobId: number,
): Promise<BlobResponse> {
  return apiRequestBlob(`/jobs/${jobId}/processing-report/download/`, "GET");
}

export interface ProcessingLogEntry {
  id: number;
  timestamp: string;
  level: string;
  step: string;
  step_display: string;
  message: string;
  agent: string;
  actor: string | null;
  details: Record<string, unknown>;
}

export interface ProcessingLogsResponse {
  success: boolean;
  job_id: number;
  total_count: number;
  page: number;
  page_size: number;
  logs: ProcessingLogEntry[];
}

export async function getProcessingLogs(
  jobId: number,
  params?: { level?: string; step?: string; page?: number; page_size?: number },
): Promise<ProcessingLogsResponse> {
  const searchParams = new URLSearchParams();
  if (params?.level) searchParams.set("level", params.level);
  if (params?.step) searchParams.set("step", params.step);
  if (params?.page) searchParams.set("page", String(params.page));
  if (params?.page_size) searchParams.set("page_size", String(params.page_size));
  const qs = searchParams.toString();
  return apiRequest(`/jobs/${jobId}/processing-logs/${qs ? `?${qs}` : ""}`, "GET");
}
