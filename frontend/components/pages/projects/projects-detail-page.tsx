"use client"

import Link from "next/link"
import { useParams, useRouter } from "next/navigation"
import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { format } from "date-fns"
import {
  ArrowLeft,
  Bot,
  Check,
  ChevronRight,
  Plus,
  Search,
  Trash2,
} from "lucide-react"
import { toast } from "@/lib/toast"
import { useDebounce } from "use-debounce"

import { AIProcessingModal } from "@/components/jobs/ai-processing-modal"
import { ConfirmationModal } from "@/components/projects/enhanced-table/confirmation-modal"
import { ConfirmationModal as BulkDeleteModal } from "@/components/clients/confirmation-modal"
import { EditModal } from "@/components/projects/enhanced-table/edit-modal"
import { Button } from "@/components/ui/button"
import {
  Pagination,
  PaginationContent,
  PaginationFirst,
  PaginationItem,
  PaginationLast,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { useProjectJobList } from "@/reactQuery/hooks/useProjectJobList"
import {
  bulkDeleteJobs,
  deleteJob,
  getJobsCurrentStatus,
  type JobCurrentStatus,
  queueJobsForAiProcessing,
} from "@/services/jobService"
import { getErrorMessage } from "@/lib/errorUtils"
import { adjustJobQueueCount, requestJobQueueRefresh } from "@/lib/job-queue-events"
import { getProject, type Project } from "@/services/projectService"
import { PROJECT_TYPE, type ProjectType } from "@/types/projects"
import { setTitle } from "@/store/features/title/titleSlice"
import { useAppDispatch, useAppSelector } from "@/store/hooks"

type StageStatus = "completed" | "in-progress" | "pending" | "failed"

type QualityScore = {
  is_pass?: boolean
  score_percent?: number
  [key: string]: unknown
}

type ProjectJobRow = {
  id: string
  name: string
  sourceLanguage: string
  sourceLanguageCode: string
  targetLanguage: string
  targetLanguageCode: string
  stages: JobCurrentStatus["stages"]
  status:
    | "pending"
    | "in-progress"
    | "review"
    | "completed"
    | "on-hold"
    | "draft"
    | "ready"
    | "ai_failed"
  overall_status?: string
  current_stage?: string
  current_stage_status?: string
  progress: number
  created_by?: string
  is_draft?: boolean
  is_fully_configured?: boolean
  is_pass?: boolean | null
  quality_score?: QualityScore | null
  project?: number
  project_type?: ProjectType
}

const DEFAULT_PAGINATION = {
  current_page: 1,
  page_size: 10,
  total_pages: 1,
  total_items: 0,
  has_next: false,
  has_previous: false,
  next_page: null,
  previous_page: null,
}

function prettifyLabel(value?: string | null) {
  if (!value) {
    return "N/A"
  }

  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase())
}

function formatProjectDate(value?: string | null) {
  if (!value) {
    return "--"
  }

  const parsedDate = new Date(value)
  if (Number.isNaN(parsedDate.getTime())) {
    return "--"
  }

  return format(parsedDate, "dd, MMMM")
}

function getClientDisplayName(project: Project | null) {
  if (!project) {
    return "Unknown Client"
  }

  return (
    (project.client as any)?.display_name ||
    (project.client as any)?.name ||
    (project as any)?.client_name ||
    project.client?.user_info?.display_name ||
    [project.client?.user_info?.first_name, project.client?.user_info?.last_name]
      .filter(Boolean)
      .join(" ") ||
    project.client?.user_info?.email ||
    "Unknown Client"
  )
}

function getProjectCreator(project: Project | null) {
  if (!project) {
    return "--"
  }

  return (
    project.created_by ||
    project.user?.display_name ||
    [project.user?.first_name, project.user?.last_name].filter(Boolean).join(" ") ||
    project.user?.email ||
    "--"
  )
}

function toLanguageCode(language?: { code?: string; name?: string } | null) {
  if (!language) {
    return "NA"
  }

  if (language.code) {
    return language.code.toUpperCase()
  }

  const initials = language.name
    ?.split(/\s+/)
    .filter(Boolean)
    .map((segment) => segment[0])
    .join("")
    .slice(0, 3)

  return initials?.toUpperCase() || "NA"
}

function getStateBadge(status?: string | null) {
  const normalizedStatus = String(status || "pending").toLowerCase().replace(/_/g, "-")

  if (normalizedStatus === "completed") {
    return {
      label: "Completed",
      containerClass:
        "border-[rgba(4,167,64,0.08)] bg-[rgba(4,167,64,0.08)] text-[#04a740]",
      dotClass: "bg-[#04a740]",
    }
  }

  if (normalizedStatus === "failed" || normalizedStatus === "ai-failed") {
    return {
      label: normalizedStatus === "ai-failed" ? "AI Failed" : "Failed",
      containerClass:
        "border-[rgba(207,73,44,0.12)] bg-[rgba(207,73,44,0.10)] text-[#cf492c]",
      dotClass: "bg-[#cf492c]",
    }
  }

  if (normalizedStatus === "in-progress" || normalizedStatus === "ready") {
    return {
      label: normalizedStatus === "ready" ? "Ready" : "In Progress",
      containerClass:
        "border-[rgba(55,111,240,0.12)] bg-[rgba(55,111,240,0.10)] text-[#376ff0]",
      dotClass: "bg-[#376ff0]",
    }
  }

  if (normalizedStatus === "draft") {
    return {
      label: "Draft",
      containerClass:
        "border-[rgba(8,31,64,0.08)] bg-[rgba(8,31,64,0.05)] text-[rgba(8,31,64,0.72)]",
      dotClass: "bg-[rgba(8,31,64,0.52)]",
    }
  }

  return {
    label: prettifyLabel(normalizedStatus),
    containerClass:
      "border-[rgba(255,141,40,0.16)] bg-[rgba(255,141,40,0.10)] text-[#ff7800]",
    dotClass: "bg-[#ff7800]",
  }
}

function getScoreBadge(qualityScore?: QualityScore | null) {
  if (!qualityScore || qualityScore.score_percent == null) {
    return {
      label: "Not Calculated",
      containerClass:
        "border-[rgba(255,141,40,0.16)] bg-[rgba(255,141,40,0.10)] text-[#ff7800]",
      icon: (
        <img
          src="/exclamation-circle.svg"
          alt=""
          aria-hidden="true"
          className="block size-3 shrink-0"
        />
      ),
    }
  }

  if (qualityScore.is_pass) {
    return {
      label: `${qualityScore.score_percent}%`,
      containerClass:
        "border-[rgba(4,167,64,0.08)] bg-[rgba(4,167,64,0.08)] text-[#04a740]",
      icon: (
        <img
          src="/circle-check.svg"
          alt=""
          aria-hidden="true"
          className="block size-3 shrink-0"
        />
      ),
    }
  }

  return {
    label: `${qualityScore.score_percent}%`,
    containerClass:
      "border-[rgba(207,73,44,0.04)] bg-[rgba(207,73,44,0.10)] text-[#cf492c]",
    icon: (
      <img
        src="/carbon_close.svg"
        alt=""
        aria-hidden="true"
        className="block size-3 shrink-0"
      />
    ),
  }
}

function isDraftJob(
  job: Pick<ProjectJobRow, "is_draft" | "is_fully_configured" | "status" | "overall_status" | "current_stage_status">,
) {
  return (
    job.is_draft === true ||
    job.is_draft === 1 ||
    job.is_draft === "true" ||
    job.is_fully_configured === false ||
    job.status === "draft" ||
    job.overall_status === "draft" ||
    job.current_stage_status === "draft"
  )
}

function mapProjectJob(job: any, statusData?: JobCurrentStatus): ProjectJobRow {
  return {
    id: typeof job.id === "number" ? String(job.id) : String(job.id),
    name: job.name,
    sourceLanguage: job.source_language?.name || "",
    sourceLanguageCode: toLanguageCode(job.source_language),
    targetLanguage: job.target_language?.name || "",
    targetLanguageCode: toLanguageCode(job.target_language),
    stages:
      statusData?.stages ||
      (job.stages || []).map((stage: any) => ({
        ...stage,
        status: stage.status as StageStatus,
      })),
    status:
      (statusData?.status || job.status) as ProjectJobRow["status"],
    overall_status: statusData?.overall_status || job.overall_status,
    current_stage: statusData?.current_stage || job.current_stage,
    current_stage_status: statusData?.current_stage_status || job.current_stage_status,
    progress: statusData?.progress ?? job.progress ?? 0,
    created_by: job.created_by,
    is_draft: job.is_draft,
    is_fully_configured: job.is_fully_configured,
    is_pass: job.is_pass,
    quality_score: job.quality_score,
    project: job.project,
    project_type: job.project_type ?? job.project?.project_type,
  }
}

function mergeProjectJobWithPreviousStatus(
  nextJob: ProjectJobRow,
  previousJob?: ProjectJobRow,
) {
  if (!previousJob) {
    return nextJob
  }

  const isMissingStatusSnapshot =
    !nextJob.current_stage &&
    !nextJob.current_stage_status &&
    !nextJob.overall_status &&
    (!nextJob.stages || nextJob.stages.length === 0)

  return {
    ...nextJob,
    stages: isMissingStatusSnapshot ? previousJob.stages : nextJob.stages,
    overall_status: isMissingStatusSnapshot
      ? previousJob.overall_status
      : nextJob.overall_status,
    current_stage: isMissingStatusSnapshot ? previousJob.current_stage : nextJob.current_stage,
    current_stage_status: isMissingStatusSnapshot
      ? previousJob.current_stage_status
      : nextJob.current_stage_status,
    progress: isMissingStatusSnapshot ? previousJob.progress : nextJob.progress,
  }
}

function mergeProjectJobsWithPreviousStatus(
  nextJobs: ProjectJobRow[],
  previousJobs: ProjectJobRow[],
) {
  const previousJobsById = new Map(previousJobs.map((job) => [job.id, job]))
  return nextJobs.map((job) =>
    mergeProjectJobWithPreviousStatus(job, previousJobsById.get(job.id)),
  )
}

function hasResolvedJobStatus(job: {
  current_stage?: string
  current_stage_status?: string
  stages?: JobCurrentStatus["stages"]
}) {
  return Boolean(job.current_stage || job.current_stage_status || job.stages?.length)
}

function wait(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

function ProjectStatCard({
  label,
  value,
  children,
}: {
  label: string
  value?: string
  children?: React.ReactNode
}) {
  return (
    <div className="flex min-h-[84px] flex-col gap-4 rounded-[12px] border border-[rgba(8,31,64,0.04)] bg-[rgba(8,31,64,0.02)] px-[18px] py-[18px]">
      <p className="text-[11px] font-medium uppercase leading-none tracking-[0.02em] text-[rgba(8,31,64,0.8)]">
        {label}
      </p>
      {children || (
        <p className="text-[15px] font-semibold leading-none text-[#081f40]">{value}</p>
      )}
    </div>
  )
}

function TableRowSkeleton({ hideActions }: { hideActions: boolean }) {
  return (
    <tr className="h-[60px] border-t border-[#eaecef]">
      {!hideActions && (
        <td className="px-5 py-4">
          <Skeleton className="h-4 w-4 rounded-[4px]" />
        </td>
      )}
      <td className="px-5 py-4">
        <Skeleton className="h-4 w-52 rounded-md" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-6 w-20 rounded-full" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-4 w-40 rounded-md" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-6 w-24 rounded-full" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-6 w-24 rounded-full" />
      </td>
      {!hideActions && (
        <td className="px-4 py-4">
          <div className="flex justify-end">
            <Skeleton className="h-8 w-8 rounded-lg" />
          </div>
        </td>
      )}
    </tr>
  )
}

function TableCheckbox({
  checked,
  onClick,
  ariaLabel,
}: {
  checked: boolean
  onClick: () => void
  ariaLabel: string
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={ariaLabel}
      aria-pressed={checked}
      className={cn(
        "inline-flex size-4 items-center justify-center rounded-[4px] border transition-colors",
        checked
          ? "border-[#081f40] bg-[#081f40] text-white"
          : "border-[rgba(8,31,64,0.2)] bg-white text-transparent hover:border-[#081f40]",
      )}
    >
      <Check className="size-3" strokeWidth={2.5} />
    </button>
  )
}

export default function ProjectsDetailPage() {
  const params = useParams()
  const router = useRouter()
  const dispatch = useAppDispatch()
  const queryClient = useQueryClient()
  const currentUser = useAppSelector((state) => state.auth.user)

  const [project, setProject] = useState<Project | null>(null)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [search, setSearch] = useState("")
  const [jobsWithStatus, setJobsWithStatus] = useState<ProjectJobRow[]>([])
  const [editModalOpen, setEditModalOpen] = useState(false)
  const [deleteModalOpen, setDeleteModalOpen] = useState(false)
  const [bulkDeleteModalOpen, setBulkDeleteModalOpen] = useState(false)
  const [aiProcessingModalOpen, setAiProcessingModalOpen] = useState(false)
  const [aiProcessingSubmitting, setAiProcessingSubmitting] = useState(false)
  const [selectedJob, setSelectedJob] = useState<ProjectJobRow | null>(null)
  const [rowSelection, setRowSelection] = useState<Record<string, boolean>>({})
  const [deletingJobIds, setDeletingJobIds] = useState<Set<string>>(new Set())
  const [isHydratingJobStatuses, setIsHydratingJobStatuses] = useState(false)
  const [debouncedSearch] = useDebounce(search, 400)

  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const previousAiStatusRef = useRef<Map<number, string>>(new Map())

  const projectId = Number(params.id)
  const hideRowActions = currentUser?.role === "client"

  const {
    data: jobsData,
    isLoading: jobsLoading,
    isError: jobsError,
  } = useProjectJobList(projectId, {
    search: debouncedSearch,
    page,
    page_size: pageSize,
  })

  const { jobsRaw, pagination } = useMemo(() => {
    const normalizedJobs = Array.isArray(jobsData?.jobs) ? jobsData.jobs : []
    return {
      jobsRaw: normalizedJobs,
      pagination: jobsData?.pagination || DEFAULT_PAGINATION,
    }
  }, [jobsData])

  const jobs = useMemo(() => jobsRaw.map((job) => mapProjectJob(job)), [jobsRaw])

  useEffect(() => {
    setJobsWithStatus((currentJobs) => mergeProjectJobsWithPreviousStatus(jobs, currentJobs))
  }, [jobs])

  useEffect(() => {
    if (!jobsRaw.length) {
      setIsHydratingJobStatuses(false)
      return
    }

    setIsHydratingJobStatuses(jobsRaw.some((job) => !hasResolvedJobStatus(job)))
  }, [jobsRaw])

  const pollCurrentStatus = useCallback(async () => {
    if (!jobsRaw.length) {
      setIsHydratingJobStatuses(false)
      return
    }

    try {
      const jobIds = jobsRaw
        .map((job) => Number(job.id))
        .filter((jobId) => Number.isFinite(jobId))

      if (!jobIds.length) {
        setIsHydratingJobStatuses(false)
        return
      }

      const response = await getJobsCurrentStatus(jobIds)
      if (!response.success || !response.data.length) {
        setIsHydratingJobStatuses(false)
        return
      }

      const updatedJobs = jobsRaw.map((job) => {
        const jobId = Number(job.id)
        const statusData = response.data.find((status) => status.id === jobId)

        if (statusData) {
          const aiProcessingStage = statusData.stages?.find(
            (stage) => stage.name.toLowerCase() === "ai processing",
          )

          if (aiProcessingStage) {
            const currentAiStatus = aiProcessingStage.status?.toLowerCase()
            const previousAiStatus = previousAiStatusRef.current.get(jobId)

            if (previousAiStatus && previousAiStatus !== currentAiStatus) {
            }

            previousAiStatusRef.current.set(jobId, currentAiStatus)
          }
        }

        return mapProjectJob(job, statusData)
      })

      setJobsWithStatus((currentJobs) =>
        mergeProjectJobsWithPreviousStatus(updatedJobs, currentJobs),
      )
    } catch (error) {
      console.error("Error polling job status:", error)
    } finally {
      setIsHydratingJobStatuses(false)
    }
  }, [jobsRaw])

  useEffect(() => {
    pollCurrentStatus()

    intervalRef.current = setInterval(pollCurrentStatus, 5000)

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
      }
    }
  }, [pollCurrentStatus])

  useEffect(() => {
    const fetchProject = async () => {
      if (!params?.id) {
        return
      }

      try {
        const projectData = await getProject(String(params.id))
        setProject(projectData)
        dispatch(setTitle(`Project: ${projectData.project_name}`))
      } catch (error) {
        const message = getErrorMessage(error)
        console.warn("Error fetching project:", message)
        dispatch(setTitle("Project Details"))
      }
    }

    fetchProject()
  }, [dispatch, params.id])

  const displayJobs = jobsWithStatus.length > 0 ? jobsWithStatus : jobs
  const selectedJobs = displayJobs.filter((job) => rowSelection[job.id])
  const selectedJobIds = selectedJobs.map((job) => Number(job.id)).filter(Number.isFinite)
  const hasSelectedRows = selectedJobs.length > 0
  const allRowsSelected = displayJobs.length > 0 && selectedJobs.length === displayJobs.length
  const totalPages = Math.max(1, pagination.total_pages || 1)
  const currentPage = Math.min(Math.max(1, pagination.current_page || 1), totalPages)
  const showPagination = displayJobs.length > 0
  const canDeleteSelectedJobs =
    hasSelectedRows &&
    selectedJobs.every((job) => (job.current_stage_status || job.status) !== "in-progress")
  const canStartAiProcessing =
    hasSelectedRows &&
    selectedJobs.every(
      (job) => job.is_draft !== true && (job.current_stage_status || job.status) !== "in-progress",
    )
  const clientName = getClientDisplayName(project)
  const creatorName = getProjectCreator(project)
  const sourceLanguageLabel = project?.source_languages?.[0]?.name || "--"
  const targetLanguages = project?.target_languages || []
  const visibleTargetLanguages = targetLanguages.slice(0, 4)
  const hiddenTargetLanguageCount = Math.max(targetLanguages.length - visibleTargetLanguages.length, 0)
  const handleBack = () => {
    router.push("/projects")
  }

  useEffect(() => {
    const availableIds = new Set(displayJobs.map((job) => job.id))
    setRowSelection((currentSelection) => {
      const nextSelection = Object.fromEntries(
        Object.entries(currentSelection).filter(([jobId]) => availableIds.has(jobId)),
      )

      const currentKeys = Object.keys(currentSelection).sort().join(",")
      const nextKeys = Object.keys(nextSelection).sort().join(",")

      if (currentKeys === nextKeys) {
        return currentSelection
      }

      return nextSelection
    })
  }, [displayJobs])

  const handleEditSave = async () => {
    try {
      const updatedProjectData = await getProject(String(params.id))
      setProject(updatedProjectData)
    } catch (error) {
      console.error("Error fetching updated project:", error)
    } finally {
      setEditModalOpen(false)
    }
  }

  const handleDeleteClick = (job: ProjectJobRow) => {
    setSelectedJob(job)
    setDeleteModalOpen(true)
  }

  const handleDeleteConfirm = async () => {
    if (!selectedJob) {
      return
    }

    try {
      const response = await deleteJob(Number(selectedJob.id))

      if (!response.success) {
        toast.error(response.message || "Failed to delete job")
        return
      }

      setDeletingJobIds((currentIds) => new Set(currentIds).add(selectedJob.id))
      await wait(160)
      setJobsWithStatus((currentJobs) => currentJobs.filter((job) => job.id !== selectedJob.id))
      setDeletingJobIds((currentIds) => {
        const nextIds = new Set(currentIds)
        nextIds.delete(selectedJob.id)
        return nextIds
      })
      queryClient.invalidateQueries({ queryKey: ["jobList"] })
      queryClient.invalidateQueries({ queryKey: ["projectJobList", projectId] })
      toast.success("Job deleted successfully")
      setDeleteModalOpen(false)
    } catch (error) {
      console.error("Error deleting job:", error)
      toast.error("An unexpected error occurred while deleting the job")
    } finally {
      setSelectedJob(null)
    }
  }

  const handleDeleteModalClose = () => {
    setDeleteModalOpen(false)
    setSelectedJob(null)
  }

  const toggleRowSelection = (jobId: string) => {
    setRowSelection((currentSelection) => ({
      ...currentSelection,
      [jobId]: !currentSelection[jobId],
    }))
  }

  const toggleAllRows = () => {
    if (allRowsSelected) {
      setRowSelection({})
      return
    }

    setRowSelection(
      Object.fromEntries(displayJobs.map((job) => [job.id, true])),
    )
  }

  const clearSelection = () => {
    setRowSelection({})
  }

  const handleBulkDeleteConfirm = async () => {
    if (!selectedJobIds.length) {
      return
    }

    const response = await bulkDeleteJobs(selectedJobIds)

    if (!response.success) {
      toast.error(response.message || "Failed to delete selected jobs")
      return
    }

    const deletedIds = Array.isArray(response.data?.deleted)
      ? response.data.deleted.map((jobId: number) => String(jobId))
      : selectedJobIds.map(String)
    const failedCount = Array.isArray(response.data?.failed) ? response.data.failed.length : 0

    setDeletingJobIds((currentIds) => {
      const nextIds = new Set(currentIds)
      deletedIds.forEach((jobId) => nextIds.add(jobId))
      return nextIds
    })
    await wait(160)
    setJobsWithStatus((currentJobs) => currentJobs.filter((job) => !deletedIds.includes(job.id)))
    setDeletingJobIds((currentIds) => {
      const nextIds = new Set(currentIds)
      deletedIds.forEach((jobId) => nextIds.delete(jobId))
      return nextIds
    })
    clearSelection()
    setBulkDeleteModalOpen(false)
    queryClient.invalidateQueries({ queryKey: ["jobList"] })
    queryClient.invalidateQueries({ queryKey: ["projectJobList", projectId] })

    if (failedCount > 0) {
      toast.success(`${deletedIds.length} job(s) deleted, ${failedCount} failed`)
      return
    }

    toast.success(
      deletedIds.length === 1 ? "Job deleted successfully" : `${deletedIds.length} jobs deleted successfully`,
    )
  }

  const handleStartAiProcessing = () => {
    if (!canStartAiProcessing) {
      toast.error('Jobs that are currently in progress cannot be initiated.')
      return
    }

    setAiProcessingModalOpen(true)
  }

  const handleConfirmAiProcessing = async (orderedJobIds: string[]) => {
    setAiProcessingSubmitting(true)

    try {
      const response = await queueJobsForAiProcessing(
        orderedJobIds.map((jobId) => Number(jobId)).filter(Number.isFinite),
      )

      if (!response.success) {
        toast.error(response.message || "Failed to add jobs to AI processing queue")
        return
      }

      clearSelection()
      setAiProcessingModalOpen(false)
      queryClient.invalidateQueries({ queryKey: ["projectJobList", projectId] })
      pollCurrentStatus()

      toast.success(
        orderedJobIds.length === 1
          ? "Job added to AI processing queue successfully"
          : `${orderedJobIds.length} jobs added to AI processing queue`,
      )
      adjustJobQueueCount(orderedJobIds.length)
      requestJobQueueRefresh()
    } finally {
      setAiProcessingSubmitting(false)
    }
  }

  const handlePaginationChange = (nextPage: number) => {
    setPage(nextPage)
    setPageSize(pagination.page_size || pageSize)
  }

  return (
    <TooltipProvider delayDuration={150}>
    <div className="flex min-h-full flex-col bg-white">
      <div className="border-b border-[rgba(8,31,64,0.06)] bg-white px-5 py-[14px]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-[13px]">
            <button
              type="button"
              onClick={handleBack}
              className="mt-[2px] inline-flex size-6 items-center justify-center rounded-full bg-[#f5f6f8] text-[#081f40] transition-colors hover:bg-[#eceef2]"
              aria-label="Go back"
            >
              <ArrowLeft className="size-4" strokeWidth={1.8} />
            </button>

            {project ? (
              <div className="flex flex-col gap-[6px] pt-[3px]">
                <h1 className="text-[15px] font-semibold leading-none text-[#081f40]">
                  {project.project_name}
                </h1>
                <div className="flex items-center gap-1 text-[12px] leading-none text-[rgba(8,31,64,0.7)]">
                  <span>Clients</span>
                  <ChevronRight className="size-[13px] shrink-0 text-[rgba(8,31,64,0.7)]" strokeWidth={1.8} aria-hidden="true" />
                  <span>{clientName}</span>
                </div>
              </div>
            ) : (
              <div className="flex flex-col gap-[8px] pt-[3px]">
                <Skeleton className="h-[15px] w-48 rounded-md" />
                <div className="flex items-center gap-1">
                  <Skeleton className="h-3 w-10 rounded-md" />
                  <ChevronRight className="size-[13px] shrink-0 text-[rgba(8,31,64,0.7)]" strokeWidth={1.8} aria-hidden="true" />
                  <Skeleton className="h-3 w-28 rounded-md" />
                </div>
              </div>
            )}
          </div>

          {!hideRowActions && (
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditModalOpen(true)}
              className="h-9 rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] px-3 text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)] hover:bg-[#eef1f3]"
            >
              <span className="relative block size-4 shrink-0" aria-hidden="true">
                <img
                  src="/edit.svg"
                  alt=""
                  className="block size-4 shrink-0"
                />
              </span>
              Edit project
            </Button>
          )}
        </div>
      </div>

      <main className="flex-1 overflow-auto bg-white">
        <section className="px-5 pt-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {project ? (
              <>
                <ProjectStatCard label="Created on" value={formatProjectDate(project.created_at)} />
                <ProjectStatCard label="Source language" value={sourceLanguageLabel} />
                <ProjectStatCard label="Target languages">
                  <div className="flex flex-wrap items-center gap-1">
                    {visibleTargetLanguages.length ? (
                      visibleTargetLanguages.map((language) => (
                        <span
                          key={language.id}
                          className="inline-flex items-center rounded-full border border-[rgba(28,51,84,0.06)] bg-white px-[10px] py-[5px] text-[12px] font-medium leading-none text-[#081f40]"
                        >
                          {language.name}
                        </span>
                      ))
                    ) : (
                      <span className="text-[15px] font-semibold leading-none text-[#081f40]">
                        --
                      </span>
                    )}

                    {hiddenTargetLanguageCount > 0 && (
                      <span className="inline-flex items-center rounded-full border border-[rgba(31,170,115,0.16)] bg-[#d8ffef] px-2 py-[2px] text-[12px] font-semibold leading-5 text-[#008450]">
                        +{hiddenTargetLanguageCount}
                      </span>
                    )}
                  </div>
                </ProjectStatCard>
                <ProjectStatCard label="Created by" value={creatorName} />
              </>
            ) : (
              Array.from({ length: 4 }).map((_, index) => (
                <div
                  key={index}
                  className="flex min-h-[84px] flex-col gap-4 rounded-[12px] border border-[rgba(8,31,64,0.04)] bg-[rgba(8,31,64,0.02)] px-[18px] py-[18px]"
                >
                  <Skeleton className="h-3 w-24 rounded-md" />
                  <Skeleton className="h-4 w-28 rounded-md" />
                </div>
              ))
            )}
          </div>
        </section>

        <section className="flex flex-wrap items-center justify-between gap-3 px-6 pt-5">
          {hasSelectedRows && !hideRowActions ? (
            <div className="flex w-full flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={clearSelection}
                className="inline-flex h-9 items-center justify-center rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] px-3 text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)] transition-colors hover:bg-[#eef1f3]"
              >
                Cancel
              </button>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => canDeleteSelectedJobs && setBulkDeleteModalOpen(true)}
                  disabled={!canDeleteSelectedJobs}
                  className={cn(
                    "inline-flex h-9 items-center justify-center gap-2 rounded-[8px] border-[1.3px] px-3 text-[13px] font-medium tracking-[0.5px] transition-colors",
                    canDeleteSelectedJobs
                      ? "border-[#f9ebe8] bg-[#fdf8f7] text-[#cf492c] hover:bg-[#faefed]"
                      : "cursor-not-allowed border-[#f2d8d3] bg-[#fdf8f7] text-[#cf492c]/50",
                  )}
                >
                  <Trash2 className="size-[16px]" strokeWidth={1.8} />
                  Delete
                </button>

                <button
                  type="button"
                  onClick={handleStartAiProcessing}
                  disabled={!canStartAiProcessing}
                  className={cn(
                    "inline-flex h-9 items-center justify-center gap-2 rounded-[8px] pl-[10px] pr-3 text-[13px] font-medium tracking-[0.5px] transition-colors",
                    canStartAiProcessing
                      ? "bg-[#1faa73] text-white hover:bg-[#189a65]"
                      : "cursor-not-allowed bg-[#f7f8f9] text-[rgba(8,31,64,0.35)]",
                  )}
                >
                  <Bot className="size-4" strokeWidth={1.8} />
                  Start AI Processing
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="flex flex-1 flex-wrap items-center gap-2">
                <div className="flex h-9 min-w-[280px] flex-1 items-center rounded-[8px] border border-[#eaecef] bg-white px-[10px] sm:max-w-[320px]">
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    <Search className="size-[18px] text-[rgba(8,31,64,0.45)]" strokeWidth={1.8} />
                    <input
                      value={search}
                      onChange={(event) => {
                        setSearch(event.target.value)
                        setPage(1)
                      }}
                      placeholder="Search job"
                      className="w-full border-0 bg-transparent p-0 text-[13px] leading-[22px] text-[#081f40] placeholder:text-[rgba(8,31,64,0.7)] focus:outline-none focus:ring-0"
                    />
                  </div>
                </div>
              </div>

              {!hideRowActions && (
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    disabled
                    className="inline-flex h-9 cursor-not-allowed items-center justify-center gap-2 rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] px-3 text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.35)]"
                    aria-label="Start AI Processing"
                  >
                    <Bot className="size-4" strokeWidth={1.8} />
                    Start AI Processing
                  </button>

                  <Link
                    href="/projects/[id]/create-job"
                    as={`/projects/${projectId}/create-job`}
                    className="inline-flex h-9 items-center justify-center gap-2 rounded-[8px] bg-[#1faa73] pl-[10px] pr-3 text-[13px] font-medium tracking-[0.5px] text-white transition-colors hover:bg-[#189a65]"
                  >
                    <Plus className="size-[14px]" strokeWidth={2} />
                    Create job
                  </Link>
                </div>
              )}
            </>
          )}
        </section>

        <section className="px-5 py-4">
          <div className="overflow-hidden rounded-[12px] border border-[rgba(28,51,84,0.06)]">
            <div className="overflow-x-auto">
              <table className="min-w-[980px] w-full border-collapse">
                <thead>
                  <tr className="h-[39px] bg-[#f7f8f9]">
                    {!hideRowActions && (
                      <th className="w-[48px] px-5 text-left">
                        <TableCheckbox
                          checked={allRowsSelected}
                          onClick={toggleAllRows}
                          ariaLabel={allRowsSelected ? "Deselect all jobs" : "Select all jobs"}
                        />
                      </th>
                    )}
                    <th className="w-[34%] px-5 text-left text-[12px] font-medium uppercase tracking-[0.02em] text-[rgba(8,31,64,0.7)]">
                      Job
                    </th>
                    <th className="w-[18%] px-5 text-left text-[12px] font-medium uppercase tracking-[0.02em] text-[rgba(8,31,64,0.7)]">
                      Languages
                    </th>
                    <th className="w-[24%] px-5 text-left text-[12px] font-medium uppercase tracking-[0.02em] text-[rgba(8,31,64,0.7)]">
                      Current stage
                    </th>
                    <th className="w-[18%] px-5 text-left text-[12px] font-medium uppercase tracking-[0.02em] text-[rgba(8,31,64,0.7)]">
                      State
                    </th>
                    <th className="w-[12%] px-5 text-left text-[12px] font-medium uppercase tracking-[0.02em] text-[rgba(8,31,64,0.7)]">
                      Score
                    </th>
                    {!hideRowActions && <th className="w-[48px] px-4" />}
                  </tr>
                </thead>

                <tbody>
                  {jobsLoading ? (
                    Array.from({ length: 10 }).map((_, index) => (
                      <TableRowSkeleton key={index} hideActions={hideRowActions} />
                    ))
                  ) : jobsError ? (
                    <tr>
                      <td
                        colSpan={hideRowActions ? 5 : 7}
                        className="px-5 py-10 text-center text-[13px] text-[#cf492c]"
                      >
                        Error loading jobs.
                      </td>
                    </tr>
                  ) : displayJobs.length === 0 ? (
                    <tr>
                      <td
                        colSpan={hideRowActions ? 5 : 7}
                        className="px-5 py-10 text-center text-[13px] text-[rgba(8,31,64,0.64)]"
                      >
                        No jobs found for this project.
                      </td>
                    </tr>
                  ) : (
                    displayJobs.map((job) => {
                      const stateBadge = getStateBadge(job.current_stage_status || job.status)
                      const scoreBadge = getScoreBadge(job.quality_score)
                      const isDraft = isDraftJob(job)
                      const isMqmJob = job.project_type === PROJECT_TYPE.MQM_BOOKS
                      const jobLink = isDraft
                        ? null
                        : isMqmJob
                          ? `/jobs/${job.id}?job=mqm`
                          : `/jobs/${job.id}`
                      const canDelete = job.current_stage_status !== "in-progress"
                      const isSelected = rowSelection[job.id] === true
                      const isDeleting = deletingJobIds.has(job.id)

                      return (
                        <tr
                          key={job.id}
                          className={cn(
                            "group h-[60px] border-t border-[#eaecef] transition-all duration-150",
                            isDeleting && "pointer-events-none translate-y-1 opacity-0",
                            isSelected ? "bg-[#f5f8ff]" : "bg-white hover:bg-[#f4faf7]",
                          )}
                        >
                          {!hideRowActions && (
                            <td className="px-5 py-4">
                              <TableCheckbox
                                checked={isSelected}
                                onClick={() => toggleRowSelection(job.id)}
                                ariaLabel={`${isSelected ? "Deselect" : "Select"} ${job.name}`}
                              />
                            </td>
                          )}
                          <td className="px-5 py-4">
                            {jobLink ? (
                              <Link
                                href={jobLink}
                                className="block truncate text-[13px] font-medium leading-none text-[#081f40] transition-colors hover:text-[#1faa73]"
                              >
                                {job.name}
                              </Link>
                            ) : (
                              <span className="block truncate text-[13px] font-medium leading-none text-[#081f40]">
                                {job.name}
                              </span>
                            )}
                          </td>

                          <td className="px-5 py-4">
                            <span className="inline-flex items-center rounded-full border border-[rgba(28,51,84,0.02)] bg-[rgba(28,51,84,0.03)] px-[10px] py-[5px] text-[11px] font-medium leading-none text-[rgba(8,31,64,0.7)]">
                              {job.sourceLanguageCode} <span className="mx-1 text-[rgba(8,31,64,0.4)]">→</span>{" "}
                              {job.targetLanguageCode}
                            </span>
                          </td>

                          <td className="px-5 py-4">
                            {isHydratingJobStatuses && !job.current_stage ? (
                              <Skeleton className="h-4 w-28 rounded-md" />
                            ) : (
                              <span className="truncate text-[13px] leading-none text-[#081f40]">
                                {prettifyLabel(job.current_stage)}
                              </span>
                            )}
                          </td>

                          <td className="px-5 py-4">
                            <span
                              className={cn(
                                "inline-flex h-[22px] items-center gap-1 rounded-full border px-2 text-[12px] font-medium leading-4",
                                stateBadge.containerClass,
                              )}
                            >
                              <span
                                className={cn("size-[6px] rounded-full", stateBadge.dotClass)}
                                aria-hidden="true"
                              />
                              {stateBadge.label}
                            </span>
                          </td>

                          <td className="px-5 py-4 whitespace-nowrap">
                            <span
                              className={cn(
                                "inline-flex h-[22px] items-center gap-1 whitespace-nowrap rounded-full border px-2 py-[2px] text-[12px] font-medium leading-4 tracking-[0px]",
                                scoreBadge.containerClass,
                              )}
                            >
                              {scoreBadge.icon}
                              {scoreBadge.label}
                            </span>
                          </td>

                          {!hideRowActions && (
                            <td className="px-4 py-4">
                              <div className="flex justify-end">
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <button
                                      type="button"
                                      onClick={() => handleDeleteClick(job)}
                                      disabled={!canDelete}
                                      className={cn(
                                        "invisible inline-flex size-7 items-center justify-center rounded-lg border border-transparent text-[#344054] opacity-0 transition-all duration-150 group-hover:visible group-hover:opacity-100 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:text-[#344054] hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]",
                                        !canDelete &&
                                          "group-hover:opacity-40 cursor-not-allowed hover:border-transparent hover:bg-transparent hover:text-[#344054] hover:shadow-none",
                                      )}
                                      aria-label={`Delete ${job.name}`}
                                    >
                                      <Trash2 className="size-[15px]" strokeWidth={1.8} />
                                    </button>
                                  </TooltipTrigger>
                                  <TooltipContent
                                    side="top"
                                    sideOffset={8}
                                    className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
                                  >
                                    {canDelete ? "Delete" : "Cannot delete a job in progress"}
                                    <TooltipArrow className="fill-[#262626]" />
                                  </TooltipContent>
                                </Tooltip>
                              </div>
                            </td>
                          )}
                        </tr>
                      )
                    })
                  )}
                </tbody>
              </table>
            </div>

            {showPagination && (
              <div
                className="flex items-center justify-center gap-2 bg-white px-5 py-4"
                style={{ borderTop: "1px solid rgba(28,51,84,0.06)" }}
              >
                <Pagination>
                  <PaginationContent>
                    <PaginationItem>
                      <PaginationFirst
                        onClick={() => handlePaginationChange(1)}
                        disabled={currentPage === 1}
                      />
                    </PaginationItem>
                    <PaginationItem>
                      <PaginationPrevious
                        onClick={() => handlePaginationChange(currentPage - 1)}
                        disabled={currentPage === 1}
                      />
                    </PaginationItem>
                    {Array.from({ length: totalPages }, (_, index) => index + 1).map(
                      (pageNumber) => (
                        <PaginationItem key={pageNumber}>
                          <PaginationLink
                            isActive={pageNumber === currentPage}
                            onClick={() => handlePaginationChange(pageNumber)}
                          >
                            {pageNumber}
                          </PaginationLink>
                        </PaginationItem>
                      ),
                    )}
                    <PaginationItem>
                      <PaginationNext
                        onClick={() => handlePaginationChange(currentPage + 1)}
                        disabled={currentPage === totalPages}
                      />
                    </PaginationItem>
                    <PaginationItem>
                      <PaginationLast
                        onClick={() => handlePaginationChange(totalPages)}
                        disabled={currentPage === totalPages}
                      />
                    </PaginationItem>
                  </PaginationContent>
                </Pagination>
              </div>
            )}
          </div>
        </section>
      </main>

      <EditModal
        isOpen={editModalOpen}
        onClose={() => setEditModalOpen(false)}
        onSave={handleEditSave}
        data={project}
      />

      <ConfirmationModal
        isOpen={deleteModalOpen}
        onClose={handleDeleteModalClose}
        onConfirm={handleDeleteConfirm}
        title="Delete job"
        message={selectedJob ? `Delete "${selectedJob.name}"? This action cannot be undone.` : ""}
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
      />

      <BulkDeleteModal
        isOpen={bulkDeleteModalOpen}
        onClose={() => setBulkDeleteModalOpen(false)}
        onConfirm={handleBulkDeleteConfirm}
        title="Delete jobs"
        message={`Are you sure you want to delete ${selectedJobs.length} job${selectedJobs.length === 1 ? "" : "s"}?`}
        subMessage="This action cannot be undone."
        confirmText="Delete"
        cancelText="Cancel"
        variant="danger"
      />

      <AIProcessingModal
        isOpen={aiProcessingModalOpen}
        onClose={() => {
          if (!aiProcessingSubmitting) {
            setAiProcessingModalOpen(false)
          }
        }}
        selectedJobs={selectedJobs.map((job) => ({
          id: job.id,
          name: job.name,
          sourceLanguage: job.sourceLanguage,
          targetLanguage: job.targetLanguage,
          language: `${job.sourceLanguageCode} → ${job.targetLanguageCode}`,
        }))}
        onConfirm={handleConfirmAiProcessing}
        isSubmitting={aiProcessingSubmitting}
      />
    </div>
    </TooltipProvider>
  )
}
