"use client"

import { Button } from "@/components/ui/button"
import { ArrowLeft, Plus, Settings, Users, FolderOpen, Briefcase, Edit } from "lucide-react"
import Link from "next/link"
import { useRouter } from 'next/navigation'

interface ProjectHeaderProps {
  clientName: string | null
  project: any
  onBack: () => void
  onEdit?: () => void
  showCreateJob?: boolean
}

export function ProjectHeader({ clientName, project, onBack, onEdit, showCreateJob = true }: ProjectHeaderProps) {
  const router = useRouter()

  return (
    <div className="bg-white border-b border-gray-200 px-6 py-2.5 mb-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div
            className="flex items-center gap-1 text-sm text-gray-500 hover:text-black cursor-pointer transition-colors"
            onClick={onBack}
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Back</span>
          </div>
          <span className="text-gray-400">{" > "}</span>

          {/* Breadcrumbs – show only current project on this page (no "Projects" segment) */}
          <div className="flex items-center gap-2 text-sm text-gray-500 py-2">
            <div className="flex items-center gap-1 text-gray-700">
              <Briefcase className="w-3 h-3" />
              <span className="font-medium">{project?.project_name}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {onEdit && (
            <Button
              variant="outline"
              size="sm"
              onClick={onEdit}
              className="flex items-center gap-2 text-gray-600 hover:text-gray-900 hover:bg-gray-100 border-gray-300 h-8 text-sm px-4 rounded-lg transition-colors duration-200 font-medium"
            >
              <Edit className="w-4 h-4" />
              Edit Project
            </Button>
          )}
          {showCreateJob && (
            <Link
              className="inline-flex items-center justify-center bg-[#00ab7d] hover:bg-[#00ab7d]/90 text-white h-8 text-sm px-4 rounded-lg transition-colors duration-200 font-medium"
              href="/projects/[id]/create-job"
              as={`/projects/${project?.id}/create-job`}
            >
              <Plus className="w-4 h-4 mr-2" />
              Create Job
            </Link>
          )}
        </div>
      </div>
    </div>
  )
}





