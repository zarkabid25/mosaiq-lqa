"use client"

import { useState, useEffect } from 'react'
import { ClientsTable } from '@/components/clients/clients-table'
import { CreateClientModal } from '@/components/clients/create-client-modal'
import { EditClientModal } from '@/components/clients/edit-client-modal'
import { ConfirmationModal } from '@/components/clients/confirmation-modal'
import { createClient, updateClient, deleteClient, Client, UpdateClientPayload } from '@/services/clientService'
import { useClientList } from '@/reactQuery/hooks/useClientList'
import { useQueryClient } from '@tanstack/react-query'
import { useAppSelector } from '@/store/hooks'
import { clientToast } from '@/lib/client-toast'
import { Search, Plus } from 'lucide-react'
import ClientEmptyState from '@/components/clients/client-empty-state'

export default function ClientsPage() {
  const queryClient = useQueryClient()
  const currentUser = useAppSelector((s) => s.auth.user)
  const [searchQuery, setSearchQuery] = useState("")
  const [debouncedSearch, setDebouncedSearch] = useState("")
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)

  const { data: clientsResponse, isLoading, isError } = useClientList({
    search: debouncedSearch || undefined,
    page,
    pageSize,
  })

  const clients = clientsResponse?.data || []
  const pagination = clientsResponse?.pagination
  const totalCount = pagination?.total_items ?? clients.length

  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [editModalOpen, setEditModalOpen] = useState(false)
  const [deleteModalOpen, setDeleteModalOpen] = useState(false)
  const [selectedClient, setSelectedClient] = useState<Client | null>(null)

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchQuery)
      setPage(1)
    }, 200)
    return () => clearTimeout(handler)
  }, [searchQuery])

  useEffect(() => {
    const handleNewClientClick = () => {
      setCreateModalOpen(true)
    }
    window.addEventListener('newClientClick', handleNewClientClick)
    return () => window.removeEventListener('newClientClick', handleNewClientClick)
  }, [])

  const fetchClients = async () => {
    queryClient.invalidateQueries({ queryKey: ['clients'] })
  }

  const handleCreateClient = async (clientData: { name: string }) => {
    try {
      await createClient(clientData)
      queryClient.invalidateQueries({ queryKey: ['clients'] })
      setCreateModalOpen(false)
      clientToast.created()
    } catch (error) {
      clientToast.error('Failed to create client')
      console.error('Error creating client:', error)
    }
  }

  const handleEditClient = async (clientData: { name: string }) => {
    if (selectedClient) {
      try {
        const payload: UpdateClientPayload = { name: clientData.name }
        await updateClient(selectedClient.id, payload)
        queryClient.invalidateQueries({ queryKey: ['clients'] })
        setEditModalOpen(false)
        setSelectedClient(null)
        clientToast.updated()
      } catch (error) {
        clientToast.error('Failed to update client')
        console.error('Error updating client:', error)
      }
    }
  }

  const handleDeleteClient = async () => {
    if (selectedClient) {
      try {
        await deleteClient(selectedClient.id)
        queryClient.invalidateQueries({ queryKey: ['clients'] })
        setDeleteModalOpen(false)
        setSelectedClient(null)
        clientToast.deleted()
      } catch (error) {
        clientToast.error('Failed to delete client')
        console.error('Error deleting client:', error)
      }
    }
  }

  const handleEdit = (client: Client) => {
    setSelectedClient(client)
    setEditModalOpen(true)
  }

  const handleDelete = (client: Client) => {
    setSelectedClient(client)
    setDeleteModalOpen(true)
  }

  const handlePaginationChange = (newPage: number, newPageSize: number) => {
    setPage(newPage)
    setPageSize(newPageSize)
  }

  const showSkeleton = isLoading && !clientsResponse
  const hasActiveFilters = Boolean(debouncedSearch)
  const showEmptyState = !showSkeleton && totalCount === 0 && !hasActiveFilters

  if (isError) {
    return <div className="p-8 text-center text-red-500">Error loading clients.</div>
  }

  return (
    <>
      {/* Page Header Bar - matches projects page Figma design */}
      <div
        className="flex items-center justify-between bg-white gap-4"
        style={{
          height: 56,
          paddingLeft: 20,
          paddingRight: 20,
          borderBottom: '1px solid rgba(8, 31, 64, 0.06)',
        }}
      >
        <h1
          className="whitespace-nowrap"
          style={{
            fontFamily: 'Inter, sans-serif',
            fontSize: 15,
            fontWeight: 600,
            lineHeight: 1.2,
            color: '#081F40',
            letterSpacing: '-0.01em',
          }}
        >
          Clients
        </h1>

        {!showEmptyState && (
          <div className="flex items-center gap-3">
            <div
              className="flex items-stretch shrink-0 overflow-hidden"
              style={{
                width: 360,
                height: 36,
                border: '1px solid #EAECEF',
                borderRadius: 8,
                background: 'white',
                paddingLeft: 10,
                paddingRight: 10,
                paddingTop: 4,
                paddingBottom: 4,
              }}
            >
              <div
                className="flex items-center gap-2 flex-1 min-w-0"
                style={{ background: 'white' }}
              >
                <Search style={{ width: 18, height: 18, flexShrink: 0, color: 'rgba(8,31,64,0.7)' }} />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search by Client"
                  className="flex-1 bg-transparent outline-none border-none min-w-0 placeholder:text-[rgba(8,31,64,0.7)]"
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontSize: 13,
                    fontWeight: 400,
                    color: '#081F40',
                    lineHeight: 1.21,
                    padding: 0,
                  }}
                />
              </div>
            </div>

            {currentUser?.role !== 'client' && (
              <button
                onClick={() => setCreateModalOpen(true)}
                className="flex items-center gap-2 text-white cursor-pointer shrink-0 transition-colors hover:opacity-90"
                style={{
                  background: '#1FAA73',
                  borderRadius: 8,
                  height: 36,
                  paddingLeft: 12,
                  paddingRight: 12,
                  border: 'none',
                }}
              >
                <Plus style={{ width: 14, height: 14, strokeWidth: 2.5 }} />
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 13,
                    lineHeight: 1.2,
                    letterSpacing: '0.5px',
                  }}
                >
                  Create client
                </span>
              </button>
            )}
          </div>
        )}
      </div>

      <main className="flex-1 bg-white">
        {showEmptyState ? (
          <ClientEmptyState
            showCreateClientButton={currentUser?.role !== 'client'}
            onCreateClient={() => setCreateModalOpen(true)}
          />
        ) : (
          <ClientsTable
            clients={clients}
            onEdit={handleEdit}
            onDelete={handleDelete}
            isLoading={showSkeleton}
            onBulkDeleted={fetchClients}
            totalItems={totalCount}
            currentPage={page}
            pageSize={pageSize}
            onPaginationChange={handlePaginationChange}
            hideCheckboxes={true}
          />
        )}
      </main>

      <CreateClientModal
        isOpen={createModalOpen}
        onClose={() => setCreateModalOpen(false)}
        onSubmit={handleCreateClient}
      />

      <EditClientModal
        isOpen={editModalOpen}
        onClose={() => {
          setEditModalOpen(false)
          setSelectedClient(null)
        }}
        onSubmit={handleEditClient}
        client={selectedClient}
      />

      <ConfirmationModal
        isOpen={deleteModalOpen}
        onClose={() => {
          setDeleteModalOpen(false)
          setSelectedClient(null)
        }}
        onConfirm={handleDeleteClient}
        title="Delete client"
        message={`Are you sure you want to delete "${selectedClient?.name}"?`}
        subMessage="This action cannot be undone."
        confirmText="Delete"
        variant="danger"
      />
    </>
  )
}
