import { useQuery } from "@tanstack/react-query";
import {
  getArbitrator,
  getArbitratorSegment,
} from "@/services/arbitrator-service";

export function useArbitrator(
  jobId: string | undefined,
  page: number = 1,
  pageSize: number = 200
) {
  return useQuery({
    queryKey: ["lqa", "arbitrator", jobId, page, pageSize],
    queryFn: () => getArbitrator(jobId!, page, pageSize),
    enabled: !!jobId,
  });
}

export function useArbitratorSegment(
  jobId: string | undefined,
  segmentOrder: number | undefined
) {
  return useQuery({
    queryKey: ["lqa", "arbitrator", jobId, "segment", segmentOrder],
    queryFn: () => getArbitratorSegment(jobId!, segmentOrder!),
    enabled:
      !!jobId && segmentOrder != null && !Number.isNaN(Number(segmentOrder)),
  });
}
