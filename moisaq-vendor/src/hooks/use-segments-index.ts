import { useInfiniteQuery } from "@tanstack/react-query";
import {
  getSegmentsIndex,
  type SegmentIndexFilter,
  type SegmentIndexRole,
} from "@/services/segments-index-service";

export function useSegmentsIndex(
  jobId: string | undefined,
  role: SegmentIndexRole | undefined,
  filter: SegmentIndexFilter,
  search: string,
  enabled: boolean
) {
  return useInfiniteQuery({
    queryKey: ["lqa", "segments-index", jobId, role, filter, search],
    queryFn: ({ pageParam }) =>
      getSegmentsIndex(jobId!, {
        role: role!,
        filter,
        search: search.trim() || undefined,
        page: Number(pageParam),
        pageSize: 30,
      }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.pagination.has_next
        ? (lastPage.pagination.next_page ?? lastPage.pagination.page + 1)
        : undefined,
    enabled: !!jobId && !!role && enabled,
  });
}
