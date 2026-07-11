import { apiRequest } from './api'

export type ClientUser = {
  id: number
  email: string
  full_name?: string | null
  name?: string | null
  is_active: boolean
  date_joined?: string
  invitation_status?: string
  invitation_sent_at?: string
}

export type Client = {
  id: number
  name: string
  domain?: string
  status?: "active" | "inactive"
  created_at?: string
  updated_at?: string
  project_count?: number
  user_count?: number
  user_info?: ClientUser
}

export type CreateClientPayload = {
  name: string
}

export type UpdateClientPayload = {
  name: string
}

export type Pagination = {
  current_page: number
  page_size: number
  total_pages: number
  total_items: number
  has_next: boolean
  has_previous: boolean
  next_page: number | null
  previous_page: number | null
}

export type ClientResponse = {
  data: Client[];
  pagination?: Pagination
}

export type ClientDetailResponse = {
  data: Client;
}

export type ClientUsersListResponse = {
  count: number
  next: string | null
  previous: string | null
  results: ClientUser[]
}

export type GetClientUsersParams = {
  search?: string
  page?: number
  page_size?: number
}

export type CreateClientUserPayload = {
  email: string
  full_name?: string | null
  client?: number
}

export type UpdateClientUserPayload = Partial<{
  full_name: string | null
  is_active: boolean
}>

// Get all clients
export async function getClients(
  searchQuery?: string,
  page?: number,
  pageSize?: number,
  ordering?: string
): Promise<ClientResponse> {
  const params = new URLSearchParams()
  if (searchQuery) {
    params.append('search', searchQuery)
  }
  if (page) {
    params.append('page', page.toString())
  }
  if (pageSize) {
    params.append('page_size', pageSize.toString())
  }
  if (ordering) {
    params.append('ordering', ordering)
  }
  const queryString = params.toString()
  const url = queryString ? `/clients/list/?${queryString}` : '/clients/list/'
  return apiRequest(url, 'GET')
}

// Get single client by ID
export async function getClient(id: number): Promise<ClientDetailResponse> {
  return apiRequest(`/clients/${id}/`, 'GET')
}

// Create new client
export async function createClient(clientData: CreateClientPayload): Promise<ClientDetailResponse> {
  return apiRequest('/clients/create/', 'POST', clientData)
}

// Update client
export async function updateClient(id: number, clientData: UpdateClientPayload): Promise<ClientDetailResponse> {
  return apiRequest(`/clients/${id}/`, 'PUT', clientData)
}

// Delete client
export async function deleteClient(id: number): Promise<void> {
  return apiRequest(`/clients/${id}/`, 'DELETE')
}

// Bulk delete clients
export interface BulkDeleteClientsResponse {
  success: boolean
  message?: string
  data?: {
    deleted?: number[]
    failed?: Array<{ id: number; error: string }>
  } | any
}

export async function bulkDeleteClients(clientIds: number[]): Promise<BulkDeleteClientsResponse> {
  try {
    const res = await apiRequest('/clients/bulk-delete/', 'DELETE', { client_ids: clientIds }) as any
    return { success: true, data: res, message: res?.message || 'Clients deleted successfully' }
  } catch (error: any) {
    const message = error?.message || error?.payload?.detail || 'Failed to bulk delete clients'
    return { success: false, message }
  }
}

// Get users for a specific client
export async function getClientUsers(
  clientId: number,
  params?: GetClientUsersParams
): Promise<ClientUsersListResponse> {
  const searchParams = new URLSearchParams()

  if (params?.search) searchParams.append('search', params.search)
  if (params?.page) searchParams.append('page', String(params.page))
  if (params?.page_size) searchParams.append('page_size', String(params.page_size))

  const query = searchParams.toString()
  const url = query ? `/clients/${clientId}/users/?${query}` : `/clients/${clientId}/users/`
  return apiRequest(url, 'GET')
}

// Create a new user for a client
export async function createClientUser(clientId: number, payload: CreateClientUserPayload): Promise<any> {
  return apiRequest(`/clients/users/create/`, 'POST', payload)
}

// Update a client user (PATCH)
export async function updateClientUser(clientId: number, customerUserId: number, payload: UpdateClientUserPayload): Promise<any> {
  return apiRequest(`/clients/users/update/${customerUserId}/`, 'PUT', payload)
}

// Delete a client user
export async function deleteClientUser(clientId: number, customerUserId: number): Promise<void> {
  return apiRequest(`/clients/users/delete/${customerUserId}/`, 'DELETE')
}

// Bulk delete client users
export interface BulkDeleteClientUsersResponse {
  success: boolean
  message?: string
  data?: {
    deleted?: number[]
    failed?: Array<{ id: number; error: string }>
  } | any
}

export async function bulkDeleteClientUsers(userIds: number[]): Promise<BulkDeleteClientUsersResponse> {
  try {
    // Backend expects `customer_user_ids` per error message
    const res = await apiRequest('/clients/users/bulk-delete/', 'DELETE', { customer_user_ids: userIds }) as any
    return { success: true, data: res, message: res?.message || 'Client users deleted successfully' }
  } catch (error: any) {
    const message = error?.message || error?.payload?.detail || 'Failed to bulk delete client users'
    return { success: false, message }
  }
}

export async function resendClientUserInvitation(customerUserId: number): Promise<{ status: string; message?: string }> {
  return apiRequest('/clients/users/resend-invitation/', 'POST', { customer_user_id: customerUserId })
}

// Client User Setup Password
export type ClientUserPasswordSetupPayload = {
  token: string
  password: string
  password_confirm: string
}

export type ClientUserPasswordSetupResponse = {
  success: boolean
  message?: string
  data?: any
}

export async function setupClientUserPassword(payload: ClientUserPasswordSetupPayload): Promise<ClientUserPasswordSetupResponse> {
  try {
    const response = await apiRequest('/clients/users/set-password/', 'POST', payload) as any
    
    return {
      success: true,
      message: response?.message || 'Password setup successfully',
      data: response
    }
  } catch (error: any) {
    const message = error?.message || error?.payload?.detail || 'Failed to setup password'
    return {
      success: false,
      message
    }
  }
}
