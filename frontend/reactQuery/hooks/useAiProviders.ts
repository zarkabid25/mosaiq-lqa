import { useQuery } from '@tanstack/react-query';
import { getAiProviders, AiProvidersResponse } from '@/services/jobService';

export function useAiProviders() {
  return useQuery<AiProvidersResponse>({
    queryKey: ['aiProviders'],
    queryFn: () => getAiProviders(),
    staleTime: 5 * 60 * 1000, // 5 minutes
    gcTime: 10 * 60 * 1000, // 10 minutes
  });
}
