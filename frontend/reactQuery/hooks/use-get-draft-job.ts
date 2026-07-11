import { useQuery } from '@tanstack/react-query';
import { getDraftJob, GetDraftJobResponse } from '@/services/jobService';

export function useGetDraftJob(id: number) {
  return useQuery<GetDraftJobResponse>({
    queryKey: ['draftJob', id],
    queryFn: () => getDraftJob(id),
    enabled: !!id, // Only run query if id is provided
    staleTime: 0, // Always consider data stale - fetch fresh data every time
    gcTime: 0, // Don't cache - always fetch fresh data
    refetchOnMount: true, // Always refetch when component mounts
    refetchOnWindowFocus: false, // Don't refetch on window focus (only on mount/navigation)
  });
}

