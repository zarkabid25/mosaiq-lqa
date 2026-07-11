import { useQuery } from '@tanstack/react-query';



import { getProjectJobs, ProjectJobListResponse, GetProjectJobsParams } from '@/services/projectService';



export const useProjectJobList = (
  projectId: number,
  params?: GetProjectJobsParams
) => {
  return useQuery({
    queryKey: ['projectJobList', projectId, params],
    queryFn: () => getProjectJobs(projectId, params),
    placeholderData: (previousData) => previousData, // replaces keepPreviousData
    staleTime: 1 * 1000, // Keep the data fresh for 1 second
    gcTime: 1 * 1000, // replaces cacheTime
    select: (response: ProjectJobListResponse) => ({
      jobs: response.data,
      pagination: response.pagination,
      status: response.status,
      message: response.message,
      meta: response.meta,
    }),
    // refetchInterval: 30 * 1000, // Refetch data every 30 seconds
  });
};