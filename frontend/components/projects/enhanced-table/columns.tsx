import { ColumnDef } from '@tanstack/react-table'
import Link from 'next/link'
import { formatTimestamp } from '@/lib/utils'
import { ActionButtons } from './action-buttons'

const getCreatedByInitials = (name: string) => {
  const parts = String(name || '').trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return ''
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${(parts[0][0] || '').toUpperCase()}${(parts[1][0] || '').toUpperCase()}`
}

export type Project = {
  id: number
  project_name: string
  client?: {
    id: number
    name: string
    user_info?: {
      display_name: string
    }
    display_name?: string
  }
  created_at: string
  source_languages: Array<{
    id: number
    name: string
    code: string
  }>
  target_languages?: Array<{
    id: number
    name: string
    code: string
  }>
  status: string
  created_by?: string
}

export const columns: ColumnDef<Project>[] = [
  {
    accessorKey: 'project_name',
    header: 'Projects',
    id: 'search',
    cell: ({ row }) => {
      const project = row.original
      return (
        <Link
          href={`/projects/${project.id}`}
          className="hover:underline transition-colors"
          style={{
            fontFamily: 'Inter, sans-serif',
            fontWeight: 500,
            fontSize: 13,
            color: '#081F40',
            lineHeight: 1.21,
          }}
        >
          {project.project_name}
        </Link>
      )
    },
    filterFn: 'includesString',
  },
  {
    accessorKey: 'client.name',
    header: 'Clients',
    id: 'client_name',
    cell: ({ row }) => {
      const project = row.original
      const rawClient = project.client as unknown
      const clientId =
        typeof rawClient === 'number'
          ? rawClient
          : typeof rawClient === 'object' && rawClient !== null
            ? (rawClient as { id?: number }).id
            : undefined
      const clientName =
        project.client?.user_info?.display_name ||
        project.client?.display_name ||
        project.client?.name ||
        (project as any)?.client_name ||
        'Unknown Client'

      if (!clientId) {
        return (
          <span
            style={{
              fontFamily: 'Inter, sans-serif',
              fontWeight: 400,
              fontSize: 13,
              color: '#081F40',
              lineHeight: 1.21,
            }}
          >
            {clientName}
          </span>
        )
      }

      return (
        <Link
          href={`/clients/${clientId}`}
          className="hover:underline transition-colors"
          style={{
            fontFamily: 'Inter, sans-serif',
            fontWeight: 400,
            fontSize: 13,
            color: '#081F40',
            lineHeight: 1.21,
          }}
        >
          {clientName}
        </Link>
      )
    },
    filterFn: (row, columnId, filterValue) => {
      if (!filterValue) return true
      const project = row.original
      const clientName =
        project.client?.user_info?.display_name ||
        project.client?.display_name ||
        project.client?.name ||
        (project as any)?.client_name ||
        'Unknown Client'
      return clientName.toLowerCase().includes(filterValue.toLowerCase())
    },
  },
  {
    accessorKey: 'source_languages',
    header: 'Languages',
    id: 'languages',
    cell: ({ row }) => {
      const project = row.original
      const src = project.source_languages?.[0]?.code
      const tgts = project.target_languages || []
      if (!src) {
        return (
          <span style={{ fontSize: 13, color: 'rgba(8,31,64,0.4)', fontFamily: 'Inter, sans-serif' }}>
            —
          </span>
        )
      }
      const label = `${String(src).toUpperCase()} → ${tgts.length > 0 ? tgts.map(t => String(t.code).toUpperCase()).join(', ') : 'N/A'}`
      return (
        <span
          className="inline-flex items-center whitespace-nowrap"
          style={{
            background: 'rgba(28, 51, 84, 0.03)',
            border: '1px solid rgba(28, 51, 84, 0.08)',
            borderRadius: 100,
            padding: '5px 10px',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 500,
            fontSize: 11,
            color: 'rgba(8, 31, 64, 0.7)',
            lineHeight: 1.21,
          }}
        >
          {label}
        </span>
      )
    },
    filterFn: (row, columnId, filterValue) => {
      if (!filterValue) return true
      const languages = row.getValue(columnId) as Array<{ code: string }>
      return languages.some(lang =>
        lang.code.toLowerCase().includes(filterValue.toLowerCase())
      )
    },
  },
  {
    accessorKey: 'created_at',
    header: 'Created on',
    id: 'created_at_from',
    cell: ({ row }) => {
      const project = row.original
      return (
        <span
          style={{
            fontFamily: 'Inter, sans-serif',
            fontWeight: 400,
            fontSize: 13,
            color: '#081F40',
            lineHeight: 1.21,
          }}
        >
          {formatTimestamp(project.created_at)}
        </span>
      )
    },
    filterFn: (row, columnId, filterValue: [Date, Date]) => {
      if (!filterValue || !filterValue[0] || !filterValue[1]) return true
      const date = new Date(row.getValue(columnId))
      return date >= filterValue[0] && date <= filterValue[1]
    },
  },
  {
    accessorKey: 'created_by',
    header: 'Created by',
    id: 'created_by',
    cell: ({ row }) => {
      const project = row.original
      const createdBy =
        project.created_by ||
        (project as any).createdBy ||
        (project as any).user?.display_name ||
        (project as any).user?.full_name ||
        'N/A'

      if (createdBy === 'N/A') {
        return (
          <span style={{ fontSize: 13, color: 'rgba(8,31,64,0.4)', fontFamily: 'Inter, sans-serif' }}>
            —
          </span>
        )
      }

      return (
        <span
          style={{
            fontFamily: 'Inter, sans-serif',
            fontWeight: 400,
            fontSize: 13,
            color: '#081F40',
            lineHeight: 1.21,
          }}
        >
          {createdBy}
        </span>
      )
    },
    filterFn: 'includesString',
  },
  {
    id: 'actions',
    header: '',
    cell: ({ row }) => {
      const project = row.original
      return (
        <ActionButtons
          onEdit={() => console.log('Edit project:', project.id)}
          onDelete={() => console.log('Delete project:', project.id)}
        />
      )
    },
  },
]
