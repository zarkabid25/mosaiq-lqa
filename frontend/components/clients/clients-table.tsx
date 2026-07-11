"use client"

import { useState } from "react"
import { Skeleton } from "@/components/ui/skeleton"
import { Button } from "@/components/ui/button"
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { Trash2 } from "lucide-react"
import Link from "next/link"
import { ClientDate } from "@/components/ClientDate"
import { ConfirmationModal } from '@/components/clients/confirmation-modal'
import { Client, bulkDeleteClients } from '@/services/clientService'
import { clientToast } from '@/lib/client-toast'
import {
  Pagination,
  PaginationContent,
  PaginationFirst,
  PaginationItem,
  PaginationLast,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from '@/components/ui/pagination'

const EditIcon = (props: React.SVGProps<SVGSVGElement>) => (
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
)

interface ClientsTableProps {
  clients: Client[]
  onEdit: (client: Client) => void
  onDelete: (client: Client) => void
  isLoading?: boolean
  onBulkDeleted?: () => void
  totalItems?: number
  currentPage?: number
  pageSize?: number
  onPaginationChange?: (page: number, pageSize: number) => void
  hideCheckboxes?: boolean
}

export function ClientsTable({
  clients,
  onEdit,
  onDelete,
  isLoading = false,
  onBulkDeleted,
  totalItems = 0,
  currentPage = 1,
  pageSize = 10,
  onPaginationChange,
  hideCheckboxes = false,
}: ClientsTableProps) {
  const [rowSelection, setRowSelection] = useState<Record<number, boolean>>({})
  const [bulkDeleteModalOpen, setBulkDeleteModalOpen] = useState(false)

  const selectedRows = Object.values(rowSelection).filter(Boolean).length
  const hasSelectedRows = selectedRows > 0
  const selectable = !hideCheckboxes

  const handleBulkDelete = () => setBulkDeleteModalOpen(true)

  const handleBulkDeleteConfirm = async () => {
    try {
      const selectedClientIds = Object.keys(rowSelection)
        .filter((index) => rowSelection[parseInt(index)])
        .map((index) => clients[parseInt(index)].id)

      if (selectedClientIds.length === 0) {
        setBulkDeleteModalOpen(false)
        return
      }

      const res = await bulkDeleteClients(selectedClientIds)
      if (res.success) {
        clientToast.deleted()
        if (onBulkDeleted) await onBulkDeleted()
      } else {
        clientToast.error(res.message || 'Could not delete selected clients')
      }
    } catch (e: unknown) {
      clientToast.error((e as Error)?.message || 'Could not delete selected clients')
    } finally {
      setRowSelection({})
      setBulkDeleteModalOpen(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize))
  const showPagination = totalItems > 0

  if (isLoading) {
    return (
      <div
        className="mx-5 my-5 bg-white overflow-hidden"
        style={{
          border: '1px solid rgba(28, 51, 84, 0.06)',
          borderRadius: 12,
          boxShadow: '0 1px 2px rgba(8, 31, 64, 0.02)',
        }}
      >
        <div className="overflow-x-auto">
          <table className="w-full" style={{ borderCollapse: 'collapse' }}>
            <thead>
              <tr>
                {selectable && (
                  <th className="w-12 px-5" style={{ paddingTop: 12, paddingBottom: 12 }} />
                )}
                <th className="px-5 py-3 text-left">
                  <Skeleton className="h-4 w-20" />
                </th>
                <th className="px-5 py-3 text-left">
                  <Skeleton className="h-4 w-16" />
                </th>
                <th className="px-5 py-3 text-left">
                  <Skeleton className="h-4 w-16" />
                </th>
                <th className="px-5 py-3 text-left">
                  <Skeleton className="h-4 w-24" />
                </th>
                <th className="px-5 py-3 text-left">
                  <Skeleton className="h-4 w-16" />
                </th>
              </tr>
            </thead>
            <tbody>
              {[...Array(Math.min(pageSize, 8))].map((_, index) => (
                <tr
                  key={`skeleton-${index}`}
                  style={{ borderBottom: '1px solid rgba(8,31,64,0.04)', height: 52 }}
                >
                  {selectable && (
                    <td className="w-12 px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <Skeleton className="h-4 w-4 rounded" />
                    </td>
                  )}
                  <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                    <Skeleton className="h-4 w-32" />
                  </td>
                  <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                    <Skeleton className="h-4 w-8" />
                  </td>
                  <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                    <Skeleton className="h-4 w-8" />
                  </td>
                  <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                    <Skeleton className="h-4 w-24" />
                  </td>
                  <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                    <Skeleton className="h-8 w-16" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    )
  }

  return (
    <TooltipProvider>
      <>
        {selectable && hasSelectedRows && (
          <div
            className="flex items-center justify-between px-5 py-3 bg-[#F7F8F9]"
            style={{ borderBottom: '1px solid rgba(8,31,64,0.06)' }}
          >
            <span className="text-[13px] text-[rgba(8,31,64,0.6)]">
              {selectedRows} item{selectedRows > 1 ? 's' : ''} selected
            </span>
            <button
              onClick={handleBulkDelete}
              className="flex items-center gap-2 text-red-600 text-[13px] px-3 py-1.5 rounded-md border border-red-200 bg-red-50 hover:bg-red-100 transition-colors"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete Selected
            </button>
          </div>
        )}

        <div
          className="mx-5 my-5 bg-white overflow-hidden"
          style={{
            border: '1px solid rgba(28, 51, 84, 0.06)',
            borderRadius: 12,
            boxShadow: '0 1px 2px rgba(8, 31, 64, 0.02)',
          }}
        >
          <div className="overflow-x-auto">
            <table className="w-full" style={{ borderCollapse: 'collapse' }}>
              <thead>
                <tr
                  className="bg-[#F7F8F9]"
                  style={{
                    borderBottom: '1px solid rgba(28,51,84,0.06)',
                    height: 44,
                  }}
                >
                  {selectable && (
                    <th className="w-12 px-5" style={{ paddingTop: 12, paddingBottom: 12 }}>
                      <div
                        className={`w-[18px] h-[18px] rounded border cursor-pointer flex items-center justify-center transition-colors ${
                          selectedRows === clients.length && clients.length > 0
                            ? 'bg-[#1FAA73] border-[#1FAA73]'
                            : 'bg-white border-[rgba(8,31,64,0.2)] hover:border-[#1FAA73]'
                        }`}
                        onClick={() => {
                          if (selectedRows === clients.length && clients.length > 0) {
                            setRowSelection({})
                          } else {
                            const next: Record<number, boolean> = {}
                            clients.forEach((_, i) => { next[i] = true })
                            setRowSelection(next)
                          }
                        }}
                      >
                        {selectedRows === clients.length && clients.length > 0 && (
                          <svg className="w-2.5 h-2.5 text-white" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                          </svg>
                        )}
                      </div>
                    </th>
                  )}
                  <th
                    className="px-5 text-left"
                    style={{
                      paddingTop: 12,
                      paddingBottom: 12,
                      fontFamily: 'Inter, sans-serif',
                      fontWeight: 500,
                      fontSize: 12,
                      lineHeight: 1.21,
                      letterSpacing: '0.04em',
                      textTransform: 'uppercase',
                      color: 'rgba(8, 31, 64, 0.7)',
                    }}
                  >
                    CLIENTS
                  </th>
                  <th
                    className="px-5 text-left"
                    style={{
                      paddingTop: 12,
                      paddingBottom: 12,
                      fontFamily: 'Inter, sans-serif',
                      fontWeight: 500,
                      fontSize: 12,
                      lineHeight: 1.21,
                      letterSpacing: '0.04em',
                      textTransform: 'uppercase',
                      color: 'rgba(8, 31, 64, 0.7)',
                    }}
                  >
                    PROJECTS
                  </th>
                  <th
                    className="px-5 text-left"
                    style={{
                      paddingTop: 12,
                      paddingBottom: 12,
                      fontFamily: 'Inter, sans-serif',
                      fontWeight: 500,
                      fontSize: 12,
                      lineHeight: 1.21,
                      letterSpacing: '0.04em',
                      textTransform: 'uppercase',
                      color: 'rgba(8, 31, 64, 0.7)',
                    }}
                  >
                    USERS
                  </th>
                  <th
                    className="px-5 text-left"
                    style={{
                      paddingTop: 12,
                      paddingBottom: 12,
                      fontFamily: 'Inter, sans-serif',
                      fontWeight: 500,
                      fontSize: 12,
                      lineHeight: 1.21,
                      letterSpacing: '0.04em',
                      textTransform: 'uppercase',
                      color: 'rgba(8, 31, 64, 0.7)',
                    }}
                  >
                    CREATED ON
                  </th>
                  <th className="w-20 px-5" style={{ paddingTop: 12, paddingBottom: 12 }} />
                </tr>
              </thead>
              <tbody>
                {clients.length === 0 ? (
                  <tr>
                    <td
                      colSpan={selectable ? 6 : 5}
                      className="px-5 py-12 text-center"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        fontSize: 13,
                        fontWeight: 400,
                        color: 'rgba(8,31,64,0.4)',
                      }}
                    >
                      No results found
                    </td>
                  </tr>
                ) : (
                  clients.map((client, index) => (
                    <tr
                      key={client.id}
                      className="group transition-colors duration-150 cursor-pointer"
                      style={{
                        borderBottom: '1px solid rgba(8,31,64,0.04)',
                        height: 52,
                        backgroundColor: rowSelection[index]
                          ? 'rgba(31, 170, 115, 0.06)'
                          : undefined,
                      }}
                      onMouseEnter={(e) => {
                        if (!rowSelection[index]) {
                          (e.currentTarget as HTMLElement).style.backgroundColor = 'rgba(31, 170, 115, 0.04)'
                        }
                      }}
                      onMouseLeave={(e) => {
                        if (!rowSelection[index]) {
                          (e.currentTarget as HTMLElement).style.backgroundColor = ''
                        }
                      }}
                    >
                      {selectable && (
                        <td className="w-12 px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                          <div
                            className={`w-[18px] h-[18px] rounded border cursor-pointer flex items-center justify-center transition-colors ${
                              rowSelection[index]
                                ? 'bg-[#1FAA73] border-[#1FAA73]'
                                : 'bg-white border-[rgba(8,31,64,0.2)] hover:border-[#1FAA73]'
                            }`}
                            onClick={() =>
                              setRowSelection((prev) => ({
                                ...prev,
                                [index]: !prev[index],
                              }))
                            }
                          >
                            {rowSelection[index] && (
                              <svg className="w-2.5 h-2.5 text-white" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                              </svg>
                            )}
                          </div>
                        </td>
                      )}
                      <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <Link
                          href={`/clients/${client.id}`}
                          className="hover:underline"
                          style={{
                            fontFamily: 'Inter, sans-serif',
                            fontSize: 13,
                            fontWeight: 500,
                            color: 'rgba(8,31,64,0.85)',
                          }}
                        >
                          {client.name}
                        </Link>
                      </td>
                      <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <span
                          style={{
                            fontFamily: 'Inter, sans-serif',
                            fontSize: 13,
                            color: 'rgba(8,31,64,0.85)',
                          }}
                        >
                          {client.project_count ?? 0}
                        </span>
                      </td>
                      <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <span
                          style={{
                            fontFamily: 'Inter, sans-serif',
                            fontSize: 13,
                            color: 'rgba(8,31,64,0.85)',
                          }}
                        >
                          {client.user_count ?? 0}
                        </span>
                      </td>
                      <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <span
                          style={{
                            fontFamily: 'Inter, sans-serif',
                            fontSize: 13,
                            color: 'rgba(8,31,64,0.85)',
                          }}
                        >
                          {client.created_at ? (
                            <ClientDate date={client.created_at} format="short" />
                          ) : (
                            'N/A'
                          )}
                        </span>
                      </td>
                      <td className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <div className="opacity-0 group-hover:opacity-100 transition-opacity duration-150 flex items-center gap-1">
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <button
                                onClick={() => onDelete(client)}
                                className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
                                style={{
                                  width: 28,
                                  height: 28,
                                  color: '#344054',
                                  background: 'transparent',
                                  border: 'none',
                                  cursor: 'pointer',
                                }}
                              >
                                <Trash2 style={{ width: 15, height: 15 }} />
                              </button>
                            </TooltipTrigger>
                            <TooltipContent
                              side="top"
                              sideOffset={8}
                              className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
                            >
                              Delete
                              <TooltipArrow className="fill-[#262626]" />
                            </TooltipContent>
                          </Tooltip>
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <button
                                onClick={() => onEdit(client)}
                                className="flex items-center justify-center rounded-lg border border-transparent transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
                                style={{
                                  width: 28,
                                  height: 28,
                                  color: '#344054',
                                  background: 'transparent',
                                  border: 'none',
                                  cursor: 'pointer',
                                }}
                              >
                                <EditIcon style={{ width: 15, height: 15 }} />
                              </button>
                            </TooltipTrigger>
                            <TooltipContent
                              side="top"
                              sideOffset={8}
                              className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
                            >
                              Edit
                              <TooltipArrow className="fill-[#262626]" />
                            </TooltipContent>
                          </Tooltip>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {showPagination && onPaginationChange && (
            <div
              className="flex items-center justify-center px-5 py-4 gap-2"
              style={{ borderTop: '1px solid rgba(28,51,84,0.06)' }}
            >
              <Pagination>
                <PaginationContent>
                  <PaginationItem>
                    <PaginationFirst
                      onClick={() => onPaginationChange(1, pageSize)}
                      disabled={currentPage === 1}
                    />
                  </PaginationItem>
                  <PaginationItem>
                    <PaginationPrevious
                      onClick={() => onPaginationChange(currentPage - 1, pageSize)}
                      disabled={currentPage === 1}
                    />
                  </PaginationItem>
                  {Array.from({ length: Math.min(7, totalPages) }, (_, i) => {
                    let pageNum: number
                    if (totalPages <= 7) {
                      pageNum = i + 1
                    } else if (currentPage <= 4) {
                      pageNum = i + 1
                    } else if (currentPage >= totalPages - 3) {
                      pageNum = totalPages - 6 + i
                    } else {
                      pageNum = currentPage - 3 + i
                    }
                    if (pageNum < 1) return null
                    return (
                      <PaginationItem key={pageNum}>
                        <PaginationLink
                          isActive={pageNum === currentPage}
                          onClick={() => onPaginationChange(pageNum, pageSize)}
                        >
                          {pageNum}
                        </PaginationLink>
                      </PaginationItem>
                    )
                  })}
                  <PaginationItem>
                    <PaginationNext
                      onClick={() => onPaginationChange(currentPage + 1, pageSize)}
                      disabled={currentPage === totalPages}
                    />
                  </PaginationItem>
                  <PaginationItem>
                    <PaginationLast
                      onClick={() => onPaginationChange(totalPages, pageSize)}
                      disabled={currentPage === totalPages}
                    />
                  </PaginationItem>
                </PaginationContent>
              </Pagination>
            </div>
          )}
        </div>

        <ConfirmationModal
          isOpen={bulkDeleteModalOpen}
          onClose={() => setBulkDeleteModalOpen(false)}
          onConfirm={handleBulkDeleteConfirm}
          title={selectedRows > 1 ? "Delete selected clients" : "Delete client"}
          message={`Are you sure you want to delete ${selectedRows} selected client${selectedRows > 1 ? 's' : ''}?`}
          subMessage="This action cannot be undone."
          confirmText="Delete"
          variant="danger"
        />
      </>
    </TooltipProvider>
  )
}
