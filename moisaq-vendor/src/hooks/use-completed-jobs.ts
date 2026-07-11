import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  getCompletedJobs,
  type GetCompletedJobsParams,
} from "@/services/completed-jobs-service";

export function useCompletedJobs(params: GetCompletedJobsParams = {}) {
  const { page = 1, pageSize = 10, search = "", stage } = params;
  const normalizedSearch = search.trim();

  return useQuery({
    queryKey: [
      "vendors",
      "completed-jobs",
      page,
      pageSize,
      normalizedSearch,
      stage ?? "",
    ],
    queryFn: () =>
      getCompletedJobs({
        page,
        pageSize,
        search: normalizedSearch || undefined,
        stage,
      }),
    placeholderData: keepPreviousData,
    staleTime: 60 * 1000, // 1 minute
  });
}
