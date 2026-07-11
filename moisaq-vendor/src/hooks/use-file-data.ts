import { useInfiniteQuery } from "@tanstack/react-query";
import { getFileData } from "@/services/file-data-service";

interface UseFileDataOptions {
  pageSize?: number;
  sourceSearch?: string;
  targetSearch?: string;
}

export function useFileData(
  jobId: string | undefined,
  enabled: boolean,
  options: UseFileDataOptions = {}
) {
  const pageSize = options.pageSize ?? 50;
  const sourceSearch = options.sourceSearch?.trim() ?? "";
  const targetSearch = options.targetSearch?.trim() ?? "";

  return useInfiniteQuery({
    queryKey: [
      "jobs",
      "file-data",
      jobId,
      pageSize,
      sourceSearch,
      targetSearch,
    ],
    queryFn: ({ pageParam }) =>
      getFileData(jobId!, {
        page: Number(pageParam),
        pageSize,
        sourceSearch: sourceSearch || undefined,
        targetSearch: targetSearch || undefined,
      }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.pagination.hasNext
        ? (lastPage.pagination.nextPage ?? lastPage.pagination.currentPage + 1)
        : undefined,
    enabled: !!jobId && enabled,
  });
}
