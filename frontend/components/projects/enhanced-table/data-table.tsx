"use client"

import React, { useState, useEffect } from 'react'
import {
  ColumnDef,
  ColumnFiltersState,
  SortingState,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
} from '@tanstack/react-table'
import { Skeleton } from '@/components/ui/skeleton'
import { Trash2 } from 'lucide-react'
import { ConfirmationModal } from './confirmation-modal'
import { EditModal } from './edit-modal'
import { ActionButtons } from './action-buttons'
import { deleteProject } from '@/services/projectService'
import { projectToast } from '@/lib/project-toast'
import { useQueryClient } from '@tanstack/react-query'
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

interface DataTableProps<TData, TValue> {
  columns: ColumnDef<TData, TValue>[]
  data: TData[]
  onPaginationChange?: (page: number, pageSize: number) => void
  onFiltersChange?: (filters: { id: string; value: any }[]) => void
  totalItems?: number
  currentPage?: number
  pageSize?: number
  defaultShowFilters?: boolean
  manualFiltering?: boolean
  emptyMessage?: string
  selectable?: boolean
  isLoading?: boolean
  borderless?: boolean
  hideCheckboxes?: boolean
  /** When true, table takes full width (no horizontal margin) - for clients detail tabs */
  fullWidth?: boolean
}

export function DataTable<TData, TValue>({
  columns,
  data,
  onPaginationChange,
  onFiltersChange,
  totalItems,
  currentPage = 1,
  pageSize = 10,
  defaultShowFilters = false,
  manualFiltering = false,
  emptyMessage = 'No results found',
  selectable = true,
  isLoading = false,
  hideCheckboxes = false,
  borderless = false,
  fullWidth = false,
}: DataTableProps<TData, TValue>) {
  const queryClient = useQueryClient()
  const [sorting, setSorting] = useState<SortingState>([])
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([])
  const [rowSelection, setRowSelection] = useState({})
  const [editModalOpen, setEditModalOpen] = useState(false)
  const [deleteModalOpen, setDeleteModalOpen] = useState(false)
  const [bulkDeleteModalOpen, setBulkDeleteModalOpen] = useState(false)
  const [selectedProject, setSelectedProject] = useState<any>(null)

  const table = useReactTable({
    data,
    columns,
    getCoreRowModel: getCoreRowModel(),
    onSortingChange: setSorting,
    getSortedRowModel: getSortedRowModel(),
    onColumnFiltersChange: (updater) => {
      // @ts-ignore
      const next = typeof updater === 'function' ? updater(columnFilters) : updater
      setColumnFilters(next)
      if (manualFiltering && onFiltersChange) {
        const simple = (next as ColumnFiltersState).map((f: any) => ({ id: f.id, value: f.value }))
        onFiltersChange(simple)
      }
    },
    ...(manualFiltering ? {} : { getFilteredRowModel: getFilteredRowModel() }),
    getPaginationRowModel: getPaginationRowModel(),
    state: {
      sorting,
      columnFilters,
      rowSelection,
    },
    enableRowSelection: selectable,
    onRowSelectionChange: setRowSelection,
    manualPagination: true,
    pageCount: Math.ceil((totalItems || 0) / pageSize),
  })

  useEffect(() => {
    table.setPageSize(pageSize)
    table.setPageIndex(currentPage - 1)
  }, [table, currentPage, pageSize])

  const selectedRows = manualFiltering
    ? table.getSelectedRowModel().rows
    : table.getFilteredSelectedRowModel().rows
  const hasSelectedRows = selectedRows.length > 0

  const handleEdit = (project: any) => {
    setSelectedProject(project)
    setEditModalOpen(true)
  }

  const handleEditSave = () => {
    setEditModalOpen(false)
    setSelectedProject(null)
    queryClient.invalidateQueries({ queryKey: ['projectList'] })
    // Toast shown by EditModal on success
  }

  const handleDelete = (project: any) => {
    setSelectedProject(project)
    setDeleteModalOpen(true)
  }

  const confirmDelete = async () => {
    if (!selectedProject) return
    try {
      const res = await deleteProject(Number(selectedProject.id))
      if (res.success) {
        projectToast.deleted()
        setDeleteModalOpen(false)
        setSelectedProject(null)
        queryClient.invalidateQueries({ queryKey: ['projectList'] })
      } else {
        projectToast.error(res.message || 'Failed to delete project')
      }
    } catch (e: any) {
      projectToast.error(e?.message || 'Failed to delete project')
    }
  }

  const handleBulkDelete = () => setBulkDeleteModalOpen(true)

  const confirmBulkDelete = async (ids: number[]) => {
    try {
      const results = await Promise.all(ids.map(id => deleteProject(id)))
      const success = results.filter(r => r.success).length
      const fail = results.length - success
      if (success > 0) {
        projectToast.deleted()
        queryClient.invalidateQueries({ queryKey: ['projectList'] })
      }
      if (fail && !success) projectToast.error('Failed to delete selected projects')
    } catch (e: any) {
      projectToast.error(e?.message || 'Failed to delete selected projects')
    }
  }

  const totalPages = Math.max(1, Math.ceil((totalItems || 0) / pageSize))

  const showPagination = (totalItems || 0) > 0

  return (
    <>
      {/* Bulk Actions Toolbar */}
      {selectable && hasSelectedRows && (
        <div
          className="flex items-center justify-between px-5 py-3 bg-[#F7F8F9]"
          style={{ borderBottom: '1px solid rgba(8,31,64,0.06)' }}
        >
          <span className="text-[13px] text-[rgba(8,31,64,0.6)]">
            {selectedRows.length} item{selectedRows.length > 1 ? 's' : ''} selected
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

      {/* Table Card - pixel-perfect to Figma */}
      <div
        className={`bg-white overflow-hidden rounded-xl border ${fullWidth ? 'w-full min-w-0' : 'mx-5 my-5'}`}
        style={{
          borderColor: 'rgba(28, 51, 84, 0.06)',
          boxShadow: fullWidth ? undefined : '0 1px 2px rgba(8, 31, 64, 0.02)',
        }}
      >
        <div className="overflow-x-auto">
          <table className="w-full" style={{ borderCollapse: 'collapse' }}>
            <thead>
              {table.getHeaderGroups().map((headerGroup) => (
                <tr
                  key={headerGroup.id}
                  className="bg-[#F7F8F9]"
                  style={{
                    borderBottom: '1px solid rgba(28,51,84,0.06)',
                    height: 44,
                  }}
                >
                  {selectable && !hideCheckboxes && (
                    <th className="w-12 px-5" style={{ paddingTop: 12, paddingBottom: 12 }}>
                      <div
                        className={`w-[18px] h-[18px] rounded border cursor-pointer flex items-center justify-center transition-colors ${
                          table.getIsAllRowsSelected()
                            ? 'bg-[#1FAA73] border-[#1FAA73]'
                            : 'bg-white border-[rgba(8,31,64,0.2)] hover:border-[#1FAA73]'
                        }`}
                        onClick={() =>
                          table.getIsAllRowsSelected()
                            ? table.toggleAllRowsSelected(false)
                            : table.toggleAllRowsSelected(true)
                        }
                      >
                        {table.getIsAllRowsSelected() && (
                          <svg className="w-2.5 h-2.5 text-white" fill="currentColor" viewBox="0 0 20 20">
                            <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                          </svg>
                        )}
                      </div>
                    </th>
                  )}
                  {headerGroup.headers.map((header) => (
                    <th
                      key={header.id}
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
                      {header.isPlaceholder
                        ? null
                        : flexRender(header.column.columnDef.header, header.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody>
              {isLoading ? (
                [...Array(pageSize > 10 ? 10 : pageSize)].map((_, index) => (
                  <tr
                    key={`skeleton-${index}`}
                    style={{ borderBottom: '1px solid rgba(8,31,64,0.04)', height: 52 }}
                  >
                    {selectable && (
                      <td className="w-12 px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <Skeleton className="h-4 w-4 rounded" />
                      </td>
                    )}
                    {table.getAllLeafColumns().map((column, colIndex) => (
                      <td key={`skeleton-${index}-${colIndex}`} className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <Skeleton className="h-4 w-full" />
                      </td>
                    ))}
                  </tr>
                ))
              ) : table.getRowModel().rows.length === 0 ? (
                <tr>
                  <td
                    colSpan={table.getAllLeafColumns().length + (selectable ? 1 : 0)}
                    className="px-5 py-12 text-center"
                    style={{
                      fontFamily: 'Inter, sans-serif',
                      fontSize: 13,
                      fontWeight: 400,
                      color: 'rgba(8,31,64,0.4)',
                    }}
                  >
                    {emptyMessage}
                  </td>
                </tr>
              ) : (
                table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className="group transition-colors duration-150 cursor-pointer"
                    style={{
                      borderBottom: '1px solid rgba(8,31,64,0.04)',
                      height: 52,
                      backgroundColor: row.getIsSelected()
                        ? 'rgba(31, 170, 115, 0.06)'
                        : undefined,
                    }}
                    onMouseEnter={(e) => {
                      if (!row.getIsSelected()) {
                        (e.currentTarget as HTMLElement).style.backgroundColor = 'rgba(31, 170, 115, 0.04)'
                      }
                    }}
                    onMouseLeave={(e) => {
                      if (!row.getIsSelected()) {
                        (e.currentTarget as HTMLElement).style.backgroundColor = ''
                      }
                    }}
                  >
                    {selectable && !hideCheckboxes && (
                      <td className="w-12 px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        <div
                          className={`w-[18px] h-[18px] rounded border cursor-pointer flex items-center justify-center transition-colors ${
                            row.getIsSelected()
                              ? 'bg-[#1FAA73] border-[#1FAA73]'
                              : 'bg-white border-[rgba(8,31,64,0.2)] hover:border-[#1FAA73]'
                          }`}
                          onClick={() => row.toggleSelected()}
                        >
                          {row.getIsSelected() && (
                            <svg className="w-2.5 h-2.5 text-white" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                            </svg>
                          )}
                        </div>
                      </td>
                    )}
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-5" style={{ paddingTop: 14, paddingBottom: 14 }}>
                        {cell.column.id === 'actions' ? (
                          <div className="opacity-0 group-hover:opacity-100 transition-opacity duration-150">
                            <ActionButtons
                              onEdit={() => handleEdit(row.original)}
                              onDelete={() => handleDelete(row.original)}
                            />
                          </div>
                        ) : (
                          flexRender(cell.column.columnDef.cell, cell.getContext())
                        )}
                      </td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {showPagination && (
          <div
            className="flex items-center justify-center px-5 py-4 gap-2"
            style={{ borderTop: '1px solid rgba(28,51,84,0.06)' }}
          >
            <Pagination>
              <PaginationContent>
                <PaginationItem>
                  <PaginationFirst
                    onClick={() => onPaginationChange?.(1, pageSize)}
                    disabled={currentPage === 1}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationPrevious
                    onClick={() => onPaginationChange?.(currentPage - 1, pageSize)}
                    disabled={currentPage === 1}
                  />
                </PaginationItem>
                {Array.from({ length: totalPages }, (_, i) => i + 1).map((pageNum) => (
                  <PaginationItem key={pageNum}>
                    <PaginationLink
                      isActive={pageNum === currentPage}
                      onClick={() => onPaginationChange?.(pageNum, pageSize)}
                    >
                      {pageNum}
                    </PaginationLink>
                  </PaginationItem>
                ))}
                <PaginationItem>
                  <PaginationNext
                    onClick={() => onPaginationChange?.(currentPage + 1, pageSize)}
                    disabled={currentPage === totalPages}
                  />
                </PaginationItem>
                <PaginationItem>
                  <PaginationLast
                    onClick={() => onPaginationChange?.(totalPages, pageSize)}
                    disabled={currentPage === totalPages}
                  />
                </PaginationItem>
              </PaginationContent>
            </Pagination>
          </div>
        )}
      </div>

      {/* Modals */}
      <EditModal
        key={selectedProject?.id ?? 'new'}
        isOpen={editModalOpen}
        onClose={() => setEditModalOpen(false)}
        onSave={handleEditSave}
        data={selectedProject}
      />

      <ConfirmationModal
        isOpen={deleteModalOpen}
        onClose={() => setDeleteModalOpen(false)}
        onConfirm={confirmDelete}
        title="Delete project"
        message={`Are you sure you want to delete "${selectedProject?.project_name || ''}"?`}
        subMessage="This action cannot be undone."
        confirmText="Delete"
        variant="danger"
      />

      <ConfirmationModal
        isOpen={bulkDeleteModalOpen}
        onClose={() => setBulkDeleteModalOpen(false)}
        onConfirm={() => confirmBulkDelete(selectedRows.map(row => Number((row.original as any).id)))}
        title="Delete project"
        message={`Are you sure you want to delete ${selectedRows.length} selected project${selectedRows.length > 1 ? 's' : ''}?`}
        subMessage="This action cannot be undone."
        confirmText="Delete"
        variant="danger"
      />
    </>
  )
}
