"use client"

import { useEffect, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { UserForm } from "@/components/users/user-form"
import { UsersTable } from "@/components/users/users-table"
import UserEmptyState from "@/components/users/user-empty-state"
import { useSession } from "@/hooks/useSession"
import { useUserList } from "@/reactQuery/hooks/useUserList"
import { deleteUser, resendInvitation, updateUserStatus } from "@/services/userService"
import { User } from "@/types/user.types"
import { toast } from "@/lib/toast"

function UsersPage() {
  const [showUserForm, setShowUserForm] = useState(false)
  const [editingUser, setEditingUser] = useState<User | null>(null)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const { user } = useSession()
  const queryClient = useQueryClient()
  const { data: usersResponse, isLoading, isError } = useUserList({
    page,
    pageSize,
  })

  const users = usersResponse?.data || []
  const pagination = usersResponse?.pagination
  const totalCount = pagination?.total_items ?? users.length
  const showSkeleton = isLoading && !usersResponse
  const showEmptyState = !showSkeleton && totalCount === 0

  const handleDeleteUser = async (userId: number) => {
    try {
      await deleteUser(userId)
      toast.success("User deleted successfully")
      await queryClient.invalidateQueries({ queryKey: ["users"] })
    } catch (error) {
      toast.error("Failed to delete user")
      console.error("Error deleting user:", error)
    }
  }

  const handleToggleStatus = async (userId: number, isActive: boolean) => {
    try {
      const result = await updateUserStatus(userId, isActive)
      if (!result.success) {
        toast.error(result.message || "Failed to update user status")
        return
      }

      toast.success(isActive ? "User activated successfully" : "User deactivated successfully")
      await queryClient.invalidateQueries({ queryKey: ["users"] })
    } catch (error) {
      toast.error("Failed to update user status")
      console.error("Error updating user status:", error)
    }
  }

  const handleAddUser = () => {
    setShowUserForm(false)
    setEditingUser(null)
    queryClient.invalidateQueries({ queryKey: ["users"] })
  }

  useEffect(() => {
    const handleNewUserClick = () => {
      setEditingUser(null)
      setShowUserForm(true)
    }

    window.addEventListener("newUserClick", handleNewUserClick)
    return () => window.removeEventListener("newUserClick", handleNewUserClick)
  }, [])

  if (isError) {
    return (
      <div className="flex flex-1 items-center justify-center bg-white">
        <div className="rounded-[12px] border border-[rgba(242,61,64,0.16)] bg-[#FFF5F5] px-4 py-3 text-[13px] text-[#B42318]">
          Error loading users.
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-white">
      <main className="flex-1 overflow-auto bg-white p-6">
        {showEmptyState ? (
          <UserEmptyState
            showCreateUserButton={user?.role !== "client"}
            onCreateUser={() => setShowUserForm(true)}
          />
        ) : (
          <UsersTable
            users={users}
            onEdit={(selectedUser) => {
              setEditingUser(selectedUser)
              setShowUserForm(true)
            }}
            onDelete={handleDeleteUser}
            isLoading={showSkeleton}
            onToggleStatus={handleToggleStatus}
            isManager={user?.role === "manager"}
            totalItems={totalCount}
            currentPage={page}
            pageSize={pageSize}
            onPaginationChange={(nextPage, nextPageSize) => {
              setPage(nextPage)
              setPageSize(nextPageSize)
            }}
            onResendInvite={async (userId: number) => {
              try {
                await resendInvitation(userId)
                toast.success("Invitation resent successfully")
              } catch (error: any) {
                toast.error(error?.message || "Failed to resend email")
              }
            }}
          />
        )}
      </main>

      <UserForm
        isOpen={showUserForm}
        onClose={() => {
          setShowUserForm(false)
          setEditingUser(null)
        }}
        onSubmit={handleAddUser}
        user={editingUser}
      />
    </div>
  )
}

export default UsersPage
