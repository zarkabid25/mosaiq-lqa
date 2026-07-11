"use client"

import { ColumnDef } from '@tanstack/react-table'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

export type CompletedJobRow = {
  id: number
  project_name: string
  job_name: string
  source_language: string
  target_language: string
  job_stage?: string
  stage?: string
  total_segments: number
  completed_tasks: number
  pending_tasks: number
  status: string
}

export const completedJobColumns: ColumnDef<CompletedJobRow, any>[] = [
  {
    accessorKey: 'project_name',
    header: 'Project',
    filterFn: 'includesString',
  },
  {
    accessorKey: 'job_name',
    header: 'Job Name',
    filterFn: 'includesString',
    cell: ({ row }) => {
      const job = row.original
      return (
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <div className="text-sm font-medium text-gray-900 truncate block max-w-[200px]">
                {job.job_name}
              </div>
            </TooltipTrigger>
            <TooltipContent side="top" align="start" className="max-w-[300px] z-50">
              <div className="text-xs">
                <div className="font-medium break-words">{job.job_name}</div>
              </div>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      )
    }
  },
  {
    id: 'stage',
    header: 'Stage',
    accessorFn: (row) => row.job_stage || row.stage || '',
    filterFn: 'includesString',
    cell: ({ row }) => {
      const job = row.original
      const stage = job.job_stage || job.stage || ''
      
      // Debug log if stage is missing
      if (!stage) {
        console.log('Stage column: No stage found for job:', job.job_name, 'Row data:', job)
      }
      
      return (
        <span className="inline-flex items-center px-2 py-1 rounded-full text-xs tracking-wide border bg-gray-50 text-gray-700 border-gray-200" style={{ letterSpacing: '0.2px' }}>
          {stage || 'N/A'}
        </span>
      )
    }
  },
  {
    id: 'languages',
    header: 'Languages',
    accessorFn: (row) => `${row.source_language} → ${row.target_language}`,
    filterFn: 'includesString',
    cell: ({ row }) => {
      const src = row.original.source_language
      const trg = row.original.target_language
      return (
        <span className="chip bg-gradient-to-r from-purple-50 to-pink-50 text-purple-700 px-2 py-1 rounded-full text-xs font-medium border border-purple-200">
          {String(src).toUpperCase()} 
          <span className="text-gray-400 mx-1">→</span>
          {String(trg).toUpperCase()}
        </span>
      )
    }
  },
  {
    accessorKey: 'status',
    header: 'Status',
    filterFn: (row, columnId, filterValue) => {
      if (!filterValue || filterValue === 'all') return true
      const status = (row.original.status || '').toLowerCase().replace('-', '_')
      return status.includes(filterValue)
    },
    cell: ({ row }) => {
      const status = (row.original.status || '').toLowerCase().replace('-', '_')
      const classes = status.includes('completed')
        ? 'bg-[rgba(5,150,105,0.12)] text-[#065f46] border-[rgba(5,150,105,0.35)]'
        : status.includes('in_progress')
          ? 'bg-[rgba(59,130,246,0.12)] text-[#1e3a8a] border-[rgba(59,130,246,0.35)]'
          : 'bg-gray-100 text-gray-700 border-gray-300'
      
      // Format status text: replace underscores with spaces and capitalize
      const displayStatus = String(row.original.status || '').replace(/_/g, ' ')
      
      return (
        <span className={`inline-flex items-center px-2 py-1 rounded-full text-xs tracking-wide border ${classes}`} style={{ letterSpacing: '0.2px' }}>
          {displayStatus}
        </span>
      )
    }
  }
]


