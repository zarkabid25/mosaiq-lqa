import { ColumnDef } from '@tanstack/react-table'
import { FileText, Globe, Clock, MoreHorizontal } from 'lucide-react'
import Link from 'next/link'
import { Badge } from '@/components/ui/badge'
import { ProgressBar } from '@/components/progress-bar'
import { StagePipeline } from '@/components/stage-pipeline'
import { ActionButtons } from './action-buttons'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
 

interface StageData {
  name: string
  status: "completed" | "in-progress" | "pending" | "failed"
  totalTasks: number
  completedTasks: number
  agents: Array<{
    name: string
    completed: number
    total: number
  }>
}

export type Job = {
  id: string
  name: string
  language: string
  stages: StageData[]
  status: "pending" | "in-progress" | "review" | "completed" | "on-hold" | "draft"
  progress: number
  created_at?: string
  created_by?: string
  is_draft?: boolean
  project?: number
}

export const jobColumns: ColumnDef<Job>[] = [
  {
    accessorKey: 'name',
    header: 'Job Name',
    cell: ({ row }) => {
      const job = row.original
      return (
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <Link
                href={
                  job.is_draft && job.project 
                    ? `/projects/${job.project}/create-job?draftId=${job.id}` 
                    : `/jobs/${job.id}`
                }
                className="text-[#35b083] text-sm hover:underline text-left truncate block max-w-[200px]"
              >
                {job.name}
              </Link>
            </TooltipTrigger>
            <TooltipContent side="top" align="start" className="max-w-[300px] z-50">
              <div className="text-xs">
                <div className="font-medium break-words">{job.name}</div>
              </div>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      )
    },
    filterFn: 'includesString',
  },
  
  {
    accessorKey: 'language',
    header: 'Language',
    cell: ({ row }) => {
      const job = row.original
      return (
        <span className="text-gray-600 text-sm">{job.language}</span>
      )
    },
    filterFn: 'includesString',
  },
  {
    accessorKey: 'stages',
    header: 'Stages',
    cell: ({ row }) => {
      const job = row.original
      return (
        <div className="flex items-center">
          <StagePipeline stages={job.stages} onStageClick={() => {}} />
        </div>
      )
    },
  },
  {
    accessorKey: 'progress',
    header: 'Progress',
    cell: ({ row }) => {
      const job = row.original
      return (
        <div className="flex items-center gap-2">
          <ProgressBar progress={job.progress} className="w-20 h-2" />
          <span className="text-xs text-gray-500">{job.progress}%</span>
        </div>
      )
    },
    filterFn: (row, columnId, filterValue) => {
      if (!filterValue) return true
      const progress = row.getValue(columnId) as number
      return progress >= filterValue
    },
  },
  {
    accessorKey: 'status',
    header: 'Status',
    cell: ({ row }) => {
      const status = row.getValue('status') as string
      const normalizedStatus = status.toLowerCase()
      const isCompleted = normalizedStatus === 'completed'
      const isInProgress = normalizedStatus === 'in-progress'
      const isDraft = normalizedStatus === 'draft'
      
      return (
        <Badge
          variant={isCompleted ? "default" : "secondary"}
          className={`px-2.5 py-0.5 text-xs font-medium ${
            isCompleted
              ? 'bg-[#35b083] text-white border-[#35b083] hover:bg-[#35b083]/90'
              : isInProgress
              ? 'bg-blue-100 text-blue-700 border-blue-200 hover:bg-blue-200'
              : isDraft
              ? 'bg-gray-100 text-gray-700 border-gray-200 hover:bg-gray-200'
              : 'bg-orange-100 text-orange-700 border-orange-200 hover:bg-orange-200'
          }`}
        >
          {status}
        </Badge>
      )
    },
    filterFn: 'equals',
  },
  {
    id: 'actions',
    header: 'Actions',
    cell: ({ row }) => {
      const job = row.original
      
      return (
        <ActionButtons
          onDelete={() => {
            console.log('Delete job:', job.id)
          }}
          onReview={() => {
            window.location.href = `/jobs/${job.id}/review`
          }}
          onTranslator={() => {
            window.location.href = `/jobs/${job.id}/translator`
          }}
          onReviewer2={() => {
            window.location.href = `/jobs/${job.id}/reviewer2`
          }}
          onArbitrator={() => {
            window.location.href = `/arbitrator/${job.id}`
          }}
        />
      )
    },
  },
] 