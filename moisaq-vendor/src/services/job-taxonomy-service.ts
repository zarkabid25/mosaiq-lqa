/**
 * Job taxonomy API service.
 * Endpoint: GET /api/jobs/:jobId/taxonomy/?role=
 *
 * Returns the client's PM-editable taxonomy (categories + nested
 * subcategories) resolved from the job. Powers the Category / Subcategory
 * dropdown on the segment-review error cards, replacing the old hardcoded
 * CATEGORY_OPTIONS constant.
 *
 * NOTE: unlike `segments-index` (which returns a raw body), this endpoint is
 * wrapped in the project's standard envelope, so the payload lives at
 * `response.data.data`.
 */

import { apiClient } from "@/lib/axios-config";
import type { SegmentIndexRole } from "./segments-index-service";

export type TaxonomyOrigin = "system" | "custom";

export interface TaxonomySubcategory {
  id: number;
  name: string;
  origin: TaxonomyOrigin;
}

export interface TaxonomyCategory {
  id: number;
  name: string;
  origin: TaxonomyOrigin;
  subcategories: TaxonomySubcategory[];
}

interface ApiEnvelope<T> {
  status: string;
  message: string;
  data: T;
}

export async function getJobTaxonomy(
  jobId: string | number,
  role: SegmentIndexRole
): Promise<TaxonomyCategory[]> {
  // axios `.data` is the envelope; `.data.data` is the taxonomy array.
  const { data: envelope } = await apiClient.get<
    ApiEnvelope<TaxonomyCategory[] | null>
  >(`/api/jobs/${jobId}/taxonomy/`, { params: { role } });

  return Array.isArray(envelope?.data) ? envelope.data : [];
}
