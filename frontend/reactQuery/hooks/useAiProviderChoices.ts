import { useQuery } from '@tanstack/react-query';
import { getAiProviderChoices, AiProviderChoicesResponse } from '@/services/jobService';

export function useAiProviderChoices() {
  return useQuery<AiProviderChoicesResponse>({
    queryKey: ['aiProviderChoices'],
    queryFn: () => getAiProviderChoices(),
    staleTime: 5 * 60 * 1000, // 5 minutes
    gcTime: 10 * 60 * 1000, // 10 minutes
  });
}
