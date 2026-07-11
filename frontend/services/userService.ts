import { apiRequest } from './api'

import {
    UserListResponse,
} from '@/types/user.types'

export type GlobalUserCreatePayload = {
  name: string
  email: string
  role: "project_manager" | "client" | "translator" | "reviewer" | "admin" | "linguist"
}

export type GlobalUserCreateResponse = {
  id: number
  email: string
  name: string
  role: string
  is_active: boolean
  date_joined: string
}

export type PublicUsersResponse = {
  success: boolean
  data?: Record<string, string>
}

export type GetUsersParams = {
  search?: string
  page?: number
  pageSize?: number
  role?: string
  status?: string
  ordering?: string
}

export async function getUsers(params?: GetUsersParams | string): Promise<UserListResponse> {
  // Support legacy: getUsers(searchQuery)
  const searchQuery = typeof params === 'string' ? params : params?.search
  const page = typeof params === 'object' ? params?.page : undefined
  const pageSize = typeof params === 'object' ? params?.pageSize : undefined
  const role = typeof params === 'object' ? params?.role : undefined
  const status = typeof params === 'object' ? params?.status : undefined
  const ordering = typeof params === 'object' ? params?.ordering : undefined

  const urlParams = new URLSearchParams()
  if (searchQuery) urlParams.append('search', searchQuery)
  if (page) urlParams.append('page', String(page))
  if (pageSize) urlParams.append('page_size', String(pageSize))
  if (role) urlParams.append('role', role)
  if (status) urlParams.append('status', status)
  if (ordering) urlParams.append('ordering', ordering)
  const queryString = urlParams.toString()
  const url = queryString ? `/users/list/?${queryString}` : '/users/list/'
  return apiRequest(url, 'GET')
}

export async function getPublicUsers(token?: string): Promise<PublicUsersResponse> {
  return apiRequest('/users/public/', 'GET', undefined, token)
}

export async function createUserGlobal(userData: GlobalUserCreatePayload): Promise<GlobalUserCreateResponse> {
  return apiRequest('/users/create/', 'POST', userData)
}

export async function updateUser(userId: number, userData: GlobalUserCreatePayload): Promise<GlobalUserCreateResponse> {
  return apiRequest(`/users/update/${userId}/`, 'PUT', userData)
}

export async function deleteUser(userId: number): Promise<void> {
  return apiRequest(`/users/delete/${userId}/`, 'DELETE')
}

export async function resendInvitation(userId: number): Promise<{ status: string; message?: string }> {
  return apiRequest('/users/resend-invitation/', 'POST', { user_id: userId })
}

export async function updateUserStatus(userId: number, isActive: boolean): Promise<{ success: boolean; message?: string; data?: any }> {
  try {
    const res = await apiRequest(`/users/toggle-status/${userId}/`, 'POST', { is_active: isActive }) as any
    return { 
      success: true, 
      message: res?.message || 'User status toggled successfully',
      data: res?.data 
    }
  } catch (error: any) {
    const message = error?.message || error?.payload?.detail || 'Failed to update user status'
    return { success: false, message }
  }
}
