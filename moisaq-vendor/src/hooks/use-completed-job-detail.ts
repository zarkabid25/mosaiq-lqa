import { useInfiniteQuery } from "@tanstack/react-query";
import { getCompletedJobDetail } from "@/services/completed-jobs-service";

export function useCompletedJobDetail(jobId: string | number, pageSize = 50) {
  const normalizedJobId = String(jobId ?? "");

  return useInfiniteQuery({
    queryKey: [
      "vendors",
      "completed-job-detail",
      normalizedJobId,
      "infinite",
      pageSize,
    ],
    queryFn: ({ pageParam }) =>
      getCompletedJobDetail(normalizedJobId, {
        page: Number(pageParam),
        pageSize,
      }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.pagination.hasNext
        ? (lastPage.pagination.nextPage ?? undefined)
        : undefined,
    // Let the query run even if the id is "0" or similar – the API
    // will respond with an error which we surface in the UI.
    staleTime: 60 * 1000, // 1 minute
  });
}
