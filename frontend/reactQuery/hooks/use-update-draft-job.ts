import { useMutation } from '@tanstack/react-query';
import { updateDraftJob, UpdateDraftJobPayload, UpdateDraftJobResponse } from '@/services/jobService';

interface UpdateDraftJobParams {
  id: number;
  payload: UpdateDraftJobPayload;
}

export function useUpdateDraftJob() {
  
  return useMutation<UpdateDraftJobResponse, unknown, UpdateDraftJobParams>({
    mutationFn: ({ id, payload }: UpdateDraftJobParams) => updateDraftJob(id, payload),
  });
}

