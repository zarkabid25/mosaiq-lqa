import { useMutation } from '@tanstack/react-query';
import { createDraftJob, CreateDraftJobPayload, CreateDraftJobResponse } from '@/services/jobService';

export function useCreateDraftJob() {
  
  return useMutation<CreateDraftJobResponse, unknown, CreateDraftJobPayload>({
    mutationFn: (payload: CreateDraftJobPayload) => createDraftJob(payload),
  });
}

