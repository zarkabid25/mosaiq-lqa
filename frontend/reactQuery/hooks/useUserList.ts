import { useQuery } from '@tanstack/react-query';
import { getUsers } from '@/services/userService';

export type UseUserListParams = {
  search?: string
  page?: number
  pageSize?: number
  ordering?: string
}

export const useUserList = (params?: UseUserListParams) => {
  const { search, page = 1, pageSize = 10, ordering } = params || {}
  return useQuery({
    queryKey: ['users', search, page, pageSize, ordering],
    queryFn: () => getUsers({ search, page, pageSize, ordering }),
    placeholderData: (previousData) => previousData,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
  });
};