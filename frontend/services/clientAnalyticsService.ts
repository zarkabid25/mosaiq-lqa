import { apiRequest } from "./api";

export type AnalyticsGranularity = "daily" | "weekly" | "monthly" | "yearly";

export type AnalyticsQueryParams = {
  date_from?: string;
  date_to?: string;
  granularity?: AnalyticsGranularity;
  project_ids?: number[];
  source_language_ids?: number[];
  target_language_ids?: number[];
  linguist_ids?: number[];
  workflow?: string;
};

export type JobsEfficiencyQueryParams = AnalyticsQueryParams & {
  search?: string;
  page?: number;
  page_size?: number;
};

export type AnalyticsPagination = {
  current_page: number;
  page_size: number;
  total_pages: number;
  total_items: number;
  has_next: boolean;
  has_previous: boolean;
};

export type AnalyticsFilterProject = {
  id: number;
  project_name: string;
};

export type AnalyticsFilterLanguage = {
  id: number;
  code: string;
  name: string;
};

export type AnalyticsFilterLinguist = {
  id: number;
  name: string;
  email: string;
};

export type AnalyticsFilterWorkflow = {
  value: string;
  label: string;
};

export type AnalyticsFilterGranularity = {
  value: AnalyticsGranularity;
  label: string;
};

export type AnalyticsFiltersResponse = {
  status: string;
  message: string;
  data: {
    projects: AnalyticsFilterProject[];
    source_languages: AnalyticsFilterLanguage[];
    target_languages: AnalyticsFilterLanguage[];
    linguists: AnalyticsFilterLinguist[];
    workflows: AnalyticsFilterWorkflow[];
    granularities: AnalyticsFilterGranularity[];
  };
};

export type AnalyticsSummaryResponse = {
  status: string;
  message: string;
  data: {
    avg_quality_score: number;
    avg_quality_score_delta: number;
    pass_rate: number;
    jobs_passed: number;
    jobs_processed: number;
    total_volume_words: number;
    top_error: {
      category: string;
      count: number;
      delta_percent: number;
    } | null;
  };
};

export type ErrorBreakdownItem = {
  category: string;
  critical: number;
  major: number;
  minor: number;
  total: number;
};

export type ErrorBreakdownResponse = {
  status: string;
  message: string;
  data: ErrorBreakdownItem[];
};

export type QualityTrendSeries = {
  language: string;
  language_code: string;
  data_points: Array<{
    period: string;
    avg_score: number;
  }>;
};

export type QualityTrendResponse = {
  status: string;
  message: string;
  data: QualityTrendSeries[];
};

export type RiskMatrixOverallLanguage = {
  avg_quality_score: number;
  job_count: number;
};

export type RiskMatrixResponse = {
  status: string;
  message: string;
  data: {
    languages: Array<{
      code: string;
      name: string;
    }>;
    overall_by_language: Record<string, RiskMatrixOverallLanguage>;
    projects: Array<{
      project_id: number;
      project_name: string;
      languages: Record<string, number>;
    }>;
  };
};

export type InsightsResponse = {
  status: string;
  message: string;
  data: {
    insights: string[];
  };
};

export type JobsEfficiencyItem = {
  job_id: number;
  job_name: string;
  score: number;
  ai_precision: number;
  ai_precision_delta: number;
  translator_pushback: number;
  translator_pushback_delta: number;
  reviewer_hold: number;
  reviewer_hold_delta: number;
  arbitration: number;
  arbitration_delta: number;
};

export type JobsEfficiencyResponse = {
  status: string;
  message: string;
  data: JobsEfficiencyItem[];
  pagination: AnalyticsPagination;
};

function buildQuery(
  params?: Record<string, string | number | number[] | undefined>
) {
  const query = new URLSearchParams();

  Object.entries(params || {}).forEach(([key, value]) => {
    if (Array.isArray(value)) {
      if (value.length > 0) {
        query.set(key, value.join(","));
      }
      return;
    }

    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });

  const queryString = query.toString();
  return queryString ? `?${queryString}` : "";
}

export async function getClientAnalyticsSummary(
  clientId: number,
  params?: AnalyticsQueryParams
): Promise<AnalyticsSummaryResponse> {
  return apiRequest(
    `/clients/${clientId}/analytics/summary/${buildQuery(params)}`,
    "GET"
  );
}

export async function getClientAnalyticsErrorBreakdown(
  clientId: number,
  params?: AnalyticsQueryParams
): Promise<ErrorBreakdownResponse> {
  return apiRequest(
    `/clients/${clientId}/analytics/error-breakdown/${buildQuery(params)}`,
    "GET"
  );
}

export async function getClientAnalyticsQualityTrend(
  clientId: number,
  params?: AnalyticsQueryParams
): Promise<QualityTrendResponse> {
  return apiRequest(
    `/clients/${clientId}/analytics/quality-trend/${buildQuery(params)}`,
    "GET"
  );
}

export async function getClientAnalyticsRiskMatrix(
  clientId: number,
  params?: AnalyticsQueryParams
): Promise<RiskMatrixResponse> {
  return apiRequest(
    `/clients/${clientId}/analytics/risk-matrix/${buildQuery(params)}`,
    "GET"
  );
}

export async function getClientAnalyticsInsights(
  clientId: number,
  params?: AnalyticsQueryParams
) {
  return apiRequest<InsightsResponse>(
    `/clients/${clientId}/analytics/insights/${buildQuery(params)}`,
    "GET"
  );
}

export async function getClientAnalyticsJobsEfficiency(
  clientId: number,
  params?: JobsEfficiencyQueryParams
) {
  return apiRequest<JobsEfficiencyResponse>(
    `/clients/${clientId}/analytics/jobs-efficiency/${buildQuery(params)}`,
    "GET"
  );
}

export async function getClientAnalyticsFilters(clientId: number) {
  return apiRequest<AnalyticsFiltersResponse>(
    `/clients/${clientId}/analytics/filters/`,
    "GET"
  );
}
