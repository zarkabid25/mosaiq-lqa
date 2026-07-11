import { useMutation, useQueryClient } from '@tanstack/react-query';
import { deleteAiProvider, DeleteAiProviderResponse } from '@/services/jobService';

export function useDeleteAiProvider() {
  const queryClient = useQueryClient();

  return useMutation<DeleteAiProviderResponse, Error, number>({
    mutationFn: (id: number) => deleteAiProvider(id),
    onSuccess: () => {
      // Invalidate the AI providers list to refetch
      queryClient.invalidateQueries({ queryKey: ['aiProviders'] });
    },
  });
}
