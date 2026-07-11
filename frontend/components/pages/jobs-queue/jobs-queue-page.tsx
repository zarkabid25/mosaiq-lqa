"use client"

import { useState, useEffect, useMemo, useRef } from "react"
import Image from "next/image"
import { useRouter } from "next/navigation"
import { X, Pause, Play, AlertCircle, ArrowLeft, Search, Loader2 } from "lucide-react"
import { AiFailedConfigModal } from "@/components/jobs/ai-failed-config-modal"
import {
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationLink,
  PaginationFirst,
  PaginationLast,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination"
import { Input } from "@/components/ui/input"
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { ConfirmationModal } from "@/components/users/enhanced-users-table/confirmation-modal"
import { apiRequest } from "@/services/api"
import type { JobAgentConfigPayload } from "@/services/jobService"
import { toast } from "@/lib/toast"
import { JobsQueueTableSkeleton } from "@/components/pages/sidebar-page-skeletons"
import {
  adjustJobQueueCount,
  emitJobQueueCountUpdated,
  requestJobQueueRefresh,
} from "@/lib/job-queue-events"

interface QueueJobAgentSnapshot {
  completed?: number
  total?: number
  model_name?: string | null
}

interface QueueJobAgentProgress {
  label: string
  modelName: string | null
  completed: number
  total: number
  progress: number
  isDisabled: boolean
}

interface QueueJob {
  id: number
  jobName: string
  projectName: string
  companyName?: string
  createdBy: string
  segments: { completed: number; total: number }
  estimatedTime: string | null
  progress: number
  status: "running" | "pending" | "paused" | "failed"
  position: number
  queueEntryId?: number
  language?: string
  sourceLanguage?: string
  targetLanguage?: string
  startedAt?: string
  failureReason?: string | null
  failureModel?: string | null
  agentProgress?: QueueJobAgentProgress[]
}

type QueueJobStatus = QueueJob["status"]

interface AiTaskStatusResponse {
  status?: string | null
  progress_percentage?: number | null
  percentage?: number | null
  total_segments?: number | null
  processed_segments?: number | null
  completed_segments?: number | null
  remaining_segments?: number | null
  pending_segments?: number | null
  celery_state?: string | null
}

interface CurrentProcessing {
  job_id?: number
  job_name?: string
  project_name?: string
  started_at?: string
  position?: number
  total_segments?: number
  completed_segments?: number
  pending_segments?: number
  percentage?: number
  eta_minutes?: number | null
  language?: string | null
  language_pair?: string | null
  source_language?: string
  target_language?: string
  ai_processing_status?: string | null
  ai_failure_reason?: string | null
  ai_failure_model?: string | null
  agent1?: QueueJobAgentSnapshot | null
  agent2?: QueueJobAgentSnapshot | null
  [key: string]: unknown
}

interface PendingJob {
  job_id: number
  job_name: string
  project_name: string
  priority: number
  position: number
  created_at: string
  queue_entry_id: number
  total_segments: number
  language?: string | null
  language_pair?: string | null
  source_language?: string
  target_language?: string
  agent1?: QueueJobAgentSnapshot | null
  agent2?: QueueJobAgentSnapshot | null
}

interface PausedJob {
  job_id: number
  job_name: string
  project_name: string
  position?: number
  total_segments?: number
  completed_segments?: number
  pending_segments?: number
  percentage?: number
  eta_minutes?: number | null
  language?: string | null
  language_pair?: string | null
  source_language?: string
  target_language?: string
  ai_processing_status?: string | null
  ai_failure_reason?: string | null
  ai_failure_model?: string | null
  agent1?: QueueJobAgentSnapshot | null
  agent2?: QueueJobAgentSnapshot | null
}

interface QueueStatusResponse {
  success: boolean
  queue_status: {
    total_pending: number
    total_processing: number
    total_completed: number
    total_failed: number
    current_processing: CurrentProcessing | null
    next_in_queue: number
  }
  pending_jobs: PendingJob[]
  paused_jobs?: PausedJob[]
}

const PAGE_SIZE = 10

const queueActionTooltipClass =
  "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"

function getAiFailureReason(currentProcessing?: CurrentProcessing | null) {
  if (!currentProcessing) {
    return null
  }

  const candidates = [
    currentProcessing.ai_failure_reason,
    currentProcessing["ai_failure__reason"],
    currentProcessing["failure_reason"],
    currentProcessing["reason"],
  ]

  const reason = candidates.find(
    (candidate) => typeof candidate === "string" && candidate.trim().length > 0,
  )

  return typeof reason === "string" ? reason : null
}

function isFailedCurrentProcessing(currentProcessing?: CurrentProcessing | null) {
  const normalizedStatus = String(currentProcessing?.ai_processing_status || "")
    .toLowerCase()
    .replace(/_/g, "-")

  return normalizedStatus === "model-failed"
}

function isPausedCurrentProcessing(currentProcessing?: CurrentProcessing | null) {
  const normalizedStatus = String(currentProcessing?.ai_processing_status || "")
    .toLowerCase()
    .replace(/_/g, "-")

  return normalizedStatus === "paused"
}

function normalizeTaskStatus(status?: string | null): QueueJobStatus | "completed" | "cancelled" | "unknown" {
  const normalizedStatus = String(status || "")
    .toLowerCase()
    .replace(/_/g, "-")

  if (normalizedStatus === "running" || normalizedStatus === "pending" || normalizedStatus === "paused" || normalizedStatus === "failed") {
    return normalizedStatus
  }

  if (normalizedStatus === "model-failed") {
    return "failed"
  }

  if (normalizedStatus === "completed" || normalizedStatus === "cancelled") {
    return normalizedStatus
  }

  return "unknown"
}

function getFailedAgent(failureReason?: string | null): "ai1" | "ai2" {
  const normalizedReason = String(failureReason || "").toLowerCase()

  if (normalizedReason.includes("agent-2") || normalizedReason.includes("agent 2")) {
    return "ai2"
  }

  return "ai1"
}

function getPayloadAgentKey(failedAgent: "ai1" | "ai2"): "agent1" | "agent2" {
  return failedAgent === "ai1" ? "agent1" : "agent2"
}

function areQueueJobsEqual(prevJobs: QueueJob[], nextJobs: QueueJob[]) {
  if (prevJobs.length !== nextJobs.length) return false

  return prevJobs.every((prevJob, index) => {
    const nextJob = nextJobs[index]
    const prevAgents = prevJob.agentProgress || []
    const nextAgents = nextJob.agentProgress || []
    const areAgentsEqual =
      prevAgents.length === nextAgents.length &&
      prevAgents.every((prevAgent, agentIndex) => {
        const nextAgent = nextAgents[agentIndex]

        return (
          prevAgent.label === nextAgent?.label &&
          prevAgent.modelName === nextAgent?.modelName &&
          prevAgent.completed === nextAgent?.completed &&
          prevAgent.total === nextAgent?.total &&
          prevAgent.progress === nextAgent?.progress
        )
      })

    return (
      prevJob.id === nextJob.id &&
      prevJob.jobName === nextJob.jobName &&
      prevJob.projectName === nextJob.projectName &&
      prevJob.companyName === nextJob.companyName &&
      prevJob.createdBy === nextJob.createdBy &&
      prevJob.segments.completed === nextJob.segments.completed &&
      prevJob.segments.total === nextJob.segments.total &&
      prevJob.estimatedTime === nextJob.estimatedTime &&
      prevJob.progress === nextJob.progress &&
      prevJob.status === nextJob.status &&
      prevJob.position === nextJob.position &&
      prevJob.queueEntryId === nextJob.queueEntryId &&
      prevJob.language === nextJob.language &&
      prevJob.sourceLanguage === nextJob.sourceLanguage &&
      prevJob.targetLanguage === nextJob.targetLanguage &&
      prevJob.startedAt === nextJob.startedAt &&
      prevJob.failureReason === nextJob.failureReason &&
      prevJob.failureModel === nextJob.failureModel &&
      areAgentsEqual
    )
  })
}

function formatEta(minutes: number): string {
  if (minutes < 60) return `${minutes} min`
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m > 0 ? `${h}h ${m}m` : `${h}h`
}

function formatStartedAt(dateStr: string): string {
  try {
    const d = new Date(dateStr)
    return `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`
  } catch {
    return "—"
  }
}

function getLanguageParts({
  language,
  languagePair,
  sourceLanguage,
  targetLanguage,
}: {
  language?: string | null
  languagePair?: string | null
  sourceLanguage?: string | null
  targetLanguage?: string | null
}) {
  const singleLanguage =
    typeof language === "string" && language.trim().length > 0
      ? language.trim()
      : typeof languagePair === "string" && languagePair.trim().length > 0
        ? languagePair.trim()
        : undefined

  return {
    language: singleLanguage,
    sourceLanguage: sourceLanguage || undefined,
    targetLanguage: targetLanguage || undefined,
  }
}

function getAgentProgressValue(completed: number, total: number) {
  if (total <= 0) return 0

  return Math.max(0, Math.min(100, Math.round((completed / total) * 100)))
}

function normalizeModelName(modelName?: string | null): string | null {
  if (typeof modelName !== "string") return null
  const trimmed = modelName.trim()
  return trimmed.length > 0 ? trimmed : null
}

function getQueueJobAgents({
  agent1,
  agent2,
}: {
  agent1?: QueueJobAgentSnapshot | null
  agent2?: QueueJobAgentSnapshot | null
}): QueueJobAgentProgress[] {
  const normalizedAgent1 = {
    completed: Number(agent1?.completed) || 0,
    total: Number(agent1?.total) || 0,
    modelName: normalizeModelName(agent1?.model_name),
  }
  const normalizedAgent2 = {
    completed: Number(agent2?.completed) || 0,
    total: Number(agent2?.total) || 0,
    modelName: normalizeModelName(agent2?.model_name),
  }

  return [
    {
      label: "Agent 1",
      modelName: normalizedAgent1.modelName,
      completed: normalizedAgent1.completed,
      total: normalizedAgent1.total,
      progress: getAgentProgressValue(normalizedAgent1.completed, normalizedAgent1.total),
      isDisabled: normalizedAgent1.total <= 0,
    },
    {
      label: "Agent 2",
      modelName: normalizedAgent2.modelName,
      completed: normalizedAgent2.completed,
      total: normalizedAgent2.total,
      progress: getAgentProgressValue(normalizedAgent2.completed, normalizedAgent2.total),
      isDisabled: normalizedAgent2.total <= 0,
    },
  ]
}

function getQueueBadgeCount(response?: QueueStatusResponse | null) {
  if (!response?.success) return 0

  return (
    Number(response.queue_status?.total_pending || 0) +
    Number(response.queue_status?.total_processing || 0)
  )
}

const JOB_QUEUE_TABLE_GRID =
  "grid-cols-[60px_minmax(0,2.2fr)_380px_120px_96px_84px_56px] lg:grid-cols-[72px_minmax(0,2.45fr)_420px_136px_104px_92px_64px] xl:grid-cols-[84px_minmax(0,2.7fr)_460px_152px_112px_100px_72px]"
const JOB_QUEUE_TABLE_GAP = "gap-x-3 lg:gap-x-4 xl:gap-x-5"

function LanguagePill({
  language,
  source,
  target,
  isProcessing,
}: {
  language?: string
  source?: string
  target?: string
  isProcessing?: boolean
}) {
  const text = language || [source || "EN", target || "—"].join(" → ")
  return (
    <span
      className={`inline-flex max-w-full items-center truncate rounded-full px-[10px] py-[5px] text-[11px] font-medium whitespace-nowrap ${isProcessing
        ? "bg-white border border-[rgba(28,51,84,0.02)] text-[#413300]"
        : "bg-[rgba(28,51,84,0.03)] border border-[rgba(28,51,84,0.02)] text-[rgba(8,31,64,0.7)]"
        }`}
    >
      {text}
    </span>
  )
}

function JobQueueTableRow({
  job,
  positionLabel,
  onCancel,
  onPause,
  onResume,
  onRetry,
  isStopLoading = false,
}: {
  job: QueueJob
  positionLabel: string
  onCancel?: (jobId: number) => void
  onPause?: (jobId: number) => void
  onResume?: (jobId: number) => void
  onRetry?: (job: QueueJob) => void
  isStopLoading?: boolean
}) {
  const isProcessing = job.status === "running"
  const isPaused = job.status === "paused"
  const isWaiting = job.status === "pending"
  const isFailed = job.status === "failed"
  const isStopping = isProcessing && isStopLoading
  const hasAgentProgress = (isProcessing || isPaused) && (job.agentProgress?.length || 0) > 0
  const statusTextColor = isProcessing ? "text-[#413300]" : "text-[#081f40]"
  const statusSubtleTextColor = isProcessing ? "text-[#413300]/80" : "text-[#081f40]/80"
  const statusTrackColor = isProcessing
    ? "bg-[rgba(8,31,64,0.1)]"
    : "bg-[rgba(8,31,64,0.08)]"
  const statusBarColor = isProcessing ? "bg-[#081f40]" : "bg-[#081f40]"
  const activeAgentLabel = (() => {
    const agent1 = job.agentProgress?.[0]
    const agent2 = job.agentProgress?.[1]
    const isAgent2Active = Boolean(agent2 && agent2.total > 0 && agent2.completed < agent2.total)
    const isAgent1Active = Boolean(agent1 && agent1.completed < agent1.total)

    if (isAgent2Active) return "Agent 2"
    if (isAgent1Active) return "Agent 1"
    return null
  })()

  const rowBg = isFailed
    ? "bg-[#fff5f3]"
    : isProcessing
      ? "bg-[#fffaea]"
      : isWaiting && job.position % 2 === 0
      ? "bg-[#f2faf7]"
      : "bg-white"

  return (
    <div
      className={`group grid min-h-[60px] items-stretch border-b border-[#f1f3f5] px-4 transition-colors hover:opacity-95 lg:px-5 ${JOB_QUEUE_TABLE_GRID} ${JOB_QUEUE_TABLE_GAP} ${rowBg} ${hasAgentProgress ? "py-3" : ""}`}
    >
      {/* Position */}
      <div className="flex h-full min-w-0 items-center">
        <span
          className={`text-[13px] font-medium whitespace-nowrap ${isFailed ? "text-[#7a2f1d]" : isProcessing ? "text-[#413300]" : "text-[#081f40]"
            }`}
        >
          {positionLabel}
        </span>
      </div>

      {/* Job Title */}
      <div className="flex min-w-0 items-center">
        <span
          className={`truncate text-[13px] font-medium whitespace-nowrap ${isFailed ? "text-[#7a2f1d]" : isProcessing ? "text-[#413300]" : "text-[#081f40]"
            }`}
        >
          {job.jobName}
        </span>
      </div>

      {/* Status */}
      <div className="flex h-full min-w-0 flex-col justify-center gap-1 pr-2 lg:pr-3">
        {isFailed ? (
          <>
            <div className="flex items-center gap-1.5">
              <AlertCircle className="h-3.5 w-3.5 shrink-0 text-[#cf492c]" />
              <span className="text-[13px] text-[#cf492c]">Model failed</span>
            </div>
            <span
              className="truncate text-[12px] text-[#cf492c]/80"
              title={job.failureReason || "No failure reason returned"}
            >
              {job.failureReason || "No failure reason returned"}
            </span>
          </>
        ) : (isProcessing || isPaused) ? hasAgentProgress ? (
          <div className="flex flex-col gap-2">
            {job.agentProgress?.map((agent) => {
              const labelSuffix = agent.modelName ? ` · ${agent.modelName}` : ""
              const labelText = `${agent.label}${labelSuffix}`

              return (
                <div
                  key={agent.label}
                  className="grid grid-cols-[minmax(0,1fr)_56px_64px] items-center gap-2 lg:grid-cols-[minmax(0,1fr)_60px_72px]"
                >
                  <span
                    className={`truncate text-[13px] ${statusTextColor}`}
                    title={labelText}
                  >
                    <span className="font-semibold">{agent.label}</span>
                    {labelSuffix}
                  </span>
                  <span
                    className={`min-w-0 text-right text-[13px] font-medium tabular-nums ${
                      agent.isDisabled ? statusSubtleTextColor : statusTextColor
                    }`}
                  >
                    {agent.completed}/{agent.total}
                  </span>
                  <div className="relative min-w-0">
                    <div className={`h-1 w-full overflow-hidden rounded-full ${agent.isDisabled ? "bg-[rgba(8,31,64,0.12)]" : statusTrackColor}`}>
                      <div
                        className={`h-full rounded-full transition-all ${agent.isDisabled ? "bg-[rgba(8,31,64,0.18)]" : statusBarColor}`}
                        style={{ width: `${agent.progress}%` }}
                      />
                    </div>
                    {isPaused && activeAgentLabel === agent.label && (
                      <AlertCircle className="absolute right-0 top-1/2 h-3 w-3 -translate-y-1/2 translate-x-4 text-amber-500 fill-amber-500" />
                    )}
                  </div>
                </div>
              )
            })}
            {isStopping && (
              <span className={`text-[12px] ${statusSubtleTextColor}`}>Stopping...</span>
            )}
          </div>
        ) : (
          <>
            <span className="text-[13px] text-[#413300]">
              {isStopping
                ? "Stopping..."
                : `${job.segments.completed} / ${job.segments.total} segments`}
            </span>
            <div className="h-1 w-[120px] overflow-hidden rounded-full bg-[rgba(8,31,64,0.1)]">
              <div
                className="h-full bg-[#081f40] rounded-full transition-all"
                style={{
                  width: `${job.progress}%`,
                }}
              />
            </div>
          </>
        ) : (
          <div className="flex items-center gap-1">
            <span className="text-[13px] text-[#081f40]">Waiting</span>
          </div>
        )}
      </div>

      {/* Project */}
      <div className="flex min-w-0 flex-col justify-center gap-0.5">
        <span
          className={`text-[13px] font-medium truncate ${isFailed ? "text-[#7a2f1d]" : isProcessing ? "text-[#413300]" : "text-[#081f40]"
            }`}
        >
          {job.projectName}
        </span>
        <span
          className={`text-[12px] truncate ${isFailed ? "text-[#7a2f1d]/80" : isProcessing ? "text-[#413300]/80" : "text-[rgba(8,31,64,0.7)]"
            }`}
        >
          {job.companyName || job.createdBy || "—"}
        </span>
      </div>

      {/* Language */}
      <div className="flex h-full min-w-0 items-center">
        <LanguagePill
          language={job.language}
          source={job.sourceLanguage}
          target={job.targetLanguage}
          isProcessing={isProcessing}
        />
      </div>

      {/* ETA */}
      <div className="flex min-w-0 flex-col justify-center gap-0.5">
        {isFailed ? (
          <span className="text-[13px] text-[#7a2f1d]">Needs new model selection</span>
        ) : isProcessing && job.startedAt ? (
          <>
            <span className="truncate text-[13px] font-medium text-[#413300]">
              {job.estimatedTime || "—"}
            </span>
            <span className="truncate text-[12px] text-[#413300]">
              Started at: {formatStartedAt(job.startedAt)}
            </span>
          </>
        ) : (
          <span className="truncate text-[13px] text-[#081f40]">
            {isPaused ? "—" : job.estimatedTime || "—"}
          </span>
        )}
      </div>

      {/* Actions */}
      <div className="flex min-w-0 items-center justify-end gap-2 lg:gap-3">
        {isFailed && (
          <button
            onClick={() => onRetry?.(job)}
            className="inline-flex h-8 items-center justify-center rounded-[8px] bg-[#cf492c] px-3 text-[12px] font-medium text-white transition-colors hover:bg-[#b53f25]"
            aria-label="Retry job"
          >
            Retry
          </button>
        )}
        {isProcessing && (
          <>
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={() => onCancel?.(job.id)}
                  className="text-[#081f40]/70 hover:text-[#081f40] transition-colors p-1"
                  aria-label="Cancel job"
                >
                  <X className="h-4 w-4" />
                </button>
              </TooltipTrigger>
              <TooltipContent side="top" sideOffset={8} className={queueActionTooltipClass}>
                Cancel
                <TooltipArrow className="fill-[#262626]" />
              </TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={() => onPause?.(job.id)}
                  disabled={isStopLoading}
                  className="text-[#081f40]/70 hover:text-[#081f40] transition-colors p-1 disabled:cursor-not-allowed disabled:opacity-70"
                  aria-label="Stop job"
                >
                  {isStopLoading ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Pause className="h-4 w-4" />
                  )}
                </button>
              </TooltipTrigger>
              <TooltipContent side="top" sideOffset={8} className={queueActionTooltipClass}>
                Pause
                <TooltipArrow className="fill-[#262626]" />
              </TooltipContent>
            </Tooltip>
          </>
        )}
        {isPaused && (
          <>
            {job.failureReason && (
              <span
                className="inline-flex items-center gap-1 text-[11px] text-amber-600 max-w-[80px] truncate"
                title={job.failureReason}
              >
                <AlertCircle className="h-3 w-3 shrink-0" />
              </span>
            )}
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={() => onCancel?.(job.id)}
                  className="text-[#081f40]/70 hover:text-[#081f40] transition-colors p-1"
                  aria-label="Cancel job"
                >
                  <X className="h-4 w-4" />
                </button>
              </TooltipTrigger>
              <TooltipContent side="top" sideOffset={8} className={queueActionTooltipClass}>
                Cancel
                <TooltipArrow className="fill-[#262626]" />
              </TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  onClick={() => onResume?.(job.id)}
                  className="text-[#081f40]/70 hover:text-[#081f40] transition-colors p-1"
                  aria-label="Resume job"
                >
                  <Play className="h-4 w-4" />
                </button>
              </TooltipTrigger>
              <TooltipContent side="top" sideOffset={8} className={queueActionTooltipClass}>
                Resume
                <TooltipArrow className="fill-[#262626]" />
              </TooltipContent>
            </Tooltip>
          </>
        )}
        {isWaiting && (
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                onClick={() => onCancel?.(job.id)}
                className="text-[#081f40]/70 hover:text-[#081f40] transition-colors p-1 opacity-0 group-hover:opacity-100"
                aria-label="Cancel job"
              >
                <X className="h-4 w-4" />
              </button>
            </TooltipTrigger>
            <TooltipContent side="top" sideOffset={8} className={queueActionTooltipClass}>
              Cancel
              <TooltipArrow className="fill-[#262626]" />
            </TooltipContent>
          </Tooltip>
        )}
      </div>
    </div>
  )
}

export default function JobsQueuePage() {
  const router = useRouter()
  const [queueJobs, setQueueJobs] = useState<QueueJob[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [cancelModalOpen, setCancelModalOpen] = useState(false)
  const [jobToCancel, setJobToCancel] = useState<QueueJob | null>(null)
  const [failedJobToRetry, setFailedJobToRetry] = useState<QueueJob | null>(null)
  const [retryModalOpen, setRetryModalOpen] = useState(false)
  const [isRetrySubmitting, setIsRetrySubmitting] = useState(false)
  const [stopRequestPendingJobIds, setStopRequestPendingJobIds] = useState<Set<number>>(new Set())
  const [stopStatusPendingJobIds, setStopStatusPendingJobIds] = useState<Set<number>>(new Set())
  const [currentPage, setCurrentPage] = useState(1)
  const [searchQuery, setSearchQuery] = useState("")
  const isPollingRef = useRef(false)
  const lastCurrentProcessingRef = useRef<CurrentProcessing | null>(null)

  const fetchQueueStatus = async ({ showLoading = false }: { showLoading?: boolean } = {}) => {
    if (isPollingRef.current) return

    isPollingRef.current = true

    try {
      if (showLoading) {
        setIsLoading(true)
      }

      const response: QueueStatusResponse = await apiRequest(
        "/jobs/ai-processing/queue/status/",
        "GET"
      )

      if (response.success && response.queue_status) {
        emitJobQueueCountUpdated(getQueueBadgeCount(response))
        const jobs: QueueJob[] = []
        const currentProcessing = response.queue_status.current_processing

        if (currentProcessing) {
          const mergedCurrentJob = {
            ...(lastCurrentProcessingRef.current || {}),
            ...currentProcessing,
          } as CurrentProcessing
          const hasJobIdentity = typeof mergedCurrentJob.job_id === "number"
          const isFailed = isFailedCurrentProcessing(currentProcessing)
          const isPaused = isPausedCurrentProcessing(currentProcessing)

          if (hasJobIdentity) {
            lastCurrentProcessingRef.current = mergedCurrentJob
            const languageParts = getLanguageParts({
              language:
                typeof mergedCurrentJob.language === "string"
                  ? mergedCurrentJob.language
                  : null,
              languagePair:
                typeof mergedCurrentJob.language_pair === "string"
                  ? mergedCurrentJob.language_pair
                  : null,
              sourceLanguage: mergedCurrentJob.source_language,
              targetLanguage: mergedCurrentJob.target_language,
            })

            jobs.push({
              id: mergedCurrentJob.job_id as number,
              jobName: mergedCurrentJob.job_name || "Unknown job",
              projectName: mergedCurrentJob.project_name || "Unknown project",
              createdBy: "Admin",
              segments: {
                completed: mergedCurrentJob.completed_segments || 0,
                total: mergedCurrentJob.total_segments || 0,
              },
              estimatedTime:
                typeof mergedCurrentJob.eta_minutes === "number"
                  ? formatEta(mergedCurrentJob.eta_minutes)
                  : null,
              progress: mergedCurrentJob.percentage || 0,
              status: isFailed ? "failed" : isPaused ? "paused" : "running",
              position: mergedCurrentJob.position || 1,
              language: languageParts.language,
              sourceLanguage: languageParts.sourceLanguage,
              targetLanguage: languageParts.targetLanguage,
              startedAt: mergedCurrentJob.started_at,
              failureReason: isFailed ? getAiFailureReason(currentProcessing) : null,
              failureModel:
                isFailed && typeof currentProcessing.ai_failure_model === "string"
                  ? currentProcessing.ai_failure_model
                  : null,
              agentProgress: getQueueJobAgents({
                agent1: mergedCurrentJob.agent1,
                agent2: mergedCurrentJob.agent2,
              }),
            })
          }
        } else {
          lastCurrentProcessingRef.current = null
        }

        ; (response.pending_jobs || []).forEach((pendingJob, idx) => {
          const etaMinutes = Math.ceil(pendingJob.total_segments * 0.2)
          const languageParts = getLanguageParts({
            language: pendingJob.language,
            languagePair: pendingJob.language_pair,
            sourceLanguage: pendingJob.source_language,
            targetLanguage: pendingJob.target_language,
          })
          jobs.push({
            id: pendingJob.job_id,
            jobName: pendingJob.job_name,
            projectName: pendingJob.project_name,
            createdBy: "Admin",
            segments: {
              completed: 0,
              total: pendingJob.total_segments,
            },
            estimatedTime: formatEta(etaMinutes),
            progress: 0,
            status: "pending",
            position: pendingJob.position || idx + 2,
            queueEntryId: pendingJob.queue_entry_id,
            language: languageParts.language,
            sourceLanguage: languageParts.sourceLanguage,
            targetLanguage: languageParts.targetLanguage,
          })
        })

        ; (response.paused_jobs || []).forEach((pausedJob) => {
          const languageParts = getLanguageParts({
            language: pausedJob.language,
            languagePair: pausedJob.language_pair,
            sourceLanguage: pausedJob.source_language,
            targetLanguage: pausedJob.target_language,
          })

          const isModelFailed = pausedJob.ai_processing_status === "model_failed"

          jobs.push({
            id: pausedJob.job_id,
            jobName: pausedJob.job_name,
            projectName: pausedJob.project_name,
            createdBy: "Admin",
            segments: {
              completed: pausedJob.completed_segments || 0,
              total: pausedJob.total_segments || 0,
            },
            estimatedTime: null,
            progress:
              typeof pausedJob.percentage === "number" && pausedJob.percentage > 0
                ? pausedJob.percentage
                : pausedJob.total_segments
                  ? Math.round(
                    ((pausedJob.completed_segments || 0) / pausedJob.total_segments) * 100,
                  )
                  : 0,
            status: isModelFailed ? "failed" : "paused",
            position: pausedJob.position || 0,
            language: languageParts.language,
            sourceLanguage: languageParts.sourceLanguage,
            targetLanguage: languageParts.targetLanguage,
            failureReason: pausedJob.ai_failure_reason || null,
            failureModel: pausedJob.ai_failure_model || null,
            agentProgress: getQueueJobAgents({
              agent1: pausedJob.agent1,
              agent2: pausedJob.agent2,
            }),
          })
        })

        const nextJobs = jobs
        setQueueJobs((prevJobs) =>
          areQueueJobsEqual(prevJobs, nextJobs) ? prevJobs : nextJobs
        )
        setStopStatusPendingJobIds((prev) => {
          if (prev.size === 0) return prev

          const activeRunningJobIds = new Set(
            nextJobs.filter((job) => job.status === "running").map((job) => job.id)
          )
          const next = new Set<number>()

          prev.forEach((jobId) => {
            if (activeRunningJobIds.has(jobId)) {
              next.add(jobId)
            }
          })

          return next.size === prev.size ? prev : next
        })
      } else {
        emitJobQueueCountUpdated(0)
        setQueueJobs((prevJobs) =>
          areQueueJobsEqual(prevJobs, []) ? prevJobs : []
        )
      }
    } catch (error) {
      console.error("Error fetching queue status:", error)
      toast.error("Failed to fetch queue status")
      setQueueJobs((prevJobs) =>
        areQueueJobsEqual(prevJobs, []) ? prevJobs : []
      )
    } finally {
      if (showLoading) {
        setIsLoading(false)
      }
      isPollingRef.current = false
    }
  }

  useEffect(() => {
    fetchQueueStatus({ showLoading: true })
  }, [])

  useEffect(() => {
    const hasJobs = queueJobs.length > 0
    const intervalTime = hasJobs ? 5000 : 15000

    const interval = setInterval(() => {
      fetchQueueStatus()
    }, intervalTime)

    return () => clearInterval(interval)
  }, [queueJobs.length])

  useEffect(() => {
    if (stopStatusPendingJobIds.size === 0) {
      return
    }

    let cancelled = false

    const pollStopStatuses = async () => {
      const jobIds = Array.from(stopStatusPendingJobIds)

      await Promise.all(
        jobIds.map(async (jobId) => {
          try {
            const response = await apiRequest<AiTaskStatusResponse>(
              `/lqa/ai-tasks/${jobId}/`,
              "GET",
            )
            const status = normalizeTaskStatus(response.status)

            if (cancelled) {
              return
            }

            if (status === "running") {
              return
            }

            setStopStatusPendingJobIds((prev) => {
              if (!prev.has(jobId)) {
                return prev
              }

              const next = new Set(prev)
              next.delete(jobId)
              return next
            })

            if (status !== "unknown") {
              void fetchQueueStatus({ showLoading: false })
            }
          } catch (error) {
            console.error(`Error polling stop status for job ${jobId}:`, error)
          }
        }),
      )
    }

    void pollStopStatuses()
    const interval = setInterval(() => {
      void pollStopStatuses()
    }, 2000)

    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [stopStatusPendingJobIds])

  const handleCancel = (jobId: number) => {
    const job = queueJobs.find((j) => j.id === jobId)
    if (job) {
      setJobToCancel(job)
      setCancelModalOpen(true)
    }
  }

  const handleRetryClick = (job: QueueJob) => {
    setFailedJobToRetry(job)
    setRetryModalOpen(true)
  }

  const handleRetryModalClose = () => {
    if (isRetrySubmitting) {
      return
    }

    setRetryModalOpen(false)
    setFailedJobToRetry(null)
  }

  const handleRetrySubmit = async (jobId: number, payload: JobAgentConfigPayload) => {
    try {
      setIsRetrySubmitting(true)

      const failedAgent = getFailedAgent(failedJobToRetry?.failureReason)
      const selectedAgentConfig = payload[getPayloadAgentKey(failedAgent)]

      await apiRequest(`/jobs/${jobId}/ai-processing/switch-model/`, "PATCH", {
        agent: failedAgent,
        model_name: selectedAgentConfig.model,
        provider_id: selectedAgentConfig.provider
          ? Number(selectedAgentConfig.provider)
          : undefined,
      })

      adjustJobQueueCount(1)
      toast.success("Model switched and job resumed")
      requestJobQueueRefresh()
      setRetryModalOpen(false)
      setFailedJobToRetry(null)
      await fetchQueueStatus({ showLoading: false })
    } catch (error: any) {
      console.error("Error retrying failed job:", error)
      toast.error(error?.message || "Failed to retry AI processing")
    } finally {
      setIsRetrySubmitting(false)
    }
  }

  const handleConfirmCancel = async () => {
    if (jobToCancel) {
      try {
        await apiRequest("/jobs/ai-processing/queue/cancel/", "POST", {
          job_id: jobToCancel.id,
        })

        setQueueJobs((prev) => prev.filter((job) => job.id !== jobToCancel.id))
        adjustJobQueueCount(-1)
        toast.success("Job canceled successfully")
        requestJobQueueRefresh()
        setCancelModalOpen(false)
        setJobToCancel(null)
        fetchQueueStatus()
      } catch (error) {
        console.error("Error canceling job:", error)
        toast.error("Failed to cancel job")
      }
    }
  }

  const handleStop = async (jobId: number) => {
    if (stopRequestPendingJobIds.has(jobId) || stopStatusPendingJobIds.has(jobId)) {
      return
    }

    setStopRequestPendingJobIds((prev) => new Set(prev).add(jobId))

    void apiRequest<{ success: boolean; message?: string }>(
      `/jobs/${jobId}/ai-processing/stop/`,
      "POST",
      {},
    )
      .then((response) => {
        setStopRequestPendingJobIds((prev) => {
          const next = new Set(prev)
          next.delete(jobId)
          return next
        })
        setStopStatusPendingJobIds((prev) => new Set(prev).add(jobId))
        requestJobQueueRefresh()
        toast.success(response.message || "Stop requested. Waiting for status update.")
      })
      .catch((error: any) => {
        console.error("Error stopping job:", error)
        setStopRequestPendingJobIds((prev) => {
          const next = new Set(prev)
          next.delete(jobId)
          return next
        })
        setStopStatusPendingJobIds((prev) => {
          if (!prev.has(jobId)) {
            return prev
          }

          const next = new Set(prev)
          next.delete(jobId)
          return next
        })
        toast.error(error?.message || "Failed to stop job")
      })
  }

  const handleResume = async (jobId: number) => {
    try {
      await apiRequest(`/jobs/${jobId}/ai-processing/resume/`, "POST", {})
      adjustJobQueueCount(1)
      toast.success("Job resumed successfully")
      requestJobQueueRefresh()
      await fetchQueueStatus({ showLoading: false })
    } catch (error: any) {
      console.error("Error resuming job:", error)
      toast.error(error?.message || "Failed to resume job")
    }
  }

  const filteredJobs = useMemo(() => {
    if (!searchQuery.trim()) return queueJobs
    const q = searchQuery.toLowerCase().trim()
    return queueJobs.filter((job) => {
      return (
        job.jobName.toLowerCase().includes(q) ||
        job.projectName.toLowerCase().includes(q) ||
        (job.companyName || "").toLowerCase().includes(q)
      )
    })
  }, [queueJobs, searchQuery])

  const paginatedJobs = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredJobs.slice(start, start + PAGE_SIZE)
  }, [filteredJobs, currentPage])

  const totalPages = Math.max(1, Math.ceil(filteredJobs.length / PAGE_SIZE))

  return (
    <TooltipProvider delayDuration={150}>
    <div className="flex min-h-screen w-full flex-col bg-white">
      {/* Page Header Bar - full width, border connects to sidebar edge */}
      <div
        className="flex items-center justify-between bg-white"
        style={{
          height: 56,
          paddingLeft: 16,
          paddingRight: 16,
          borderBottom: "1px solid rgba(8, 31, 64, 0.06)",
        }}
      >
        <div className="flex items-center gap-[13px]">
          <button
            type="button"
            onClick={() => router.push("/projects")}
            className="inline-flex size-6 items-center justify-center rounded-full bg-[#f5f6f8] text-[#081f40] transition-colors hover:bg-[#eceef2]"
            aria-label="Go back to projects"
          >
            <ArrowLeft className="size-4" strokeWidth={1.8} />
          </button>
          <h1 className="text-[15px] font-semibold text-[#081f40]">Job Queue</h1>
        </div>
        <div className="flex h-9 w-[260px] shrink-0 items-center rounded-lg border border-[#eaecef] bg-white px-2.5 py-1 lg:w-[300px]">
          <div className="flex flex-1 items-center gap-2 min-w-0">
            <Search className="h-[18px] w-[18px] shrink-0 text-[rgba(8,31,64,0.7)]" />
            <Input
              placeholder="Search by Job Title"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value)
                setCurrentPage(1)
              }}
              className="h-auto min-h-0 flex-1 border-0 bg-transparent p-0 text-[13px] leading-[22px] md:text-[13px] placeholder:text-[13px] placeholder:text-[rgba(8,31,64,0.7)] focus-visible:ring-0 focus-visible:ring-offset-0"
            />
          </div>
        </div>
      </div>

      {/* Table content */}
      <main className="flex-1 bg-white">
        {!isLoading && filteredJobs.length === 0 && !searchQuery ? (
          <div className="flex min-h-[420px] items-center justify-center px-6 py-10">
            <div
              className="flex flex-col items-center text-center"
              style={{
                width: 360,
                gap: 20,
              }}
            >
              <div
                className="relative"
                style={{
                  width: 132,
                  height: 104.28,
                  opacity: 0.8,
                }}
              >
                <Image
                  src="/empty-state-project.svg"
                  alt="No active jobs illustration"
                  fill
                  priority
                  sizes="132px"
                  className="object-contain"
                />
              </div>

              <div className="flex flex-col items-center" style={{ gap: 8 }}>
                <h2
                  className="text-[#081F40]"
                  style={{
                    fontFamily: "Inter, sans-serif",
                    fontSize: 18,
                    fontWeight: 600,
                    lineHeight: "22px",
                  }}
                >
                  No active jobs
                </h2>

                <p
                  className="max-w-[360px] text-[#081F40]/70"
                  style={{
                    fontFamily: "Inter, sans-serif",
                    fontSize: 14,
                    fontWeight: 400,
                    lineHeight: "23px",
                  }}
                >
                  You don&apos;t have any jobs in progress right now.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <div
            className="mx-4 my-4 w-auto overflow-hidden rounded-xl border bg-white lg:mx-5 lg:my-5"
            style={{
              borderColor: 'rgba(28, 51, 84, 0.06)',
              boxShadow: '0 1px 2px rgba(8, 31, 64, 0.02)',
            }}
          >
            {/* Table Header */}
            <div
              className={`grid h-11 items-center px-4 lg:px-5 ${JOB_QUEUE_TABLE_GRID} ${JOB_QUEUE_TABLE_GAP}`}
              style={{
                background: '#F7F8F9',
                borderBottom: '1px solid rgba(28,51,84,0.06)',
              }}
            >
              <div className="min-w-0">
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: 1.21,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    color: 'rgba(8,31,64,0.7)',
                  }}
                >
                  Position
                </span>
              </div>
              <div className="min-w-0">
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: 1.21,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    color: 'rgba(8,31,64,0.7)',
                  }}
                >
                  Job Title
                </span>
              </div>
              <div className="min-w-0 pr-2 lg:pr-3">
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: 1.21,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    color: 'rgba(8,31,64,0.7)',
                  }}
                >
                  Status
                </span>
              </div>
              <div className="min-w-0">
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: 1.21,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    color: 'rgba(8,31,64,0.7)',
                  }}
                >
                  Project
                </span>
              </div>
              <div className="min-w-0">
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: 1.21,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    color: 'rgba(8,31,64,0.7)',
                  }}
                >
                  Language
                </span>
              </div>
              <div className="min-w-0">
                <span
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: 1.21,
                    letterSpacing: '0.04em',
                    textTransform: 'uppercase',
                    color: 'rgba(8,31,64,0.7)',
                  }}
                >
                  ETA
                </span>
              </div>
              <div className="min-w-0" />
            </div>

            {/* Table Body */}
            {isLoading ? (
              <JobsQueueTableSkeleton />
            ) : filteredJobs.length === 0 ? (
              <div className="flex h-40 items-center justify-center text-[#081f40]/70">
                <span className="text-[13px]">No jobs match your search</span>
              </div>
            ) : (
              <div className="group">
                {paginatedJobs.map((job) => {
                  const positionLabel =
                    job.status === "running"
                      ? "Processing..."
                      : job.status === "failed"
                        ? "Failed"
                        : job.status === "paused"
                          ? job.position > 0
                            ? `#${job.position}`
                            : "Paused"
                          : `#${job.position}`
                  return (
                    <JobQueueTableRow
                      key={job.id}
                      job={job}
                      positionLabel={positionLabel}
                      onCancel={handleCancel}
                      onPause={handleStop}
                      onResume={handleResume}
                      onRetry={handleRetryClick}
                      isStopLoading={
                        stopRequestPendingJobIds.has(job.id) ||
                        stopStatusPendingJobIds.has(job.id)
                      }
                    />
                  )
                })}
              </div>
            )}

            {/* Pagination */}
            {filteredJobs.length > PAGE_SIZE && (
              <div className="flex items-center justify-center border-t border-[#f1f3f5] py-3">
                <Pagination>
                  <PaginationContent className="gap-1.5">
                    <PaginationItem>
                      <PaginationFirst
                        onClick={() => setCurrentPage(1)}
                        className="cursor-pointer"
                      />
                    </PaginationItem>
                    <PaginationItem>
                      <PaginationPrevious
                        onClick={() =>
                          setCurrentPage((p) => Math.max(1, p - 1))
                        }
                        className="cursor-pointer"
                      />
                    </PaginationItem>
                    {Array.from({ length: Math.min(7, totalPages) }, (_, i) => {
                      let pageNum: number
                      if (totalPages <= 7) {
                        pageNum = i + 1
                      } else if (currentPage <= 4) {
                        pageNum = i + 1
                      } else if (currentPage >= totalPages - 3) {
                        pageNum = totalPages - 6 + i
                      } else {
                        pageNum = currentPage - 3 + i
                      }
                      return (
                        <PaginationItem key={pageNum}>
                          <PaginationLink
                            isActive={currentPage === pageNum}
                            onClick={() => setCurrentPage(pageNum)}
                            className="cursor-pointer"
                          >
                            {pageNum}
                          </PaginationLink>
                        </PaginationItem>
                      )
                    })}
                    <PaginationItem>
                      <PaginationNext
                        onClick={() =>
                          setCurrentPage((p) => Math.min(totalPages, p + 1))
                        }
                        className="cursor-pointer"
                      />
                    </PaginationItem>
                    <PaginationItem>
                      <PaginationLast
                        onClick={() => setCurrentPage(totalPages)}
                        className="cursor-pointer"
                      />
                    </PaginationItem>
                  </PaginationContent>
                </Pagination>
              </div>
            )}
          </div>
        )}
      </main>

      <ConfirmationModal
        isOpen={cancelModalOpen}
        onClose={() => setCancelModalOpen(false)}
        onConfirm={handleConfirmCancel}
        title="Cancel Job"
        message={`Are you sure you want to cancel "${jobToCancel?.jobName}"? This action cannot be undone.`}
        confirmText="Cancel Job"
        variant="danger"
      />

      <AiFailedConfigModal
        isOpen={retryModalOpen}
        job={
          failedJobToRetry
            ? {
                id: failedJobToRetry.id,
                jobName: failedJobToRetry.jobName,
                failureReason: failedJobToRetry.failureReason,
                failureModel: failedJobToRetry.failureModel,
              }
            : null
        }
        failedAgent={getFailedAgent(failedJobToRetry?.failureReason)}
        isSubmitting={isRetrySubmitting}
        onClose={handleRetryModalClose}
        onSubmit={handleRetrySubmit}
      />
    </div>
    </TooltipProvider>
  )
}
