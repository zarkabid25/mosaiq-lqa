import { useMutation, useQueryClient } from '@tanstack/react-query';
import { createAiProvider, CreateAiProviderPayload, CreateAiProviderResponse } from '@/services/jobService';

export function useCreateAiProvider() {
  const queryClient = useQueryClient();

  return useMutation<CreateAiProviderResponse, Error, CreateAiProviderPayload>({
    mutationFn: (payload: CreateAiProviderPayload) => createAiProvider(payload),
    onSuccess: () => {
      // Invalidate the AI providers list to refetch
      queryClient.invalidateQueries({ queryKey: ['aiProviders'] });
    },
  });
}
