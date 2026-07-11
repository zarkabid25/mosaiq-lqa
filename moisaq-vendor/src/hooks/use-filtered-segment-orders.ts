import { useQuery } from "@tanstack/react-query";
import {
  getSegmentsIndex,
  type SegmentIndexFilter,
  type SegmentIndexRole,
} from "@/services/segments-index-service";

export function useFilteredSegmentOrders(
  jobId: string | undefined,
  role: SegmentIndexRole | undefined,
  filter: SegmentIndexFilter,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ["lqa", "segments-index", "orders-only", jobId, role, filter],
    queryFn: async () => {
      const res = await getSegmentsIndex(jobId!, {
        role: role!,
        filter,
        page: 1,
        pageSize: 10000,
      });
      const count =
        filter === "all"
          ? res.counts.all
          : filter === "error"
            ? res.counts.error
            : filter === "no_error"
              ? res.counts.no_error
              : res.counts.remaining;
      return {
        orders: res.segments.map((s) => s.segmentOrder),
        count,
      };
    },
    enabled: !!jobId && !!role && enabled,
    staleTime: 30_000,
  });
}
