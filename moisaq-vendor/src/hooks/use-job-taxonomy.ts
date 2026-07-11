import { useQuery } from "@tanstack/react-query";
import {
  getJobTaxonomy,
  type TaxonomyCategory,
} from "@/services/job-taxonomy-service";
import type { SegmentIndexRole } from "@/services/segments-index-service";
import { buildCategoryOptions } from "@/lib/taxonomy-options";
import type { CategoryOptionGroup } from "@/types";

/**
 * Fetches the client's taxonomy for a job and maps it to dropdown options.
 * Taxonomy changes rarely, so a modest staleTime keeps it cheap while still
 * picking up a PM edit on the next time the segment screen opens.
 */
export function useJobTaxonomy(
  jobId: string | number | undefined,
  role: SegmentIndexRole | undefined
) {
  return useQuery<TaxonomyCategory[], Error, CategoryOptionGroup[]>({
    queryKey: ["job-taxonomy", jobId, role],
    queryFn: () => getJobTaxonomy(jobId!, role!),
    enabled: !!jobId && !!role,
    select: buildCategoryOptions,
    staleTime: 5 * 60_000,
  });
}
