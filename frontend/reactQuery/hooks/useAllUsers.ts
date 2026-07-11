"use client"

import { useInfiniteQuery } from "@tanstack/react-query"
import { getUsers } from "@/services/userService"
import type { User } from "@/types/user.types"

export const allUsersQueryKey = ["users", "all"] as const

export function useAllUsers(options?: {
  enabled?: boolean
  pageSize?: number
  search?: string
  role?: string
  status?: string
}) {
  const pageSize = options?.pageSize ?? 20

  return useInfiniteQuery({
    queryKey: [
      ...allUsersQueryKey,
      {
        pageSize,
        search: options?.search ?? "",
        role: options?.role ?? "",
        status: options?.status ?? "",
      },
    ],
    initialPageParam: 1,
    queryFn: async ({ pageParam }) => {
      return getUsers({
        page: Number(pageParam),
        pageSize,
        search: options?.search,
        role: options?.role,
        status: options?.status,
      })
    },
    getNextPageParam: (lastPage) => {
      const pagination = lastPage?.pagination
      return pagination?.has_next ? pagination.next_page : undefined
    },
    enabled: options?.enabled ?? true,
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
    select: (data) =>
      data.pages.flatMap((page) => (Array.isArray(page?.data) ? page.data : [])) as User[],
  })
}
