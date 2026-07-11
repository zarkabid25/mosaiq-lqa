import { useQuery } from '@tanstack/react-query';


import { getProjects  } from '@/services/projectService';

export type UseProjectListParams = {
  search?: string;
  created_by?: string;
  client_name?: string;
  created_at_from?: string; // YYYY-MM-DD format
  created_at_to?: string; // YYYY-MM-DD format
  languages?: string;
  status?: string;
  is_active?: boolean;
  page?: number;
  page_size?: number;
  [key: string]: any;
};

export type ProjectListApiResponse = {
  status: string;
  message: string;
  data: any[];
  meta?: any;
  pagination?: {
    current_page: number;
    page_size: number;
    total_pages: number;
    total_items: number;
    has_next: boolean;
    has_previous: boolean;
    next_page: number | null;
    previous_page: number | null;
  };
};

export const useProjectList = (params: UseProjectListParams = {}) => {
  const {
    search,
    created_by,
    client_name,
    created_at_from,
    created_at_to,
    languages,
    status,
    is_active,
    client,
    page = 1,
    page_size = 10,
  } = params

  return useQuery({
    queryKey: [
      'projectList',
      search ?? '',
      created_by ?? '',
      client_name ?? '',
      created_at_from ?? '',
      created_at_to ?? '',
      languages ?? '',
      status ?? '',
      is_active ?? 'all',
      client ?? '',
      page,
      page_size,
    ],
    queryFn: () => getProjects(params),
    placeholderData: (previousData) => previousData,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
    select: (response: ProjectListApiResponse & { results?: any[] }) => ({
      projects: Array.isArray(response.data) ? response.data : (response.results || []),
      pagination: response.pagination,
      status: response.status,
      message: response.message,
      meta: response.meta,
    }),
  });
};


// export const useProjectJobList = (projectId: number) => {
//   return useQuery(['projectJobList', projectId], () => getProjectJobs(projectId), {
//     keepPreviousData: true,
//     staleTime: 1 * 1000, // Keep the data fresh for 1 second
//     cacheTime: 1 * 1000, // Cache the data for 1 second
//     select: (response: ProjectJobListResponse) => ({
//       jobs: response.data,
//       pagination: response.pagination,
//       status: response.status,
//       message: response.message,
//       meta: response.meta,
//     }),
//     // refetchInterval: 30 * 1000, // Refetch data every 30 seconds
//   });
// };
