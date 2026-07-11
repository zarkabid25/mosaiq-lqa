"use client"

import { useState, useEffect } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Plus, RefreshCw } from "lucide-react"
import {
  ClientUser,
  getClientUsers,
  createClientUser,
  updateClientUser,
  deleteClientUser,
  resendClientUserInvitation,
  bulkDeleteClientUsers,
} from "@/services/clientService"
import { ConfirmationModal } from "@/components/clients/confirmation-modal"
import { toast } from "@/lib/toast"
import {
  ClientUsersTable,
  ClientUsersTableUser,
} from "@/components/clients/client-users-table"
import { useAppSelector } from "@/store/hooks"
import { useAppDispatch } from '@/store/hooks'
import { setTitle } from '@/store/features/title/titleSlice'

export default function ClientUsersPage() {
  const currentUser = useAppSelector((s) => s.auth.user)
  const dispatch = useAppDispatch()
  const normalizedRole = String(currentUser?.role || "").toLowerCase()
  const useNewTableStyling =
    normalizedRole === "admin" ||
    normalizedRole === "manager" ||
    normalizedRole === "project_manager"
  const [users, setUsers] = useState<ClientUser[]>([])
  const [usersLoading, setUsersLoading] = useState(false)
  const [addUserOpen, setAddUserOpen] = useState(false)
  const [editUserOpen, setEditUserOpen] = useState(false)
  const [newUserEmail, setNewUserEmail] = useState("")
  const [newUserFullName, setNewUserFullName] = useState("")
  const [creatingUser, setCreatingUser] = useState(false)
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false)
  const [confirmBulkOpen, setConfirmBulkOpen] = useState(false)
  const [confirmResendOpen, setConfirmResendOpen] = useState(false)
  const [selectedUser, setSelectedUser] = useState<ClientUser | null>(null)
  const [pendingDeleteUser, setPendingDeleteUser] = useState<ClientUser | null>(null)
  const [pendingBulkIds, setPendingBulkIds] = useState<number[]>([])
  const [pendingResendUserId, setPendingResendUserId] = useState<number | null>(null)
  const [clientId, setClientId] = useState<number | null>(null)

  useEffect(() => {
    dispatch(setTitle('Users'))
  }, [dispatch])

  useEffect(() => {
    // Listen for "Create User" button click from header
    const handleNewUserClick = () => {
      setAddUserOpen(true)
    }
    
    window.addEventListener('newUserClick', handleNewUserClick)
    
    return () => {
      window.removeEventListener('newUserClick', handleNewUserClick)
    }
  }, [])

  useEffect(() => {
    // Get client_id from Redux store
    if (currentUser?.client_id) {
      setClientId(currentUser.client_id)
    } else {
      toast.error("Client information not available. Please contact support.")
    }
  }, [currentUser])

  useEffect(() => {
    if (clientId) {
      fetchClientUsers()
    }
  }, [clientId])

  const fetchClientUsers = async () => {
    if (!clientId) return
    
    try {
      setUsersLoading(true)
      const response = await getClientUsers(clientId)
      const usersList = Array.isArray(response) 
        ? response 
        : response?.results || []
      setUsers(usersList)
    } catch (error) {
      toast.error("Failed to fetch users")
      console.error('Error fetching client users:', error)
    } finally {
      setUsersLoading(false)
    }
  }

  const handleCreateUser = async () => {
    if (!clientId) {
      toast.error("Client information not available")
      return
    }

    try {
      setCreatingUser(true)
      await createClientUser(clientId, {
        email: newUserEmail,
        full_name: newUserFullName,
      })
      setAddUserOpen(false)
      setNewUserEmail("")
      setNewUserFullName("")
      await fetchClientUsers()
      toast.success("User added successfully")
    } catch (error: any) {
      const details = error?.details || error?.response?.data?.details || error?.payload?.details
      const emailErrors = details?.email
      const message = Array.isArray(emailErrors) && emailErrors.length > 0
        ? emailErrors[0]
        : (error?.message || "Failed to add user")
      toast.error(message)
    } finally {
      setCreatingUser(false)
    }
  }

  const handleUpdateUser = async () => {
    if (!selectedUser || !clientId) return
    
    try {
      setCreatingUser(true)
      await updateClientUser(clientId, selectedUser.id, {
        full_name: newUserFullName || null,
      })
      setEditUserOpen(false)
      setSelectedUser(null)
      setNewUserEmail("")
      setNewUserFullName("")
      await fetchClientUsers()
      toast.success("User updated successfully")
    } catch (error: any) {
      toast.error(error?.message || "Failed to update user")
    } finally {
      setCreatingUser(false)
    }
  }

  const handleResendInvitation = (userId: number) => {
    setPendingResendUserId(userId)
    setConfirmResendOpen(true)
  }

  // Convert ClientUser to AppUser format for the table
  const tableUsers: ClientUsersTableUser[] = users.map((user) => ({
    id: user.id,
    name: user.full_name || user.name || "",
    email: user.email,
    joinedAt: user.date_joined || null,
    invitedAt: user.invitation_sent_at || null,
    status: user.invitation_status || null,
  }))

  if (!clientId) {
    return (
      <div className="flex-1 p-6">
        <div className="flex items-center justify-center h-full">
          <Skeleton className="h-12 w-64" />
        </div>
      </div>
    )
  }

  return (
    <>
      <div className="flex-1 overflow-auto bg-white p-6">
        <div>
          <ClientUsersTable
            users={tableUsers}
            isLoading={usersLoading}
            figmaStyle={useNewTableStyling}
            hideActions={normalizedRole === "client"}
            onEdit={(user) => {
              const clientUser = users.find((u) => u.id === user.id)
              if (clientUser) {
                setSelectedUser(clientUser)
                setNewUserFullName(clientUser.full_name || clientUser.name || "")
                setNewUserEmail(clientUser.email || "")
                setEditUserOpen(true)
              }
            }}
            onDelete={(user) => {
              const clientUser = users.find((u) => u.id === user.id)
              if (clientUser) {
                setPendingDeleteUser(clientUser)
                setConfirmDeleteOpen(true)
              }
            }}
            onResend={(userId) => handleResendInvitation(userId)}
            onBulkDeleted={(userIds: number[]) => {
              setPendingBulkIds(userIds)
              setConfirmBulkOpen(true)
            }}
          />
        </div>
      </div>

      {/* Add User Modal */}
      {addUserOpen && (
        <div
          className="fixed inset-0 bg-black/30 flex items-center justify-center z-50"
          onClick={() => {
            if (!creatingUser) {
              setNewUserFullName("")
              setNewUserEmail("")
              setAddUserOpen(false)
            }
          }}
        >
          <div
            className="bg-white rounded-[14px] border border-gray-200 shadow p-4 w-full max-w-md"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-lg font-semibold text-gray-900 mb-3">Add Client User</h3>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (!creatingUser) handleCreateUser()
              }}
            >
              <div className="space-y-3">
                <div>
                  <label className="text-sm text-gray-700">Full name *</label>
                  <Input value={newUserFullName} onChange={e => setNewUserFullName(e.target.value)} placeholder="Enter full name" className="mt-1 h-9 rounded-md border-[#00ab7d]/30 focus:border-[#00ab7d] focus:outline-none focus:ring-2 focus:ring-[#00ab7d]" />
                </div>
                <div>
                  <label className="text-sm text-gray-700">Email Address *</label>
                  <Input value={newUserEmail} onChange={e => setNewUserEmail(e.target.value)} placeholder="Enter email address" className="mt-1 h-9 rounded-md border-[#00ab7d]/30 focus:border-[#00ab7d] focus:outline-none focus:ring-2 focus:ring-[#00ab7d]" />
                </div>
              </div>
              <div className="flex items-center justify-end gap-2 mt-4">
                <Button type="button" variant="outline" onClick={() => { setNewUserFullName(""); setNewUserEmail(""); setAddUserOpen(false) }} className="h-8">Cancel</Button>
                <Button type="submit" disabled={!newUserEmail || !newUserFullName || creatingUser} className="h-8 bg-[#00ab7d] hover:bg-[#00ab7d]/90">
                  {creatingUser ? 'Adding...' : 'Add User'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit User Modal */}
      {editUserOpen && selectedUser && (
        <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
          <div className="bg-white rounded-[14px] border border-gray-200 shadow p-4 w-full max-w-md">
            <h3 className="text-lg font-semibold text-gray-900 mb-3">Edit Client User</h3>
            <div className="space-y-3">
              <div>
                <label className="text-sm text-gray-700">Full Name</label>
                <Input value={newUserFullName} onChange={e => setNewUserFullName(e.target.value)} placeholder={selectedUser.full_name || selectedUser.name || ''} className="mt-1 h-9 rounded-md border-[#00ab7d]/30 focus:border-[#00ab7d] focus:outline-none focus:ring-2 focus:ring-[#00ab7d]" />
              </div>
              <div>
                <label className="text-sm text-gray-700">Email Address</label>
                <Input value={selectedUser.email} readOnly className="mt-1 h-9 rounded-md border-[#00ab7d]/30 bg-gray-50 focus:border-transparent focus:outline-none" />
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 mt-4">
              <Button variant="outline" onClick={() => setEditUserOpen(false)} className="h-8">Cancel</Button>
              <Button onClick={handleUpdateUser} disabled={creatingUser} className="h-8 bg-[#00ab7d] hover:bg-[#00ab7d]/90">
                {creatingUser ? 'Saving...' : 'Save Changes'}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Delete single user confirmation */}
      <ConfirmationModal
        isOpen={confirmDeleteOpen}
        onClose={() => { setConfirmDeleteOpen(false); setPendingDeleteUser(null) }}
        onConfirm={async () => {
          if (!pendingDeleteUser || !clientId) return
          try {
            await deleteClientUser(clientId, pendingDeleteUser.id)
            toast.success('User deleted successfully')
            await fetchClientUsers()
          } catch (e: any) {
            toast.error(e?.message || 'Failed to delete user')
          } finally {
            setConfirmDeleteOpen(false)
            setPendingDeleteUser(null)
          }
        }}
        title="Delete Client User"
        message={`Are you sure you want to delete "${pendingDeleteUser?.email || ''}"? This action cannot be undone.`}
        confirmText="Delete"
        variant="danger"
      />

      {/* Delete bulk users confirmation */}
      <ConfirmationModal
        isOpen={confirmBulkOpen}
        onClose={() => { setConfirmBulkOpen(false); setPendingBulkIds([]) }}
        onConfirm={async () => {
          if (pendingBulkIds.length === 0) return
          try {
            const res = await bulkDeleteClientUsers(pendingBulkIds)
            if (res.success) {
              toast.success('Selected users deleted successfully')
              await fetchClientUsers()
            } else {
              toast.error(res.message || 'Failed to delete selected users')
            }
          } catch (e: any) {
            toast.error(e?.message || 'Failed to delete selected users')
          } finally {
            setConfirmBulkOpen(false)
            setPendingBulkIds([])
          }
        }}
        title="Delete Users"
        message={`Are you sure you want to delete ${pendingBulkIds.length} user(s)? This action cannot be undone.`}
        confirmText="Delete"
        variant="danger"
      />

      {/* Resend invitation confirmation */}
      <ConfirmationModal
        isOpen={confirmResendOpen}
        onClose={() => { setConfirmResendOpen(false); setPendingResendUserId(null) }}
        onConfirm={async () => {
          if (!pendingResendUserId) return
          try {
            await resendClientUserInvitation(pendingResendUserId)
            toast.success('Invitation resent successfully')
          } catch (e: any) {
            toast.error(e?.message || 'Failed to resend email')
          } finally {
            setConfirmResendOpen(false)
            setPendingResendUserId(null)
          }
        }}
        title="Resend Invitation"
        message="Are you sure you want to resend the invitation email to this user?"
        confirmText="Resend"
        variant="success"
      />
    </>
  )
}

