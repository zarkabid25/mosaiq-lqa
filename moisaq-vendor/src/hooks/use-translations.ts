import { useQuery } from "@tanstack/react-query";
import {
  getTranslationSegment,
  getTranslations,
} from "@/services/translations-service";

export function useTranslations(
  jobId: string | undefined,
  page: number = 1,
  pageSize: number = 200
) {
  return useQuery({
    queryKey: ["lqa", "translations", jobId, page, pageSize],
    queryFn: () => getTranslations(jobId!, page, pageSize),
    enabled: !!jobId,
  });
}

export function useTranslationSegment(
  jobId: string | undefined,
  segmentOrder: number | undefined
) {
  return useQuery({
    queryKey: ["lqa", "translations", jobId, "segment", segmentOrder],
    queryFn: () => getTranslationSegment(jobId!, segmentOrder!),
    enabled:
      !!jobId && segmentOrder != null && !Number.isNaN(Number(segmentOrder)),
  });
}
