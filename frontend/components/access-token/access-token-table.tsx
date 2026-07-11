"use client"

import { useState } from "react"
import { Settings, Trash2 } from "lucide-react"
import { ClientDate } from "@/components/ClientDate"
import { ConfirmationModal } from "@/components/users/enhanced-users-table/confirmation-modal"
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
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { AccessToken } from "@/components/access-token/types"

interface AccessTokenTableProps {
  tokens: AccessToken[]
  onEdit: (token: AccessToken) => void
  onDelete: (tokenId: string) => void
  onToggleStatus: (tokenId: string, isActive: boolean) => void
  totalItems?: number
  currentPage?: number
  pageSize?: number
  onPaginationChange?: (page: number, pageSize: number) => void
}

const headerCellClass =
  "px-5 text-left align-middle text-[12px] font-medium uppercase tracking-[0.04em] text-[rgba(8,31,64,0.7)]"

const dataCellClass = "px-5 align-middle text-[13px] text-[#081F40]"

const actionButtonClass =
  "flex h-7 w-7 items-center justify-center rounded-lg border border-transparent text-[#344054] transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"

function RowActionButton({
  onClick,
  label,
  tooltip,
  children,
}: {
  onClick: () => void
  label: string
  tooltip: string
  children: React.ReactNode
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button type="button" onClick={onClick} aria-label={label} className={actionButtonClass}>
          {children}
        </button>
      </TooltipTrigger>
      <TooltipContent
        side="top"
        sideOffset={8}
        className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
      >
        {tooltip}
        <TooltipArrow className="fill-[#262626]" />
      </TooltipContent>
    </Tooltip>
  )
}

function StatusToggle({
  checked,
  onPressedChange,
}: {
  checked: boolean
  onPressedChange: (checked: boolean) => void
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onPressedChange(!checked)}
      className={cn(
        "relative h-4 w-[27px] rounded-full transition-colors",
        checked ? "bg-[#1FAA73]" : "bg-[#D7DEE7]"
      )}
    >
      <span
        className={cn(
          "absolute top-[2px] h-3 w-3 rounded-full bg-white shadow-[0px_1px_2px_rgba(8,31,64,0.18)] transition-all",
          checked ? "left-[13px]" : "left-[2px]"
        )}
      />
    </button>
  )
}

export function AccessTokenTable({
  tokens,
  onEdit,
  onDelete,
  onToggleStatus,
  totalItems = 0,
  currentPage = 1,
  pageSize = 10,
  onPaginationChange,
}: AccessTokenTableProps) {
  const [tokenPendingDelete, setTokenPendingDelete] = useState<AccessToken | null>(null)
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize))
  const showPagination = totalItems > 0

  return (
    <TooltipProvider delayDuration={150}>
      <div
        className="overflow-hidden rounded-xl border bg-white"
        style={{ borderColor: "rgba(28,51,84,0.06)" }}
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse">
            <colgroup>
              <col className="w-[40%]" />
              <col className="w-[24%]" />
              <col className="w-[18%]" />
              <col className="w-[18%]" />
            </colgroup>
            <thead>
              <tr
                className="bg-[#F7F8F9]"
                style={{ borderBottom: "1px solid rgba(28,51,84,0.06)", height: 44 }}
              >
                <th className={headerCellClass}>Name</th>
                <th className={headerCellClass}>Created At</th>
                <th className={headerCellClass}>Status</th>
                <th className={headerCellClass}>Action</th>
              </tr>
            </thead>
            <tbody>
              {tokens.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-14 text-center text-[13px] text-[rgba(8,31,64,0.7)]">
                    No access tokens found.
                  </td>
                </tr>
              ) : (
                tokens.map((token) => (
                  <tr
                    key={token.id}
                    className="group bg-white transition-colors duration-150 last:border-b-0"
                    style={{ borderBottom: "1px solid rgba(8,31,64,0.04)", height: 52 }}
                    onMouseEnter={(e) => {
                      (e.currentTarget as HTMLElement).style.backgroundColor = "rgba(31, 170, 115, 0.04)"
                    }}
                    onMouseLeave={(e) => {
                      (e.currentTarget as HTMLElement).style.backgroundColor = ""
                    }}
                  >
                    <td className={cn(dataCellClass, "font-medium")} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      {token.name}
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <ClientDate date={token.createdAt} format="short" />
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <StatusToggle
                        checked={token.isActive}
                        onPressedChange={(nextValue) => onToggleStatus(token.id, nextValue)}
                      />
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <div className="flex items-center gap-1">
                        <RowActionButton
                          onClick={() => onEdit(token)}
                          label={`Settings for ${token.name}`}
                          tooltip="Settings"
                        >
                          <Settings className="h-[15px] w-[15px]" strokeWidth={1.7} />
                        </RowActionButton>
                        <RowActionButton
                          onClick={() => setTokenPendingDelete(token)}
                          label={`Delete ${token.name}`}
                          tooltip="Delete"
                        >
                          <Trash2 className="h-[15px] w-[15px] text-[#EF4444]" strokeWidth={1.7} />
                        </RowActionButton>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {showPagination && onPaginationChange ? (
          <div
            className="flex items-center justify-center gap-2 px-5 py-4"
            style={{ borderTop: "1px solid rgba(28,51,84,0.06)" }}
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
                {Array.from({ length: Math.min(7, totalPages) }, (_, index) => {
                  let pageNumber: number
                  if (totalPages <= 7) {
                    pageNumber = index + 1
                  } else if (currentPage <= 4) {
                    pageNumber = index + 1
                  } else if (currentPage >= totalPages - 3) {
                    pageNumber = totalPages - 6 + index
                  } else {
                    pageNumber = currentPage - 3 + index
                  }

                  if (pageNumber < 1) {
                    return null
                  }

                  return (
                    <PaginationItem key={pageNumber}>
                      <PaginationLink
                        isActive={pageNumber === currentPage}
                        onClick={() => onPaginationChange(pageNumber, pageSize)}
                      >
                        {pageNumber}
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
        ) : null}
      </div>

      <ConfirmationModal
        isOpen={!!tokenPendingDelete}
        onClose={() => setTokenPendingDelete(null)}
        onConfirm={() => {
          if (!tokenPendingDelete) {
            return
          }

          onDelete(tokenPendingDelete.id)
          setTokenPendingDelete(null)
        }}
        title="Delete access token"
        message={`This will permanently revoke ${tokenPendingDelete ? tokenPendingDelete.name : "this token"}. Applications using it will lose access.`}
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
      />
    </TooltipProvider>
  )
}
