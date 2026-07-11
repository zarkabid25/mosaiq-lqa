import { apiRequest } from "./api"

// ── Response types ──────────────────────────────────────────────

export interface CostEstimateFile {
  file_name: string
  segments: number
  source_words: number
  target_words: number
  total_words: number
  file_size_mb: number
  error?: string
}

export interface CostEstimateSummary {
  total_files: number
  total_segments: number
  total_source_words: number
  total_target_words: number
  total_words: number
  estimated_source_tokens: number
  estimated_target_tokens: number
  source_token_ratio: number
  target_token_ratio: number
}

export interface CostByModel {
  provider: string
  model: string
  input_cost_per_million: number
  output_cost_per_million: number
  cache_read_cost_per_million: number
  context_window: number
  max_output_tokens: number
  supports_caching: boolean
  estimated_input_cost: number
  estimated_output_cost: number
  estimated_cache_savings: number
  estimated_total_cost: number
  estimated_total_cost_without_cache: number
  is_default: boolean
}

export interface CostEstimateResponse {
  success: boolean
  data: {
    summary: CostEstimateSummary
    files: CostEstimateFile[]
    pipeline_estimate: {
      total_input_tokens: number
      cache_creation_tokens: number
      cache_read_tokens: number
      non_cached_input_tokens: number
      total_output_tokens: number
      agents_count: number
      system_prompt_tokens_per_agent: number
      avg_output_tokens_per_segment_per_agent: number
    }
    cost_by_model: CostByModel[]
    pricing_last_updated: string | null
  }
  error?: string
}

export interface ModelPricingEntry {
  provider: string
  model_name: string
  input_cost_per_million: number
  output_cost_per_million: number
  cache_creation_cost_per_million: number | null
  cache_read_cost_per_million: number | null
  context_window: number | null
  max_output_tokens: number | null
  source: string
  last_updated: string
}

export interface ModelPricingResponse {
  success: boolean
  data: ModelPricingEntry[]
  count: number
}

// ── API calls ───────────────────────────────────────────────────

// Segment selection mirrors the Job model and is forwarded to
// POST /api/lqa/cost-estimate/. Always send `allSegment` explicitly
// and, when it is false, send all four filter fields (use 0 for the
// disabled ones) — the backend's priority order is row range >
// percentage > number_of_words.
export interface CostEstimateSegmentSelection {
  allSegment: boolean
  initialRowNumber?: number
  finalRowNumber?: number
  percentage?: number
  numberOfWords?: number
}

function appendSegmentSelection(
  formData: FormData,
  segment?: CostEstimateSegmentSelection,
) {
  if (!segment) return
  formData.append("all_segment", segment.allSegment ? "true" : "false")
  if (segment.allSegment) return
  formData.append("initial_row_number", String(segment.initialRowNumber ?? 0))
  formData.append("final_row_number", String(segment.finalRowNumber ?? 0))
  formData.append("percentage", String(segment.percentage ?? 0))
  formData.append("number_of_words", String(segment.numberOfWords ?? 0))
}

export async function estimateCostByWordCount(
  wordCount: number,
  sourceLanguage?: string,
  targetLanguage?: string,
  segment?: CostEstimateSegmentSelection,
): Promise<CostEstimateResponse> {
  const formData = new FormData()
  formData.append("word_count", wordCount.toString())
  if (sourceLanguage) formData.append("source_language", sourceLanguage)
  if (targetLanguage) formData.append("target_language", targetLanguage)
  appendSegmentSelection(formData, segment)
  return apiRequest("/lqa/cost-estimate/", "POST", formData)
}

export async function estimateCostByFiles(
  files: File[],
  sourceColumn?: string,
  targetColumn?: string,
  sourceLanguage?: string,
  targetLanguage?: string,
  segment?: CostEstimateSegmentSelection,
): Promise<CostEstimateResponse> {
  const formData = new FormData()
  files.forEach((f) => formData.append("files", f))
  if (sourceColumn) formData.append("source_column", sourceColumn)
  if (targetColumn) formData.append("target_column", targetColumn)
  if (sourceLanguage) formData.append("source_language", sourceLanguage)
  if (targetLanguage) formData.append("target_language", targetLanguage)
  appendSegmentSelection(formData, segment)
  return apiRequest("/lqa/cost-estimate/", "POST", formData)
}

// Fast path: file already lives on the server (uploaded via
// POST /api/lqa/file-upload/bulk/). The backend reads the persisted file
// from disk instead of accepting a re-upload, and for full-file estimates
// reads cached counts straight from the FileUpload row's headers — no
// parse at all. Typically 10–50× faster than estimateCostByFiles for
// repeat estimates on the same file.
export async function estimateCostByFileUploadId(
  fileUploadId: number,
  sourceLanguage?: string,
  targetLanguage?: string,
  segment?: CostEstimateSegmentSelection,
  sourceColumn?: string,
  targetColumn?: string,
): Promise<CostEstimateResponse> {
  const formData = new FormData()
  formData.append("file_upload_id", String(fileUploadId))
  if (sourceLanguage) formData.append("source_language", sourceLanguage)
  if (targetLanguage) formData.append("target_language", targetLanguage)
  if (sourceColumn) formData.append("source_column", sourceColumn)
  if (targetColumn) formData.append("target_column", targetColumn)
  appendSegmentSelection(formData, segment)
  return apiRequest("/lqa/cost-estimate/", "POST", formData)
}

// ── Job cost estimate (per-agent) ───────────────────────────────

export interface JobAgentCostEstimate {
  provider: string
  model: string
  estimated_input_tokens: number
  estimated_output_tokens: number
  supports_caching: boolean
  estimated_input_cost: number
  estimated_output_cost: number
  estimated_cache_savings: number
  estimated_cost: number
}

export interface JobCostEstimateResponse {
  success: boolean
  data: {
    job_id: number
    file_name: string
    total_segments: number
    total_source_words: number
    total_target_words: number
    total_words: number
    agent1: JobAgentCostEstimate
    agent2: JobAgentCostEstimate
    combined_total_cost: number
    pricing_last_updated: string | null
  }
  error?: string
}

export async function getJobCostEstimate(
  jobId: number,
  params: {
    agent1_provider: string
    agent1_model: string
    agent2_provider: string
    agent2_model: string
  }
): Promise<JobCostEstimateResponse> {
  const qs = new URLSearchParams(params).toString()
  return apiRequest(`/lqa/jobs/${jobId}/cost-estimate/?${qs}`, "GET")
}

export async function getModelPricing(
  provider?: string
): Promise<ModelPricingResponse> {
  const url = provider
    ? `/lqa/model-pricing/?provider=${provider}`
    : "/lqa/model-pricing/"
  return apiRequest(url, "GET")
}
