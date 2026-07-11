"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { Input } from "@/components/ui/input"
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { Filter as FilterIcon, Trash2, X, MailSearch } from "lucide-react"
import {
  Pagination,
  PaginationContent,
  PaginationFirst,
  PaginationItem,
  PaginationLast,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination"
import { ClientDate } from "@/components/ClientDate"

const EditIcon = (props: any) => {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      focusable="false"
      height="1em"
      role="presentation"
      viewBox="0 0 20 20"
      width="1em"
      {...props}
    >
      <path
        d="M11.05 3.00002L4.20835 10.2417C3.95002 10.5167 3.70002 11.0584 3.65002 11.4334L3.34169 14.1334C3.23335 15.1084 3.93335 15.775 4.90002 15.6084L7.58335 15.15C7.95835 15.0834 8.48335 14.8084 8.74168 14.525L15.5834 7.28335C16.7667 6.03335 17.3 4.60835 15.4583 2.86668C13.625 1.14168 12.2334 1.75002 11.05 3.00002Z"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M9.90833 4.20831C10.2667 6.50831 12.1333 8.26665 14.45 8.49998"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M2.5 18.3333H17.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
    </svg>
  );
};

export type ClientUsersTableUser = {
  id: number
  name: string
  email: string
  joinedAt?: string | null
  invitedAt?: string | null
  status?: string | null
}

interface ClientUsersTableProps {
  users: ClientUsersTableUser[]
  onEdit: (user: ClientUsersTableUser) => void
  onDelete: (user: ClientUsersTableUser) => void
  onResend?: (userId: number) => void
  isLoading?: boolean
  onBulkDeleted?: (userIds: number[]) => void
  /** Figma pixel-perfect styling (no filters, no bulk toolbar, simplified table) */
  figmaStyle?: boolean
  totalItems?: number
  currentPage?: number
  pageSize?: number
  onPaginationChange?: (page: number, pageSize: number) => void
  manualPagination?: boolean
  emptyMessage?: string
  hideActions?: boolean
}

const getStatusVariant = (status?: string | null): "default" | "secondary" | "destructive" | "outline" => {
  if (!status) return "secondary"
  const normalized = status.toLowerCase()

  if (normalized === "activated" || normalized === "active") {
    return "default"
  }

  if (normalized === "pending" || normalized === "invited") {
    return "outline"
  }

  if (normalized === "expired") {
    return "destructive"
  }

  return "secondary"
}

const getStatusLabel = (status?: string | null) => {
  if (!status) return "Unknown"
  return status.charAt(0).toUpperCase() + status.slice(1)
}

export function ClientUsersTable({
  users,
  onEdit,
  onDelete,
  onResend,
  isLoading = false,
  onBulkDeleted,
  figmaStyle = false,
  totalItems,
  currentPage,
  pageSize,
  onPaginationChange,
  manualPagination = false,
  emptyMessage = "No results found",
  hideActions = false,
}: ClientUsersTableProps) {
  const showSelection = !figmaStyle && !hideActions
  const [showFilters, setShowFilters] = useState(false)
  const [rowSelection, setRowSelection] = useState<Record<number, boolean>>({})
  const [localCurrentPage, setLocalCurrentPage] = useState(1)
  const localPageSize = 10

  // Filter states
  const [nameFilter, setNameFilter] = useState("")
  const [emailFilter, setEmailFilter] = useState("")

  // Filter users based on column filters
  const filteredUsers = users.filter(user => {
    const displayName = user.name || ""
    const nameMatch = !nameFilter || displayName.toLowerCase().includes(nameFilter.toLowerCase())
    const emailMatch = !emailFilter || user.email.toLowerCase().includes(emailFilter.toLowerCase())
    return nameMatch && emailMatch
  })

  const selectedRows = Object.values(rowSelection).filter(Boolean).length
  const hasSelectedRows = selectedRows > 0

  const handleBulkDelete = () => {
    if (!onBulkDeleted) return

    const selectedUserIds = Object.keys(rowSelection)
      .filter(index => rowSelection[parseInt(index)])
      .map(index => users[parseInt(index)].id as number)

    if (selectedUserIds.length === 0) return

    onBulkDeleted(selectedUserIds)
    setRowSelection({})
  }

  const clearAllFilters = () => {
    setNameFilter("")
    setEmailFilter("")
  }

  const hasActiveFilters = nameFilter !== "" || emailFilter !== ""

  // Pagination
  const resolvedPageSize = manualPagination ? (pageSize || 10) : localPageSize
  const resolvedTotalItems = manualPagination ? (totalItems ?? users.length) : filteredUsers.length
  const totalPages = Math.max(1, Math.ceil(resolvedTotalItems / resolvedPageSize))
  const requestedPage = manualPagination ? (currentPage || 1) : localCurrentPage
  const safeCurrentPage = Math.min(requestedPage, totalPages)
  const startIndex = (safeCurrentPage - 1) * resolvedPageSize
  const endIndex = startIndex + resolvedPageSize
  const paginatedUsers = manualPagination ? users : filteredUsers.slice(startIndex, endIndex)

  const goToPage = (page: number) => {
    const nextPage = Math.min(totalPages, Math.max(1, page))
    if (manualPagination) {
      onPaginationChange?.(nextPage, resolvedPageSize)
      return
    }
    setLocalCurrentPage(nextPage)
  }

  if (isLoading) {
    return (
      <div
        className="overflow-hidden rounded-xl border bg-white"
        style={{ borderColor: "rgba(28, 51, 84, 0.06)" }}
      >
        <div className="p-6">
          <div className="space-y-4">
            <div className="grid grid-cols-6 gap-4">
              {[...Array(6)].map((_, index) => (
                <Skeleton key={index} className="h-4 w-24" />
              ))}
            </div>
            {[...Array(5)].map((_, index) => (
              <div key={index} className="grid grid-cols-6 gap-4">
                <Skeleton className="h-8 w-32" />
                <Skeleton className="h-8 w-40" />
                <Skeleton className="h-8 w-28" />
                <Skeleton className="h-8 w-28" />
                <Skeleton className="h-8 w-20" />
                <Skeleton className="h-8 w-20" />
              </div>
            ))}
          </div>
        </div>
      </div>
    )
  }

  const tableWrapperClass = figmaStyle
    ? "overflow-hidden rounded-xl border"
    : "overflow-hidden rounded-xl border bg-white"
  const tableWrapperStyle = figmaStyle
    ? { borderColor: "rgba(28, 51, 84, 0.06)", fontFamily: "Inter, sans-serif" }
    : undefined

  return (
    <TooltipProvider>
      <>
        {/* Bulk Actions Toolbar - hidden in Figma style */}
        {showSelection && hasSelectedRows && (
          <div
            className="flex items-center justify-between bg-[#F7F8F9] px-5 py-3"
            style={{ borderBottom: "1px solid rgba(8,31,64,0.06)" }}
          >
            <span className="text-sm text-gray-600">
              {selectedRows} item{selectedRows > 1 ? "s" : ""} selected
            </span>
            <Button
              variant="outline"
              size="sm"
              onClick={handleBulkDelete}
              className="gap-2 bg-red-50 text-red-700 border-red-200 hover:bg-red-100 hover:text-red-800 hover:border-red-300"
            >
              <Trash2 className="h-4 w-4 text-red-500" />
              Delete Selected
            </Button>
          </div>
        )}

        <div className={tableWrapperClass} style={tableWrapperStyle}>
          {/* Active Filters - hidden in Figma style */}
          {!figmaStyle && hasActiveFilters && (
            <div className="flex flex-wrap items-center gap-2 px-4 py-2 border-b border-gray-100">
              {nameFilter && (
                <Badge variant="outline" className="px-2 py-1 flex items-center gap-1 bg-gray-50">
                  Name: {nameFilter}
                  <Button
                    variant="ghost"
                    onClick={() => setNameFilter("")}
                    className="h-4 w-4 p-0 hover:bg-transparent ml-1"
                  >
                    <X className="h-3 w-3" />
                  </Button>
                </Badge>
              )}
              {emailFilter && (
                <Badge variant="outline" className="px-2 py-1 flex items-center gap-1 bg-gray-50">
                  Email: {emailFilter}
                  <Button
                    variant="ghost"
                    onClick={() => setEmailFilter("")}
                    className="h-4 w-4 p-0 hover:bg-transparent ml-1"
                  >
                    <X className="h-3 w-3" />
                  </Button>
                </Badge>
              )}
              <Button
                variant="ghost"
                size="sm"
                onClick={clearAllFilters}
                className="text-sm text-gray-500 hover:text-gray-700"
              >
                Clear all
              </Button>
            </div>
          )}

          <div className="overflow-x-auto relative z-10">
            <table className="w-full">
              <thead className="sticky top-0 z-20">
                <tr
                  className={
                    figmaStyle
                      ? "border-b bg-[#F7F8F9]"
                      : "border-b border-gray-200 bg-gray-50"
                  }
                  style={
                    figmaStyle
                      ? { borderColor: "rgba(28, 51, 84, 0.06)", height: 44 }
                      : undefined
                  }
                >
                  {showSelection && (
                    <th className="w-[40px] px-4 py-3.5">
                      <div className="flex items-center">
                        <div className="relative">
                          <input
                            type="checkbox"
                            className="sr-only"
                            checked={selectedRows === filteredUsers.length && filteredUsers.length > 0}
                            onChange={(e) => {
                              if (e.target.checked) {
                                const newSelection: Record<number, boolean> = {}
                                filteredUsers.forEach((_, index) => {
                                  newSelection[index] = true
                                })
                                setRowSelection(newSelection)
                              } else {
                                setRowSelection({})
                              }
                            }}
                          />
                          <div
                            className={`
                              w-5 h-5 rounded-md border-2 transition-all duration-200 ease-in-out cursor-pointer
                              ${selectedRows === filteredUsers.length && filteredUsers.length > 0
                                ? "bg-[#00ab7d] border-[#00ab7d] shadow-sm"
                                : "bg-white border-gray-300 hover:border-[#00ab7d] hover:bg-gray-50"
                              }
                            `}
                            onClick={() => {
                              const isCurrentlySelected =
                                selectedRows === filteredUsers.length && filteredUsers.length > 0
                              if (isCurrentlySelected) {
                                setRowSelection({})
                              } else {
                                const newSelection: Record<number, boolean> = {}
                                filteredUsers.forEach((_, index) => {
                                  newSelection[index] = true
                                })
                                setRowSelection(newSelection)
                              }
                            }}
                          >
                            {selectedRows === filteredUsers.length && filteredUsers.length > 0 && (
                              <svg
                                className="w-3 h-3 text-white absolute top-1 left-1 transform scale-100 transition-transform duration-200 ease-out"
                                fill="currentColor"
                                viewBox="0 0 20 20"
                              >
                                <path
                                  fillRule="evenodd"
                                  d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                                  clipRule="evenodd"
                                />
                              </svg>
                            )}
                          </div>
                        </div>
                      </div>
                    </th>
                  )}
                  <th
                    className={figmaStyle ? "px-5 text-left text-xs font-medium uppercase" : "px-5 py-3.5 text-left text-xs font-medium text-gray-700 uppercase tracking-wider"}
                    style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                  >
                    Name
                  </th>
                  <th
                    className={figmaStyle ? "px-5 text-left text-xs font-medium uppercase" : "px-5 py-3.5 text-left text-xs font-medium text-gray-700 uppercase tracking-wider"}
                    style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                  >
                    Email
                  </th>
                  <th
                    className={figmaStyle ? "px-5 text-left text-xs font-medium uppercase" : "px-5 py-3.5 text-left text-xs font-medium text-gray-700 uppercase tracking-wider"}
                    style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                  >
                    Joined at
                  </th>
                  <th
                    className={figmaStyle ? "px-5 text-left text-xs font-medium uppercase" : "px-5 py-3.5 text-left text-xs font-medium text-gray-700 uppercase tracking-wider"}
                    style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                  >
                    Invited at
                  </th>
                  <th
                    className={figmaStyle ? "px-5 text-left text-xs font-medium uppercase" : "px-5 py-3.5 text-left text-xs font-medium text-gray-700 uppercase tracking-wider"}
                    style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                  >
                    Status
                  </th>
                  {!hideActions && (
                    <th
                      className={figmaStyle ? "px-5 text-left text-xs font-medium uppercase w-[132px]" : "px-5 py-3.5 text-left text-xs font-medium text-gray-700 uppercase tracking-wider"}
                      style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                    >
                      {figmaStyle ? "" : (
                        <div className="flex items-center justify-between">
                          <span>Actions</span>
                          <Button
                            variant={showFilters ? "secondary" : "outline"}
                            size="sm"
                            onClick={() => setShowFilters(!showFilters)}
                            className="h-7 w-7 p-0 bg-white hover:bg-gray-50 transition-all duration-200"
                          >
                            <FilterIcon className="h-4 w-4 text-gray-600" />
                          </Button>
                        </div>
                      )}
                    </th>
                  )}
                </tr>

                {/* Filter Row - hidden in Figma style */}
                {!figmaStyle && showFilters && (
                  <tr className="border-b border-gray-200 bg-white">
                    {showSelection && <th className="w-[48px] px-5 py-2" />}
                    <th className="px-5 py-2">
                      <Input
                        placeholder="Filter by name..."
                        value={nameFilter}
                        onChange={(e) => setNameFilter(e.target.value)}
                        className="h-8 text-sm"
                      />
                    </th>
                    <th className="px-5 py-2">
                      <Input
                        placeholder="Filter by email..."
                        value={emailFilter}
                        onChange={(e) => setEmailFilter(e.target.value)}
                        className="h-8 text-sm"
                      />
                    </th>
                    <th className="px-5 py-2" />
                    <th className="px-5 py-2" />
                    <th className="px-5 py-2" />
                    {!hideActions && <th className="px-5 py-2" />}
                  </tr>
                )}
              </thead>
              <tbody className="bg-white divide-y divide-gray-200">
                {paginatedUsers.length === 0 ? (
                  <tr>
                    <td
                      colSpan={
                        figmaStyle
                          ? (hideActions ? 5 : 6)
                          : showSelection
                            ? (hideActions ? 6 : 7)
                            : (hideActions ? 5 : 6)
                      }
                      className="px-5 py-12 text-sm text-center"
                      style={figmaStyle ? { color: "rgba(8, 31, 64, 0.7)" } : undefined}
                    >
                      {emptyMessage}
                    </td>
                  </tr>
                ) : (
                  paginatedUsers.map((user, index) => (
                    <tr
                      key={user.id}
                      className={
                        figmaStyle
                          ? "group border-b transition-colors duration-150 cursor-default bg-white"
                          : `border-b border-gray-200 hover:bg-gray-50 ${rowSelection[index] ? "bg-gray-50" : ""
                          }`
                      }
                      style={
                        figmaStyle
                          ? { borderColor: "rgba(8, 31, 64, 0.04)", height: 52 }
                          : undefined
                      }
                      onMouseEnter={figmaStyle ? (e) => {
                        if (!rowSelection[index]) (e.currentTarget as HTMLElement).style.backgroundColor = "rgba(31, 170, 115, 0.04)"
                      } : undefined}
                      onMouseLeave={figmaStyle ? (e) => {
                        if (!rowSelection[index]) {
                          (e.currentTarget as HTMLElement).style.backgroundColor = ""
                        }
                      } : undefined}
                    >
                      {showSelection && (
                        <td className="w-[48px] px-5 py-3">
                          <div className="flex items-center">
                            <div className="relative">
                              <input
                                type="checkbox"
                                className="sr-only"
                                checked={!!rowSelection[index]}
                                onChange={(e) => {
                                  setRowSelection((prev) => ({
                                    ...prev,
                                    [index]: e.target.checked,
                                  }))
                                }}
                              />
                              <div
                                className={`
                              w-5 h-5 rounded-md border-2 transition-all duration-200 ease-in-out cursor-pointer
                              ${rowSelection[index]
                                    ? "bg-[#00ab7d] border-[#00ab7d] shadow-sm"
                                    : "bg-white border-gray-300 hover:border-[#00ab7d] hover:bg-gray-50"
                                  }
                            `}
                                onClick={() => {
                                  setRowSelection((prev) => ({
                                    ...prev,
                                    [index]: !prev[index],
                                  }))
                                }}
                              >
                                {rowSelection[index] && (
                                  <svg
                                    className="w-3 h-3 text-white absolute top-1 left-1 transform scale-100 transition-transform duration-200 ease-out"
                                    fill="currentColor"
                                    viewBox="0 0 20 20"
                                  >
                                    <path
                                      fillRule="evenodd"
                                      d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                                      clipRule="evenodd"
                                    />
                                  </svg>
                                )}
                              </div>
                            </div>
                          </div>
                        </td>
                      )}
                      <td className="px-5 py-3" style={figmaStyle ? { paddingTop: 14, paddingBottom: 14 } : undefined}>
                        <span
                          className={figmaStyle ? "text-[13px] font-medium" : "text-gray-900 text-base font-medium"}
                          style={figmaStyle ? { color: "#081F40" } : undefined}
                        >
                          {user.name}
                        </span>
                      </td>
                      <td className="px-5 py-3" style={figmaStyle ? { paddingTop: 14, paddingBottom: 14 } : undefined}>
                        <span
                          className={figmaStyle ? "text-[13px]" : "text-gray-900 text-base"}
                          style={figmaStyle ? { color: "#081F40" } : undefined}
                        >
                          {user.email}
                        </span>
                      </td>
                      <td className="px-5 py-3" style={figmaStyle ? { paddingTop: 14, paddingBottom: 14 } : undefined}>
                        {user.joinedAt ? (
                          <span className={figmaStyle ? "text-[13px]" : "text-sm text-gray-800"} style={figmaStyle ? { color: "#081F40" } : undefined}>
                            <ClientDate date={user.joinedAt} format="short" />
                          </span>
                        ) : (
                          <span className={figmaStyle ? "text-[13px]" : "text-sm text-gray-400"}>—</span>
                        )}
                      </td>
                      <td className="px-5 py-3" style={figmaStyle ? { paddingTop: 14, paddingBottom: 14 } : undefined}>
                        {user.invitedAt ? (
                          <span className={figmaStyle ? "text-[13px]" : "text-sm text-gray-800"} style={figmaStyle ? { color: "#081F40" } : undefined}>
                            <ClientDate date={user.invitedAt} format="short" />
                          </span>
                        ) : (
                          <span className={figmaStyle ? "text-[13px]" : "text-sm text-gray-400"}>—</span>
                        )}
                      </td>
                      <td className="px-5 py-3" style={figmaStyle ? { paddingTop: 14, paddingBottom: 14 } : undefined}>
                        {figmaStyle ? (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium"
                            style={
                              (user.status || "").toLowerCase() === "invited" ||
                                (user.status || "").toLowerCase() === "pending"
                                ? {
                                  background: "rgba(255, 141, 40, 0.1)",
                                  border: "1px solid rgba(255, 141, 40, 0.16)",
                                  color: "#FF7800",
                                }
                                : {
                                  background: "rgba(4, 167, 64, 0.08)",
                                  border: "1px solid rgba(4, 167, 64, 0.08)",
                                  color: "#04A740",
                                }
                            }
                          >
                            <span className="w-1.5 h-1.5 rounded-full bg-current opacity-80" />
                            {getStatusLabel(user.status)}
                          </span>
                        ) : (
                          <Badge
                            variant={getStatusVariant(user.status)}
                            className="text-xs px-2.5 py-1 rounded-full capitalize"
                          >
                            {getStatusLabel(user.status)}
                          </Badge>
                        )}
                      </td>
                      {!hideActions && (
                        <td className="px-5 py-3" style={figmaStyle ? { paddingTop: 14, paddingBottom: 14 } : undefined}>
                          <div
                            className={
                              figmaStyle
                                ? "opacity-0 group-hover:opacity-100 transition-opacity duration-150 flex items-center gap-1"
                                : "flex items-center gap-1"
                            }
                          >
                            {onResend && (
                              <Tooltip>
                                <TooltipTrigger asChild>
                                  {figmaStyle ? (
                                    <button
                                      onClick={() => onResend(user.id as number)}
                                      className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
                                      style={{
                                        width: 28,
                                        height: 28,
                                        color: "#344054",
                                        background: "transparent",
                                        border: "none",
                                        cursor: "pointer",
                                      }}
                                    >
                                      <MailSearch style={{ width: 15, height: 15 }} />
                                    </button>
                                  ) : (
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => onResend(user.id as number)}
                                      className="h-8 w-8 p-0 hover:bg-gray-100 flex items-center justify-center"
                                    >
                                      <MailSearch className="h-4 w-4 text-gray-600" />
                                    </Button>
                                  )}
                                </TooltipTrigger>
                                <TooltipContent
                                  side="top"
                                  sideOffset={8}
                                  className={
                                    figmaStyle
                                      ? "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
                                      : "rounded-lg bg-white text-gray-900 border border-gray-200 shadow-sm"
                                  }
                                >
                                  Resend Invitation
                                  {figmaStyle && <TooltipArrow className="fill-[#262626]" />}
                                </TooltipContent>
                              </Tooltip>
                            )}
                            <Tooltip>
                              <TooltipTrigger asChild>
                                {figmaStyle ? (
                                  <button
                                    onClick={() => onEdit(user)}
                                    className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
                                    style={{
                                      width: 28,
                                      height: 28,
                                      color: "#344054",
                                      background: "transparent",
                                      border: "none",
                                      cursor: "pointer",
                                    }}
                                  >
                                    <EditIcon style={{ width: 15, height: 15 }} />
                                  </button>
                                ) : (
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => onEdit(user)}
                                    className="h-8 w-8 p-0 hover:bg-gray-100 flex items-center justify-center"
                                  >
                                    <EditIcon className="h-4 w-4 text-gray-500" />
                                  </Button>
                                )}
                              </TooltipTrigger>
                              <TooltipContent
                                side="top"
                                sideOffset={8}
                                className={
                                  figmaStyle
                                    ? "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
                                    : "rounded-lg"
                                }
                              >
                                Edit
                                {figmaStyle && <TooltipArrow className="fill-[#262626]" />}
                              </TooltipContent>
                            </Tooltip>
                            <Tooltip>
                              <TooltipTrigger asChild>
                                {figmaStyle ? (
                                  <button
                                    onClick={() => onDelete(user)}
                                    className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
                                    style={{
                                      width: 28,
                                      height: 28,
                                      color: "#344054",
                                      background: "transparent",
                                      border: "none",
                                      cursor: "pointer",
                                    }}
                                  >
                                    <Trash2 style={{ width: 15, height: 15 }} />
                                  </button>
                                ) : (
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    onClick={() => onDelete(user)}
                                    className="h-8 w-8 p-0 hover:bg-red-50 hover:text-red-600 flex items-center justify-center"
                                  >
                                    <Trash2 className="h-4 w-4 text-red-500" />
                                  </Button>
                                )}
                              </TooltipTrigger>
                              <TooltipContent
                                side="top"
                                sideOffset={8}
                                className={
                                  figmaStyle
                                    ? "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
                                    : "bg-red-400 text-white rounded-lg"
                                }
                              >
                                Delete
                                {figmaStyle && <TooltipArrow className="fill-[#262626]" />}
                              </TooltipContent>
                            </Tooltip>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Pagination Controls */}
        {figmaStyle ? (
          <div
            className="flex items-center justify-center px-5 py-4 gap-2"
            style={{ borderTop: "1px solid rgba(28,51,84,0.06)" }}
          >
            <Pagination>
              <PaginationContent>
                <PaginationItem>
                  <PaginationFirst
                    onClick={() => goToPage(1)}
                    disabled={safeCurrentPage === 1}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationPrevious
                    onClick={() => goToPage(safeCurrentPage - 1)}
                    disabled={safeCurrentPage === 1}
                  />
                </PaginationItem>
                {Array.from({ length: Math.min(7, totalPages) }, (_, i) => {
                  let pageNum: number
                  if (totalPages <= 7) {
                    pageNum = i + 1
                  } else if (safeCurrentPage <= 4) {
                    pageNum = i + 1
                  } else if (safeCurrentPage >= totalPages - 3) {
                    pageNum = totalPages - 6 + i
                  } else {
                    pageNum = safeCurrentPage - 3 + i
                  }
                  if (pageNum < 1) return null
                  return (
                    <PaginationItem key={pageNum}>
                      <PaginationLink
                        isActive={pageNum === safeCurrentPage}
                        onClick={() => goToPage(pageNum)}
                      >
                        {pageNum}
                      </PaginationLink>
                    </PaginationItem>
                  )
                })}
                <PaginationItem>
                  <PaginationNext
                    onClick={() => goToPage(safeCurrentPage + 1)}
                    disabled={safeCurrentPage === totalPages}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationLast
                    onClick={() => goToPage(totalPages)}
                    disabled={safeCurrentPage === totalPages}
                  />
                </PaginationItem>
              </PaginationContent>
            </Pagination>
          </div>
        ) : (
          <div
            className="flex items-center justify-center gap-2 px-5 py-4"
            style={{ borderTop: "1px solid rgba(28,51,84,0.06)" }}
          >
            <Pagination>
              <PaginationContent>
                <PaginationItem>
                  <PaginationFirst
                    onClick={() => goToPage(1)}
                    disabled={safeCurrentPage === 1}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationPrevious
                    onClick={() => goToPage(safeCurrentPage - 1)}
                    disabled={safeCurrentPage === 1}
                  />
                </PaginationItem>
                {Array.from({ length: Math.min(7, totalPages) }, (_, i) => {
                  let pageNum: number
                  if (totalPages <= 7) {
                    pageNum = i + 1
                  } else if (safeCurrentPage <= 4) {
                    pageNum = i + 1
                  } else if (safeCurrentPage >= totalPages - 3) {
                    pageNum = totalPages - 6 + i
                  } else {
                    pageNum = safeCurrentPage - 3 + i
                  }

                  if (pageNum < 1) return null

                  return (
                    <PaginationItem key={pageNum}>
                      <PaginationLink
                        isActive={pageNum === safeCurrentPage}
                        onClick={() => goToPage(pageNum)}
                      >
                        {pageNum}
                      </PaginationLink>
                    </PaginationItem>
                  )
                })}
                <PaginationItem>
                  <PaginationNext
                    onClick={() => goToPage(safeCurrentPage + 1)}
                    disabled={safeCurrentPage === totalPages}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationLast
                    onClick={() => goToPage(totalPages)}
                    disabled={safeCurrentPage === totalPages}
                  />
                </PaginationItem>
              </PaginationContent>
            </Pagination>
          </div>
        )}
      </>
    </TooltipProvider>
  )
}
