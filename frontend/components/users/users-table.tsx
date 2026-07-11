"use client"

import { useMemo, useState } from "react"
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
import { Skeleton } from "@/components/ui/skeleton"
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { User } from "@/types/user.types"
import Image from "next/image"
import { Pencil, Trash2 } from "lucide-react"

interface UsersTableProps {
  users: User[]
  onEdit: (user: User) => void
  onDelete: (userId: number) => void
  onResendInvite?: (userId: number) => Promise<void> | void
  onToggleStatus?: (userId: number, isActive: boolean) => Promise<void> | void
  isLoading?: boolean
  isManager?: boolean
  totalItems?: number
  currentPage?: number
  pageSize?: number
  onPaginationChange?: (page: number, pageSize: number) => void
}

type UserState = "active" | "invited" | "inactive"

const getDisplayName = (user: User) => {
  const firstName = user.first_name?.trim() || ""
  const lastName = user.last_name?.trim() || ""
  const fullName = `${firstName} ${lastName}`.trim()

  return user.display_name || fullName || user.full_name || "Unknown user"
}

const getJoinedAt = (user: User) => user.date_joined || ("date_joined" in user.profile ? user.profile.date_joined : null)

const getInvitedAt = (user: User) => user.invited_at || user.invitation_sent_at || null

const getUserState = (user: User): UserState => {
  const normalizedStatus = String(user.status || "").toLowerCase()
  const normalizedInvitationStatus = String(user.invitation_status || "").toLowerCase()

  if (normalizedStatus === "active") return "active"
  if (normalizedStatus === "inactive") return "inactive"
  if (normalizedStatus === "invited" || normalizedStatus === "pending") return "invited"
  if (normalizedInvitationStatus === "invited" || normalizedInvitationStatus === "pending") return "invited"
  return "inactive"
}

const getStatusBadgeClass = (state: UserState) => {
  if (state === "active") {
    return "border-[rgba(4,167,64,0.08)] bg-[rgba(4,167,64,0.08)] text-[#04A740]"
  }

  if (state === "invited") {
    return "border-[rgba(255,141,40,0.16)] bg-[rgba(255,141,40,0.10)] text-[#FF7800]"
  }

  return "border-[rgba(8,31,64,0.08)] bg-[#F4F5F6] text-[rgba(8,31,64,0.7)]"
}

const getStatusLabel = (state: UserState) => {
  if (state === "active") return "Active"
  if (state === "invited") return "Invited"
  return "Inactive"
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
  disabled,
}: {
  checked: boolean
  onPressedChange: (checked: boolean) => void
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onPressedChange(!checked)}
      className={cn(
        "relative h-4 w-[27px] rounded-full transition-colors",
        checked ? "bg-[#1FAA73]" : "bg-[#D7DEE7]",
        disabled && "cursor-not-allowed opacity-60"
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

function LoadingRows({ pageSize = 10 }: { pageSize?: number }) {
  return (
    <>
      {Array.from({ length: pageSize }).map((_, index) => (
        <tr
          key={`users-loading-${index}`}
          className="last:border-b-0"
          style={{ borderBottom: "1px solid rgba(8,31,64,0.04)", height: 52 }}
        >
          <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
            <Skeleton className="h-4 w-32 rounded-md" />
          </td>
          <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
            <Skeleton className="h-4 w-44 rounded-md" />
          </td>
          <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
            <Skeleton className="h-4 w-24 rounded-md" />
          </td>
          <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
            <Skeleton className="h-4 w-24 rounded-md" />
          </td>
          <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
            <Skeleton className="h-[22px] w-20 rounded-full" />
          </td>
          <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
            <div className="flex justify-center gap-2">
              <Skeleton className="h-[30px] w-[30px] rounded-[8px]" />
              <Skeleton className="h-[30px] w-[30px] rounded-[8px]" />
              <Skeleton className="h-[30px] w-[30px] rounded-[8px]" />
            </div>
          </td>
        </tr>
      ))}
    </>
  )
}

export function UsersTable({
  users,
  onEdit,
  onDelete,
  onResendInvite,
  onToggleStatus,
  isLoading = false,
  isManager = false,
  totalItems = 0,
  currentPage = 1,
  pageSize = 10,
  onPaginationChange,
}: UsersTableProps) {
  const [userPendingDelete, setUserPendingDelete] = useState<User | null>(null)
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize))
  const showPagination = totalItems > 0

  const rows = useMemo(
    () =>
      users.map((user) => {
        const state = getUserState(user)
        return {
          user,
          state,
          isActive: state === "active",
          displayName: getDisplayName(user),
          joinedAt: getJoinedAt(user),
          invitedAt: getInvitedAt(user),
        }
      }),
    [users]
  )

  return (
    <TooltipProvider delayDuration={150}>
      <div
        className="overflow-hidden rounded-xl border bg-white"
        style={{ borderColor: "rgba(28,51,84,0.06)" }}
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] border-collapse">
            <colgroup>
              <col className="w-[28%]" />
              <col className="w-[336px]" />
              <col className="w-[16%]" />
              <col className="w-[16%]" />
              <col className="w-[160px]" />
              <col className="w-[174px]" />
            </colgroup>
            <thead>
              <tr
                className="bg-[#F7F8F9]"
                style={{ borderBottom: "1px solid rgba(28,51,84,0.06)", height: 44 }}
              >
                <th className={headerCellClass}>Name</th>
                <th className={headerCellClass}>Email</th>
                <th className={headerCellClass}>Joined at</th>
                <th className={headerCellClass}>Invited at</th>
                <th className={headerCellClass}>Status</th>
                <th className={headerCellClass}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <LoadingRows pageSize={pageSize} />
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-14 text-center text-[13px] text-[rgba(8,31,64,0.7)]">
                    No users found.
                  </td>
                </tr>
              ) : (
                rows.map(({ user, state, isActive, displayName, joinedAt, invitedAt }) => (
                  <tr
                    key={user.id}
                    className="group bg-white transition-colors duration-150 last:border-b-0"
                    style={{ borderBottom: "1px solid rgba(8,31,64,0.04)", height: 52 }}
                    onMouseEnter={(e) => {
                      (e.currentTarget as HTMLElement).style.backgroundColor = "rgba(31, 170, 115, 0.04)"
                    }}
                    onMouseLeave={(e) => {
                      (e.currentTarget as HTMLElement).style.backgroundColor = ""
                    }}
                  >
                    <td className={cn(dataCellClass, "font-medium")} style={{ paddingTop: 14, paddingBottom: 14 }}>{displayName}</td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>{user.email}</td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      {joinedAt ? <ClientDate date={joinedAt} format="short" /> : "—"}
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      {invitedAt ? <ClientDate date={invitedAt} format="short" /> : "—"}
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[12px] font-medium",
                          getStatusBadgeClass(state)
                        )}
                      >
                        <span className="h-[6px] w-[6px] rounded-full bg-current" />
                        {getStatusLabel(state)}
                      </span>
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <div className="flex items-center gap-1 opacity-0 transition-opacity duration-150 group-hover:opacity-100">
                        {!isManager && onToggleStatus && state !== "invited" ? (
                          <div className="flex h-7 w-10 items-center justify-center rounded-lg">
                            <StatusToggle checked={isActive} onPressedChange={(nextValue) => onToggleStatus(user.id, nextValue)} />
                          </div>
                        ) : null}
                        {onResendInvite ? (
                          <RowActionButton onClick={() => onResendInvite(user.id)} label={`Resend invite to ${displayName}`} tooltip="Resend invite">
                            <Image src="/invitation-icon.svg" alt="" width={18} height={18} aria-hidden="true" className="h-[18px] w-[18px]" />
                          </RowActionButton>
                        ) : null}
                        {!isManager ? (
                          <RowActionButton onClick={() => setUserPendingDelete(user)} label={`Delete ${displayName}`} tooltip="Delete">
                            <Trash2 className="h-[15px] w-[15px] text-[#EF4444]" strokeWidth={1.7} />
                          </RowActionButton>
                        ) : null}
                        <RowActionButton onClick={() => onEdit(user)} label={`Edit ${displayName}`} tooltip="Edit">
                          <Pencil className="h-[15px] w-[15px]" strokeWidth={1.7} />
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
        isOpen={!!userPendingDelete}
        onClose={() => setUserPendingDelete(null)}
        onConfirm={() => {
          if (!userPendingDelete) {
            return
          }

          onDelete(userPendingDelete.id)
          setUserPendingDelete(null)
        }}
        title="Delete user"
        message={`This will permanently remove ${userPendingDelete ? getDisplayName(userPendingDelete) : "this user"} from the workspace.`}
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
      />
    </TooltipProvider>
  )
}
