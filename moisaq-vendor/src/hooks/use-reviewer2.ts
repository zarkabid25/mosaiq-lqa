import { useQuery } from "@tanstack/react-query";
import {
  getReviewer2,
  getReviewer2Segment,
} from "@/services/reviewer2-service";

export function useReviewer2(
  jobId: string | undefined,
  page: number = 1,
  pageSize: number = 200
) {
  return useQuery({
    queryKey: ["lqa", "reviewer2", jobId, page, pageSize],
    queryFn: () => getReviewer2(jobId!, page, pageSize),
    enabled: !!jobId,
  });
}

export function useReviewer2Segment(
  jobId: string | undefined,
  segmentOrder: number | undefined
) {
  return useQuery({
    queryKey: ["lqa", "reviewer2", jobId, "segment", segmentOrder],
    queryFn: () => getReviewer2Segment(jobId!, segmentOrder!),
    enabled:
      !!jobId && segmentOrder != null && !Number.isNaN(Number(segmentOrder)),
  });
}
