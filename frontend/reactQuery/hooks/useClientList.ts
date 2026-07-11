import { useQuery } from '@tanstack/react-query';
import { getClients } from '@/services/clientService';

export type UseClientListParams = {
  search?: string
  page?: number
  pageSize?: number
  ordering?: string
}

export const useClientList = (params?: UseClientListParams) => {
  const { search, page = 1, pageSize = 10, ordering } = params || {}
  return useQuery({
    queryKey: ['clients', search, page, pageSize, ordering],
    queryFn: () => getClients(search, page, pageSize, ordering),
    placeholderData: (previousData) => previousData,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
  });
};

