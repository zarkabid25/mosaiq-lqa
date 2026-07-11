"use client"

import { useState, useEffect, useMemo } from "react"
import { NewProjectDialog } from "@/components/projects/new-project-dialog"
import { useProjectList } from '@/reactQuery/hooks/useProjectList'
import { columns } from '@/components/projects/enhanced-table/columns'
import { DataTable } from '@/components/projects/enhanced-table/data-table'
import ProjectEmptyState from '@/components/projects/project-empty-state'
import { useAppSelector } from '@/store/hooks'
import { Search, Plus } from 'lucide-react'

export default function ProjectsPage() {
  const [open, setOpen] = useState(false)
  const currentUser = useAppSelector((s) => s.auth.user)

  const filteredColumns = useMemo(() => {
    if (currentUser?.role === 'client') {
      return columns.filter(col => (col as any).id !== 'actions')
    }
    return columns
  }, [currentUser?.role])

  const [searchQuery, setSearchQuery] = useState("")
  const [debouncedSearch, setDebouncedSearch] = useState("")
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [status, setStatus] = useState<string | undefined>(undefined)
  const [isActive, setIsActive] = useState<boolean | undefined>(undefined)
  const [clientId, setClientId] = useState<number | undefined>(undefined)

  const [createdBy, setCreatedBy] = useState<string | undefined>(undefined)
  const [clientName, setClientName] = useState<string | undefined>(undefined)
  const [createdAtFrom, setCreatedAtFrom] = useState<string | undefined>(undefined)
  const [createdAtTo, setCreatedAtTo] = useState<string | undefined>(undefined)
  const [languages, setLanguages] = useState<string | undefined>(undefined)

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchQuery)
      setPage(1)
    }, 200)
    return () => clearTimeout(handler)
  }, [searchQuery])

  useEffect(() => {
    const handleNewProjectClick = () => setOpen(true)
    window.addEventListener('newProjectClick', handleNewProjectClick)
    return () => window.removeEventListener('newProjectClick', handleNewProjectClick)
  }, [])

  const {
    data,
    isLoading,
    isError,
  } = useProjectList({
    search: debouncedSearch || undefined,
    created_by: createdBy,
    client_name: clientName,
    created_at_from: createdAtFrom,
    created_at_to: createdAtTo,
    languages: languages,
    status: status || undefined,
    is_active: isActive,
    client: clientId,
    page,
    page_size: pageSize,
  })

  const projects = data?.projects || []
  const pagination = data?.pagination
  const totalCount = pagination?.total_items ?? projects.length

  if (isError) {
    return <div className="p-8 text-center text-red-500">Error loading projects.</div>
  }

  const handlePaginationChange = (newPage: number, newPageSize: number) => {
    setPage(newPage)
    setPageSize(newPageSize)
  }

  const handleFiltersChange = (filters: { id: string; value: any }[]) => {
    setPage(1)
    filters.forEach(filter => {
      const value = filter.value
      const isEmpty = value === '' || value === null || value === undefined
      switch (filter.id) {
        case 'created_by':
          setCreatedBy(isEmpty ? undefined : value)
          break
        case 'client_name':
          setClientName(isEmpty ? undefined : value)
          break
        case 'created_at_from':
          setCreatedAtFrom(isEmpty ? undefined : (value ? value[0]?.toISOString().split('T')[0] : undefined))
          break
        case 'created_at_to':
          setCreatedAtTo(isEmpty ? undefined : (value ? value[1]?.toISOString().split('T')[0] : undefined))
          break
        case 'languages':
          setLanguages(isEmpty ? undefined : value)
          break
        case 'status':
          setStatus(isEmpty ? undefined : value)
          break
        case 'is_active':
          setIsActive(value === 'all' ? undefined : (value === 'active' ? true : (value === 'inactive' ? false : undefined)))
          break
        case 'client':
          setClientId(isEmpty ? undefined : Number(value))
          break
      }
    })
  }

  const showSkeleton = isLoading && !data
  const hasActiveFilters = Boolean(
    debouncedSearch ||
    status ||
    isActive !== undefined ||
    clientId ||
    createdBy ||
    clientName ||
    createdAtFrom ||
    createdAtTo ||
    languages
  )
  const showEmptyState = !showSkeleton && totalCount === 0 && !hasActiveFilters

  return (
    <>
      {showEmptyState ? (
        <>
          <div
            className="flex items-center bg-white gap-4"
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
              Projects
            </h1>

          </div>

          <main className="flex-1 bg-white">
            <ProjectEmptyState
              showCreateProjectButton={currentUser?.role !== 'client'}
              onCreateProject={() => setOpen(true)}
            />
          </main>
        </>
      ) : (
        <>
          {/* Page Header Bar - Figma node 323-5893 pixel-perfect */}
          <div
            className="flex items-center justify-between bg-white gap-4"
            style={{
              height: 56,
              paddingLeft: 20,
              paddingRight: 20,
              borderBottom: '1px solid rgba(8, 31, 64, 0.06)',
            }}
          >
            {/* Title */}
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
              Projects
            </h1>

            {/* Right controls */}
            <div className="flex items-center gap-3">
              {/* Unified search container */}
              <div
                className="flex items-stretch shrink-0 overflow-hidden"
                style={{
                  width: 320,
                  height: 36,
                  border: '1px solid #EAECEF',
                  borderRadius: 8,
                  background: 'white',
                  paddingLeft: 10,
                  paddingRight: 4,
                  paddingTop: 4,
                  paddingBottom: 4,
                }}
              >
                {/* Search portion (left) */}
                <div
                  className="flex items-center gap-2 flex-1 min-w-0"
                  style={{
                    background: 'white',
                  }}
                >
                  <Search
                    style={{ width: 18, height: 18, flexShrink: 0, color: 'rgba(8,31,64,0.7)' }}
                  />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search by Project"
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

              {/* Create project button */}
              {currentUser?.role !== 'client' && (
                <button
                  onClick={() => setOpen(true)}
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
                    Create Project
                  </span>
                </button>
              )}
            </div>
          </div>

          {/* Table Content */}
          <main className="flex-1 bg-white">
            <DataTable
              columns={filteredColumns}
              data={projects}
              onPaginationChange={handlePaginationChange}
              onFiltersChange={handleFiltersChange}
              totalItems={totalCount}
              currentPage={page}
              pageSize={pageSize}
              manualFiltering={true}
              hideCheckboxes={true}
              isLoading={showSkeleton}
            />
          </main>
        </>
      )}

      <NewProjectDialog
        open={open}
        onOpenChange={setOpen}
        existingProjects={projects.map(p => ({ name: p.project_name }))}
      />
    </>
  )
}
