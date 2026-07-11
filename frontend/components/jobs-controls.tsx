import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Filter, Download, Upload, Plus } from "lucide-react"
import Link from 'next/link'


interface JobsControlsProps {
  totalJobs: number
}

export function JobsControls({ totalJobs }: JobsControlsProps) {
  return (
    <div className="flex items-center justify-between mb-3">
      <div className="flex items-center gap-2">
        <div className="flex items-center gap-1">
          <span className="text-sm text-gray-600">All Jobs</span>
          <Badge variant="secondary" className="bg-gray-100 text-xs h-4 px-2 rounded-md">
            {totalJobs}
          </Badge>
        </div>
        <Button variant="outline" size="sm" className="h-6 text-xs bg-transparent rounded-md">
          <Filter className="w-3 h-3 mr-1" />
          Filter
        </Button>
      </div>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" className="h-6 text-xs bg-transparent rounded-md">
          <Upload className="w-3 h-3 mr-1" />
          Import
        </Button>
        <Button variant="outline" size="sm" className="h-6 text-xs bg-transparent rounded-md">
          <Download className="w-3 h-3 mr-1" />
          Export
        </Button>
        <Link className="bg-[#35b083] hover:bg-[#2d9970] h-6 text-xs rounded-md" href="/projects/[id]/create-job" as={`/projects/create-job`}>
          <Plus className="w-3 h-3 mr-1" />
            New Job
        </Link>
      </div>
    </div>
  )
}
