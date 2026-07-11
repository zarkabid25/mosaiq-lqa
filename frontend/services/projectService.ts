import { apiRequest } from './api'
import type { ProjectType } from '@/types/projects'

export type User = {
  id: number
  email: string
  first_name: string
  last_name: string
  display_name?: string
  role?: "translator" | "editor" | "manager" | "admin"
} 

export type Client = {
  id: number
  // display_name: string
  user_info: User
  industry: string
}

export type ProjectLanguage = {
  id: number
  name: string
  code: string
}

export type Project = {
  id: number
  project_name: string
  description: string | null
  user: User
  client: Client
  source_languages: ProjectLanguage[]
  target_languages: ProjectLanguage[]
  status: string
  project_type: ProjectType
  created_at: string
  updated_at: string
  created_by?: string
}

export type ClientProjectsSummary = {
  total_projects: number
  active_projects: number
  total_jobs: number
  active_jobs: number
}

export type ClientProjectsResponse = {
  client: {
    id: number
    company_name?: string
    email?: string
    created_at?: string
    updated_at?: string
  }
  projects: {
    data: Project[]
    summary?: ClientProjectsSummary
  }
  pagination?: {
    current_page: number
    page_size: number
    total_pages: number
    total_items: number
    has_next: boolean
    has_previous: boolean
    next_page: number | null
    previous_page: number | null
  }
}

export type GetClientProjectsParams = {
  search?: string
  page?: number
  page_size?: number
}



export type ProjectListApiResponse = {
  status: string;
  message: string;
  data: Project[];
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


export type ProjectStyleGuideTemplateListResponse = {
  data: {
    id: number
    name: string
    style_guide : number
  }[]
}


import { CreateProjectPayload } from "@/types/projects"

export type GetProjectsParams = {
  search?: string;
  created_by?: string;
  client_name?: string;
  created_at_from?: string; // YYYY-MM-DD format
  created_at_to?: string; // YYYY-MM-DD format
  languages?: string;
  status?: string;
  is_active?: boolean;
  project_type?: ProjectType;
  page?: number;
  page_size?: number;
  [key: string]: any;
};


export type ProjectJobListResponse = {
  status: string;
  message: string;
  data: {
    id: number;
    user: number;
    source_language: ProjectLanguage;
    target_language: ProjectLanguage;
    name: string;
    status: string;
    current_step: string;
    completed_steps: string[];
    is_fully_configured: boolean;
    project_type: ProjectType;
    created_at: string;
    updated_at: string;
  }[];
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



export async function getProjects(params?: GetProjectsParams): Promise<ProjectListApiResponse> {
  const searchParams = new URLSearchParams()

  if (params) {
    Object.entries(params)
      .filter(([_, value]) => value !== undefined && value !== null && value !== "")
      .forEach(([key, value]) => {
        searchParams.append(key, String(value))
      })
  }

  const query = searchParams.toString()
  const url = query ? `/projects/list/?${query}` : '/projects/list/'
  return apiRequest(url, 'GET');
}

export async function getProject(id: string): Promise<Project> {
  const url = `/projects/${id}/`
  return apiRequest(url, 'GET');
}



export async function createProject(projectData: CreateProjectPayload): Promise<Project> {
  return apiRequest('/projects/create/', 'POST', projectData)
}


export async function getProjectStyleGuideTemplates(projectId: string): Promise<ProjectStyleGuideTemplateListResponse> {
  return apiRequest(`/projects/${projectId}/style-guide/list/`, 'GET')
}

export async function getClientProjects(
  clientId: number,
  params?: GetClientProjectsParams
): Promise<ClientProjectsResponse> {
  const searchParams = new URLSearchParams()

  if (params?.search) searchParams.append('search', params.search)
  if (params?.page) searchParams.append('page', String(params.page))
  if (params?.page_size) searchParams.append('page_size', String(params.page_size))

  const query = searchParams.toString()
  const url = query ? `/projects/clients/${clientId}/?${query}` : `/projects/clients/${clientId}/`
  return apiRequest(url, 'GET')
}


export type GetProjectJobsParams = {
  search?: string;
  status?: string;
  is_active?: boolean;
  page?: number;
  page_size?: number;
  [key: string]: any;
};

export async function getProjectJobs(
  projectId: number,
  params?: GetProjectJobsParams
): Promise<ProjectJobListResponse> {
  let url = `/projects/${projectId}/jobs/`;
  if (params) {
    const query = Object.entries(params)
      .filter(([_, v]) => v !== undefined && v !== null && v !== "")
      .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
      .join('&');
    if (query) url += `?${query}`;
  }
  return apiRequest(url, 'GET');
}


// Delete Project API
export type DeleteProjectResponse = {
  success: boolean
  message?: string
  data?: any
}

export async function deleteProject(projectId: number): Promise<DeleteProjectResponse> {
  try {
    const res = await apiRequest(`/projects/${projectId}/delete/`, 'DELETE') as any
    return {
      success: true,
      data: res,
      message: res?.message || 'Project deleted successfully'
    }
  } catch (error: any) {
    let message = 'Failed to delete project'
    if (error && typeof error === 'object') {
      if (error.message) message = error.message
      else if (error.status) message = `API Error ${error.status}: ${error.payload?.detail || 'Unknown error'}`
    }
    return { success: false, message }
  }
}

// Update Project API
export interface UpdateProjectPayload {
  project_name?: string
  source_languages?: number[]
  target_languages?: number[]
  project_type?: ProjectType
}

export interface UpdateProjectResponse {
  success: boolean
  message: string
  data?: Project
}

export async function updateProject(projectId: number, payload: UpdateProjectPayload): Promise<UpdateProjectResponse> {
  try {
    const response = await apiRequest(`/projects/${projectId}/update/`, 'PATCH', payload)
    return {
      success: true,
      message: 'Project updated successfully',
      data: response as Project
    }
  } catch (error: any) {
    const message = error?.response?.data?.detail || 
                   error?.response?.data?.message || 
                   error?.message || 
                   'Failed to update project'
    return { success: false, message }
  }
}

// Get Project Source Languages API
export interface ProjectSourceLanguagesResponse {
  project_id: number
  source_languages: ProjectLanguage[]
}

export async function getProjectSourceLanguages(projectId: number): Promise<ProjectSourceLanguagesResponse> {
  try {
    const response = await apiRequest(`/projects/${projectId}/languages/source/`, 'GET')
    return response as ProjectSourceLanguagesResponse
  } catch (error: any) {
    throw new Error(error?.response?.data?.detail || 
                   error?.response?.data?.message || 
                   error?.message || 
                   'Failed to get project source languages')
  }
}

// Get Project Target Languages API
export interface ProjectTargetLanguagesResponse {
  project_id: number
  target_languages: ProjectLanguage[]
}

export async function getProjectTargetLanguages(projectId: number): Promise<ProjectTargetLanguagesResponse> {
  try {
    const response = await apiRequest(`/projects/${projectId}/languages/target/`, 'GET')
    return response as ProjectTargetLanguagesResponse
  } catch (error: any) {
    throw new Error(error?.response?.data?.detail || 
                   error?.response?.data?.message || 
                   error?.message || 
                   'Failed to get project target languages')
  }
}
