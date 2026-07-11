import { apiRequest } from './api'

export type Language = {
  id: number
  name: string
  native_name: string
  code: string
  client_code: string
  region: string
  direction: "LTR" | "RTL"
  status: string
  created_at: string
  updated_at: string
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

export type LanguageResponse = {
  data: Language[]
  pagination?: Pagination
}

export async function getLanguages(search?: string, page?: number, pageSize?: number): Promise<LanguageResponse> {
  const params = new URLSearchParams()
  if (search) {
    params.append('search', search)
  }
  if (page) {
    params.append('page', page.toString())
  }
  if (pageSize) {
    params.append('page_size', pageSize.toString())
  }
  const queryString = params.toString()
  const url = queryString ? `/languages/list/?${queryString}` : '/languages/list/'
  return apiRequest(url, 'GET')
}
