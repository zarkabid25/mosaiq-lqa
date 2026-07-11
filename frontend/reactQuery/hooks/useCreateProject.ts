import { useMutation } from '@tanstack/react-query';
import { createProject } from '@/services/projectService';
import type { CreateProjectPayload } from '@/types/projects';
import type { Project } from '@/services/projectService';
import {queryClient} from '@/app/providers'; // Adjust the import path as necessary

export function useCreateProject() {
  return useMutation<Project, unknown, CreateProjectPayload>({
    mutationFn: (projectData) => createProject(projectData),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['projectList'] });
    },
  });
}
