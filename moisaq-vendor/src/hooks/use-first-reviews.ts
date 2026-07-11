import { useQuery } from "@tanstack/react-query";
import {
  getFirstReviewSegment,
  getFirstReviews,
} from "@/services/first-reviews-service";

export function useFirstReviews(
  jobId: string | undefined,
  page: number = 1,
  pageSize: number = 200
) {
  return useQuery({
    queryKey: ["lqa", "first-reviews", jobId, page, pageSize],
    queryFn: () => getFirstReviews(jobId!, page, pageSize),
    enabled: !!jobId,
  });
}

export function useFirstReviewSegment(
  jobId: string | undefined,
  segmentOrder: number | undefined
) {
  return useQuery({
    queryKey: ["lqa", "first-reviews", jobId, "segment", segmentOrder],
    queryFn: () => getFirstReviewSegment(jobId!, segmentOrder!),
    enabled:
      !!jobId && segmentOrder != null && !Number.isNaN(Number(segmentOrder)),
  });
}
