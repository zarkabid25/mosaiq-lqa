"use client"

/**
 * WorkflowAnalyticsSection Component
 * 
 * Displays comprehensive workflow analytics for a job, including:
 * - Workflow summary (Total Errors, Quality Score, Workflow Progress)
 * - Workflow progress with stage cards showing completion status
 * - Analytics charts (Workflow audit, Error taxonomy, Severity profile)
 * 
 * This component is designed to match the Figma design specifications
 * and uses data from the job details API response.
 * 
 * @see https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=126-6297 (Workflow progress stage cards)
 * @see https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=126-6743 (Stage card states: completed greenish, selected blue, active yellow, pending grey)
 * @see https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=126-7399
 * @see https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=126-7431
 * @see https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=126-6836 (Analytics cards: Workflow audit, Error taxonomy, Severity profile)
 * @see https://www.figma.com/design/8V597fwCCb9rTZYtca75c8/PM-Portal?node-id=153-1910 (Download dropdown: Report, Scorecard)
 */

import { useEffect, useMemo, useRef, useState, type WheelEvent } from "react"
import { Card } from "../ui/card"
import { Button } from "../ui/button"
import { Check, ChevronDown, ChevronRight, Eye, X } from "lucide-react"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "../ui/dropdown-menu"
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "../ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "../ui/popover"
import { getJobAssignment, updateJobAssignment, type AssignmentRole } from "@/services/jobService"
import { useAllUsers } from "@/reactQuery/hooks/useAllUsers"
import { toast } from "@/lib/toast"

interface WorkflowAnalyticsSectionProps {
  workflowGraphData: any
  qualityFrameworkScores: any
  stageProgress: any
  totalErrors: number
  currentStage: string
  jobId: number
  userRole?: string
  onDownload?: (stage: string, type: 'file' | 'scorecard') => Promise<boolean>
  onViewErrorBreakdown?: (stageKey: string | null) => void
}

export function WorkflowAnalyticsSection({
  workflowGraphData,
  qualityFrameworkScores,
  stageProgress,
  totalErrors,
  currentStage,
  jobId,
  userRole,
  onDownload,
  onViewErrorBreakdown
}: WorkflowAnalyticsSectionProps) {

  // Return null if no data available
  if (!workflowGraphData || !stageProgress) {
    return null
  }

  // Get stages data (used for default selection and rendering)
  const stages = stageProgress?.stages || []
  const normalizeStageKey = (value: string | null | undefined): string | null => {
    const normalized = String(value || '').trim().toLowerCase().replace(/\s+/g, '_')
    if (!normalized) return null
    const aliases: Record<string, string> = {
      ai_error_detection: 'ai_processing',
      reviewer_validation: 'reviewer_1',
      translator_response: 'translator',
      reviewer_reconciliation: 'reviewer_2',
      arbitrator_resolution: 'arbitrator',
    }
    return aliases[normalized] || normalized
  }
  const isWorkflowCompleted = Boolean(
    stageProgress?.total_stages &&
    stageProgress?.completed_stages === stageProgress?.total_stages
  )
  const stageKeysInOrder = stages.map((s: any) => normalizeStageKey(s?.name)).filter(Boolean) as string[]
  const explicitActiveStageKey = normalizeStageKey(stages.find((s: any) => s?.is_current)?.name)
  const propActiveStageKey = normalizeStageKey(currentStage)
  const firstNonCompletedStageKey = normalizeStageKey(
    stages.find((s: any) => String(s?.status || '').toLowerCase() !== 'completed')?.name
  )
  const activeStageKey = isWorkflowCompleted
    ? null
    : explicitActiveStageKey && stageKeysInOrder.includes(explicitActiveStageKey)
      ? explicitActiveStageKey
      : propActiveStageKey && stageKeysInOrder.includes(propActiveStageKey)
        ? propActiveStageKey
        : firstNonCompletedStageKey
  const activeStageIndex = activeStageKey ? stageKeysInOrder.indexOf(activeStageKey) : -1
  const normalizedUserRole = String(userRole || '').toLowerCase()
  const canManageAssignments =
    normalizedUserRole === 'admin' ||
    normalizedUserRole === 'manager' ||
    normalizedUserRole === 'project_manager'
  const isSelectableStage = (stage: any, stageKey: string) =>
    String(stage?.status || '').toLowerCase() === 'completed' ||
    stageKey === activeStageKey

  // State to track selected stage; default to active (current) card
  const [selectedStageKey, setSelectedStageKey] = useState<string | null>(activeStageKey)
  const [userSelectedStageKey, setUserSelectedStageKey] = useState<string | null>(null)

  // Auto-select only selectable cards: prefer current stage, then latest completed stage.
  useEffect(() => {
    if (isWorkflowCompleted) {
      const arbitratorStage = stages.find((s: any) => s?.name?.toLowerCase() === 'arbitrator')
      if (arbitratorStage) {
        setSelectedStageKey('arbitrator')
        setUserSelectedStageKey(null)
        return
      }
    }
    if (activeStageKey) {
      setSelectedStageKey(activeStageKey)
      setUserSelectedStageKey(null)
      return
    }
    const latestCompletedStage = [...stages]
      .reverse()
      .find((s: any) => s?.status === 'completed')
    setSelectedStageKey(normalizeStageKey(latestCompletedStage?.name) ?? null)
    setUserSelectedStageKey(null)
  }, [activeStageKey, isWorkflowCompleted, stageProgress, stages])

  // Calculate quality score for a specific stage or overall
  const calculateQualityScore = (stageKey: string | null = null) => {
    if (stageKey && qualityFrameworkScores && qualityFrameworkScores[stageKey]) {
      return {
        score: qualityFrameworkScores[stageKey].score_percent || 0,
        isPass: qualityFrameworkScores[stageKey].is_pass || false
      }
    }

    // If no stage selected, show latest completed stage quality score
    const stages = ['arbitrator', 'reviewer_2', 'translator', 'reviewer_1', 'ai_processing']
    for (const stage of stages) {
      if (qualityFrameworkScores && qualityFrameworkScores[stage]) {
        return {
          score: qualityFrameworkScores[stage].score_percent || 0,
          isPass: qualityFrameworkScores[stage].is_pass || false
        }
      }
    }
    return { score: 0, isPass: false }
  }

  // Get total errors for selected stage or overall
  const getTotalErrors = (stageKey: string | null = null) => {
    if (stageKey && workflowGraphData[stageKey]) {
      return workflowGraphData[stageKey].total_errors || 0
    }

    // If no stage selected, get latest stage's total errors
    const stages = ['arbitrator', 'reviewer_2', 'translator', 'reviewer_1', 'ai_processing']
    for (const stage of stages) {
      if (workflowGraphData[stage]?.total_errors !== undefined) {
        return workflowGraphData[stage].total_errors
      }
    }
    return 0
  }

  const { score: qualityScore, isPass } = calculateQualityScore(selectedStageKey)
  const displayedTotalErrors = getTotalErrors(selectedStageKey)

  // Calculate workflow progress
  const workflowProgressPercent = stageProgress?.completed_stages
    ? (stageProgress.completed_stages / stageProgress.total_stages) * 100
    : 0

  // Determine workflow status
  const getWorkflowStatus = () => {
    if (workflowProgressPercent === 100) return 'COMPLETED'
    if (workflowProgressPercent > 0) return 'IN PROGRESS'
    return 'PENDING'
  }

  const workflowStatus = getWorkflowStatus()
  // Map stage names for display
  const stageDisplayNames: Record<string, string> = {
    'ai_processing': 'AI error detection',
    'reviewer_1': 'Reviewer validation',
    'translator': 'Translator response',
    'reviewer_2': 'Reviewer reconciliation',
    'arbitrator': 'Arbitrator resolution'
  }
  const stageRoleMap: Record<string, AssignmentRole | null> = {
    'ai_processing': null,
    'reviewer_1': 'reviewer',
    'translator': 'translator',
    'reviewer_2': 'reviewer',
    'arbitrator': 'arbitrator',
  }
  const [assignments, setAssignments] = useState<Record<string, { id: number; name: string; email: string } | null>>({})
  const [assignmentLoading, setAssignmentLoading] = useState<boolean>(false)
  const [reassignExpanded, setReassignExpanded] = useState<boolean>(false)
  const [reassignUserId, setReassignUserId] = useState<string>("")
  const [reassignUserSearch, setReassignUserSearch] = useState<string>("")
  const [isSavingAssignment, setIsSavingAssignment] = useState<boolean>(false)
  const usersLoadMoreRef = useRef<HTMLDivElement | null>(null)
  const {
    data: allUsers = [],
    isLoading: isUsersLoading,
    isFetchingNextPage: isFetchingMoreUsers,
    hasNextPage: hasMoreUsers,
    fetchNextPage: fetchMoreUsers,
  } = useAllUsers({
    enabled: canManageAssignments && reassignExpanded,
    pageSize: 20,
    search: reassignUserSearch,
  })
  const [downloadState, setDownloadState] = useState<{
    stageKey: string | null
    status: 'idle' | 'loading' | 'success'
  }>({ stageKey: null, status: 'idle' })
  const downloadSuccessTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const userOptions = useMemo(
    () =>
      allUsers.map((u) => ({
        id: Number(u.id),
        name:
          u.display_name ||
          `${u.first_name || ""} ${u.last_name || ""}`.trim() ||
          u.email ||
          `User #${u.id}`,
      })),
    [allUsers]
  )

  const selectedRole: AssignmentRole | null =
    selectedStageKey ? (stageRoleMap[selectedStageKey] ?? null) : null
  const selectedAssignment = selectedStageKey ? assignments[selectedStageKey] : null

  useEffect(() => {
    setReassignExpanded(false)
    setReassignUserId("")
    setReassignUserSearch("")
  }, [selectedStageKey])

  useEffect(() => {
    return () => {
      if (downloadSuccessTimerRef.current) {
        clearTimeout(downloadSuccessTimerRef.current)
      }
    }
  }, [])

  useEffect(() => {
    if (!reassignExpanded || !hasMoreUsers || isFetchingMoreUsers) return

    const sentinel = usersLoadMoreRef.current
    if (!sentinel) return

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          fetchMoreUsers()
        }
      },
      { rootMargin: "80px" }
    )

    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [fetchMoreUsers, hasMoreUsers, isFetchingMoreUsers, reassignExpanded, userOptions.length])

  const loadMoreUsers = () => {
    if (!hasMoreUsers || isFetchingMoreUsers) return
    fetchMoreUsers()
  }

  const handleUsersWheel = (event: WheelEvent<HTMLDivElement>) => {
    if (event.deltaY <= 0) return
    loadMoreUsers()
  }

  const clearDownloadSuccessTimer = () => {
    if (downloadSuccessTimerRef.current) {
      clearTimeout(downloadSuccessTimerRef.current)
      downloadSuccessTimerRef.current = null
    }
  }

  const handleDownload = async (stageName: string, type: 'file' | 'scorecard') => {
    if (!onDownload || downloadState.status === 'loading') return

    clearDownloadSuccessTimer()
    setDownloadState({ stageKey: stageName, status: 'loading' })
    try {
      const started = await onDownload(stageName, type)
      if (started) {
        setDownloadState({ stageKey: stageName, status: 'success' })
        downloadSuccessTimerRef.current = setTimeout(() => {
          setDownloadState({ stageKey: null, status: 'idle' })
          downloadSuccessTimerRef.current = null
        }, 1800)
      } else {
        setDownloadState({ stageKey: null, status: 'idle' })
      }
    } catch {
      setDownloadState({ stageKey: null, status: 'idle' })
    }
  }

  const handlePreview = async (stageName: string, displayName: string, type: 'report' | 'scorecard' = 'scorecard') => {
    if (typeof window === 'undefined') return

    const previewUrl = `/jobs/${jobId}/preview?stage=${encodeURIComponent(stageName)}&label=${encodeURIComponent(displayName)}&type=${type}`
    const previewWindow = window.open(previewUrl, '_blank')
    if (!previewWindow) {
      toast.error("Preview tab was blocked by the browser")
      return
    }
  }

  useEffect(() => {
    const loadAssignment = async () => {
      if (!selectedStageKey || !selectedRole || !canManageAssignments || !jobId) return
      if (Object.prototype.hasOwnProperty.call(assignments, selectedStageKey)) return

      setAssignmentLoading(true)
      try {
        const res = await getJobAssignment(jobId, selectedRole)
        const assignment = (res as any)?.data?.assignment
        if (res?.success && assignment) {
          setAssignments((prev) => ({
            ...prev,
            [selectedStageKey]: {
              id: assignment.user_id,
              name: assignment.display_name,
              email: assignment.email,
            },
          }))
        } else {
          setAssignments((prev) => ({ ...prev, [selectedStageKey]: null }))
        }
      } finally {
        setAssignmentLoading(false)
      }
    }
    loadAssignment()
  }, [assignments, canManageAssignments, jobId, selectedRole, selectedStageKey])

  const handleAssignOrReassign = async () => {
    if (!selectedStageKey || !selectedRole || !reassignUserId) return
    setIsSavingAssignment(true)
    try {
      const resp = await updateJobAssignment(jobId, selectedRole, { id: Number(reassignUserId) })
      if (resp?.success) {
        const res = await getJobAssignment(jobId, selectedRole)
        const assignment = (res as any)?.data?.assignment
        setAssignments((prev) => ({
          ...prev,
          [selectedStageKey]: assignment
            ? {
              id: assignment.user_id,
              name: assignment.display_name,
              email: assignment.email,
            }
            : null,
        }))
        setReassignExpanded(false)
        setReassignUserId("")
      }
    } finally {
      setIsSavingAssignment(false)
    }
  }

  const getInitials = (name?: string) => {
    const text = String(name || "").trim()
    if (!text) return "--"
    const parts = text.split(/\s+/).filter(Boolean)
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase()
  }

  // Get workflow audit data for selected stage or aggregate
  const getWorkflowAudit = (stageKey: string | null = null) => {
    // Stage-specific label mappings
    const getLabelForKey = (key: string, stage: string): string => {
      // reviewer_2 specific labels
      if (stage === 'reviewer_2') {
        if (key === 'accept') return 'Adopt Translator'
        if (key === 'edit') return 'Edit'
        if (key === 'reject') return 'Hold Decision'
      }

      // arbitrator specific labels
      if (stage === 'arbitrator') {
        if (key === 'accept') return 'Uphold Reviewer'
        if (key === 'edit') return 'Edit'
        if (key === 'reject') return 'Uphold Translator'
      }

      // reviewer_1 specific labels
      if (stage === 'reviewer_1') {
        if (key === 'accepted') return 'Accept'
        if (key === 'edited') return 'Edit'
        if (key === 'rejected') return 'Reject'
      }

      // translator specific labels
      if (stage === 'translator') {
        if (key === 'agree') return 'Agree'
        if (key === 'disagree') return 'Disagree'
      }

      // Default labels for other cases
      const defaultLabels: Record<string, string> = {
        'accepted': 'Accepted',
        'edited': 'Edit',
        'rejected': 'Rejected',
        'accept': 'Accepted',
        'edit': 'Edit',
        'reject': 'Rejected',
        'agree': 'Agree',
        'disagree': 'Disagree',
        'hold_decision': 'Hold Decision',
        'sided_translator': 'Sided Translator',
        'upload_received': 'Upload Received'
      }

      return defaultLabels[key] || key
    }

    if (stageKey && workflowGraphData[stageKey]) {
      // Return data for specific stage
      const audit: Record<string, number> = {}
      const stageData = workflowGraphData[stageKey]

      if (stageData?.workflow_audit) {
        const actionKeys = ['accept', 'accepted', 'edit', 'edited', 'reject', 'rejected', 'agree', 'disagree', 'hold_decision', 'sided_translator', 'upload_received']
        Object.entries(stageData.workflow_audit).forEach(([key, value]) => {
          if (typeof value === 'number' && actionKeys.includes(key)) {
            const label = getLabelForKey(key, stageKey)
            audit[label] = value
          }
        })
      }
      return audit
    }

    // Aggregate data from all completed stages (when no specific stage is selected)
    const audit: Record<string, number> = {}
    Object.entries(workflowGraphData || {}).forEach(([stageName, stageData]: [string, any]) => {
      if (stageData?.workflow_audit) {
        const actionKeys = ['accept', 'accepted', 'edit', 'edited', 'reject', 'rejected', 'agree', 'disagree', 'hold_decision', 'sided_translator', 'upload_received']
        Object.entries(stageData.workflow_audit).forEach(([key, value]) => {
          if (typeof value === 'number' && actionKeys.includes(key)) {
            const label = getLabelForKey(key, stageName)
            audit[label] = (audit[label] || 0) + value
          }
        })
      }
    })
    return audit
  }

  // Get error taxonomy data for selected stage or aggregate
  const getErrorTaxonomy = (stageKey: string | null = null) => {
    if (stageKey && workflowGraphData[stageKey]) {
      return workflowGraphData[stageKey]?.error_taxonomy || {}
    }

    // Aggregate data from all completed stages
    const taxonomy: Record<string, number> = {}
    Object.entries(workflowGraphData || {}).forEach(([stageName, stageData]: [string, any]) => {
      if (stageData?.error_taxonomy) {
        Object.entries(stageData.error_taxonomy).forEach(([category, count]) => {
          if (typeof count === 'number') {
            taxonomy[category] = (taxonomy[category] || 0) + count
          }
        })
      }
    })
    return taxonomy
  }

  // Get severity profile data for selected stage or aggregate
  const getSeverityProfile = (stageKey: string | null = null) => {
    if (stageKey && workflowGraphData[stageKey]) {
      return workflowGraphData[stageKey]?.severity_profile || {}
    }

    // Aggregate data from all completed stages
    const severity: Record<string, number> = {}
    Object.entries(workflowGraphData || {}).forEach(([stageName, stageData]: [string, any]) => {
      if (stageData?.severity_profile) {
        Object.entries(stageData.severity_profile).forEach(([level, count]) => {
          if (typeof count === 'number') {
            severity[level] = (severity[level] || 0) + count
          }
        })
      }
    })
    return severity
  }

  const workflowAudit = getWorkflowAudit(selectedStageKey)
  const errorTaxonomy = getErrorTaxonomy(selectedStageKey)
  const severityProfile = getSeverityProfile(selectedStageKey)

  // Donut chart component - Figma node 126-6865: 160x160px
  const DonutChart = ({ data, colors }: { data: Record<string, number>, colors: Record<string, string> }) => {
    const filtered = Object.fromEntries(Object.entries(data).filter(([, v]) => v > 0))
    const total = Object.values(filtered).reduce((sum, val) => sum + val, 0)
    const size = 160
    const cx = size / 2
    const r = 64
    const strokeWidth = 20
    const innerSize = 112

    if (total === 0) return (
      <div className="rounded-full relative flex-shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="transform -rotate-90">
          <circle
            cx={cx}
            cy={cx}
            r={r}
            fill="transparent"
            stroke="rgba(8, 31, 64, 0.06)"
            strokeWidth={strokeWidth}
          />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="rounded-full bg-white" style={{ width: innerSize, height: innerSize }} />
        </div>
      </div>
    )

    const segments: Array<{ key: string; value: number; percentage: number; offset: number; color: string }> = []
    let cumulativePercentage = 0

    Object.entries(filtered).forEach(([key, value]) => {
      const percentage = (value / total) * 100
      segments.push({
        key,
        value,
        percentage,
        offset: cumulativePercentage,
        color: colors[key] || '#ccc'
      })
      cumulativePercentage += percentage
    })

    return (
      <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="transform -rotate-90">
          <circle
            cx={cx}
            cy={cx}
            r={r}
            fill="transparent"
            stroke="rgba(8, 31, 64, 0.06)"
            strokeWidth={strokeWidth}
          />
          {segments.map((segment, idx) => {
            const circumference = 2 * Math.PI * r
            const dashArray = `${(segment.percentage / 100) * circumference} ${circumference}`
            const dashOffset = -((segment.offset / 100) * circumference)

            return (
              <circle
                key={idx}
                cx={cx}
                cy={cx}
                r={r}
                fill="transparent"
                stroke={segment.color}
                strokeWidth={strokeWidth}
                strokeDasharray={dashArray}
                strokeDashoffset={dashOffset}
                strokeLinecap="butt"
              />
            )
          })}
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="rounded-full bg-white" style={{ width: innerSize, height: innerSize }} />
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-3" style={{ fontFamily: 'Inter, sans-serif' }}>
      {/* Workflow summary */}
      <section>
        <h2 className="text-[14px] font-semibold text-[#081F40] mb-3 px-1">
          Workflow summary
        </h2>

        <div className="grid grid-cols-3 gap-3">
          {/* TOTAL ERRORS */}
          <div className="rounded-xl border bg-white"
            style={{
              borderColor: 'rgba(8, 31, 64, 0.04)',
              backgroundColor: 'rgba(8, 31, 64, 0.02)',
              padding: '18px'
            }}>
            <div className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.7)] mb-[18px]"
              style={{ lineHeight: '1.21em' }}>
              TOTAL ERRORS
            </div>
            <div className="text-[16px] font-semibold text-[#081F40]"
              style={{ lineHeight: '1.21em' }}>
              {displayedTotalErrors}
            </div>
          </div>

          {/* QUALITY SCORE */}
          <div className="rounded-xl border"
            style={{
              borderColor: 'rgba(8, 31, 64, 0.04)',
              backgroundColor: isPass ? '#E7FFF6' : '#FFECEC',
              padding: '18px'
            }}>
            <div className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.7)] mb-[18px]"
              style={{ lineHeight: '1.21em' }}>
              QUALITY SCORE
            </div>
            <div className="flex items-center justify-between gap-4">
              <div className="text-[16px] font-semibold"
                style={{
                  color: isPass ? '#00995C' : '#D93025',
                  lineHeight: '1.21em'
                }}>
                {qualityScore.toFixed(2)}%
              </div>
              <div className="flex items-center gap-1"
                style={{
                  padding: '0px',
                  height: 'auto'
                }}>
                <div className="text-[13px] font-medium uppercase"
                  style={{
                    color: isPass ? '#00995C' : '#D93025',
                    lineHeight: '1.21em'
                  }}>
                  {isPass ? 'PASS' : 'FAIL'}
                </div>
                <div className="w-4 h-4 rounded-full flex items-center justify-center"
                  style={{ backgroundColor: isPass ? '#1FAA73' : '#E14949' }}>
                  {isPass
                    ? <Check className="w-3 h-3 text-white" strokeWidth={3} />
                    : <X className="w-3 h-3 text-white" strokeWidth={3} />
                  }
                </div>
              </div>
            </div>
          </div>

          {/* WORKFLOW PROGRESS */}
          <div className="rounded-xl border bg-white"
            style={{
              borderColor: 'rgba(8, 31, 64, 0.04)',
              backgroundColor: 'rgba(8, 31, 64, 0.02)',
              padding: '18px'
            }}>
            <div className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.7)] mb-[18px]"
              style={{ lineHeight: '1.21em' }}>
              WORKFLOW PROGRESS
            </div>
            <div className="flex items-center justify-between mb-5">
              <div className="text-[16px] font-semibold text-[#081F40]"
                style={{ lineHeight: '1.21em' }}>
                {workflowProgressPercent.toFixed(2)}%
              </div>
              <div className="flex items-center rounded-full border ml-5"
                style={{
                  backgroundColor: '#FFFAE6',
                  borderColor: '#FFE895',
                  padding: '4px 12px',
                  flexShrink: 0
                }}>
                <span className="text-[10px] font-medium uppercase"
                  style={{
                    color: '#806400',
                    lineHeight: '2em'
                  }}>
                  {workflowStatus}
                </span>
              </div>
            </div>
            <div className="h-[6px] rounded-[16777200px] overflow-hidden"
              style={{ backgroundColor: 'rgba(8, 31, 64, 0.1)' }}>
              <div
                className="h-full transition-all duration-500"
                style={{
                  width: `${workflowProgressPercent}%`,
                  backgroundColor: '#081F40'
                }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* Workflow progress - Stage cards (Figma node 126-6297 pixel-perfect) */}
      <section>
        <h2 className="text-[14px] font-semibold text-[#081F40] mb-3 px-1">
          Workflow progress
        </h2>

        <div className="flex items-stretch justify-center flex-wrap mb-6" style={{ fontFamily: 'Inter, sans-serif' }}>
          {stages.map((stage: any, index: number) => {
            const stageName = normalizeStageKey(stage?.name) || ''
            const displayName = stageDisplayNames[stageName] || stage.name
            const isCompleted = String(stage?.status || '').toLowerCase() === 'completed'
            const isSkipped = String(stage?.status || '').toLowerCase() === 'skipped'
            const isActive = !isWorkflowCompleted && stageName === activeStageKey
            const isNotStarted = !isCompleted && !isSkipped && !isActive && (activeStageIndex === -1 || index > activeStageIndex)
            const canSelectStage = isSelectableStage(stage, stageName)
            const isDownloading = downloadState.stageKey === stageName && downloadState.status === 'loading'
            const isDownloaded = downloadState.stageKey === stageName && downloadState.status === 'success'
            const isDownloadBusy = isDownloading

            const stageData = workflowGraphData[stageName]
            const isReportAvailable = stageData?.error_report !== false
            const totalSegments = stageData?.workflow_audit?.total_segments ?? 0
            const badgeLabel =
              stageName === 'ai_processing'
                ? String(totalSegments)
                : `${totalSegments}/${totalSegments}`

            const isSelectedByUser = userSelectedStageKey === stageName
            const isSelectedNonActive = isSelectedByUser && !isActive

            // Figma 126-6743: COMPLETED = greenish; SELECTED (clicked) = blue + dark border; ACTIVE (in progress) = yellow; PENDING = grey
            const stageStatus = isCompleted ? 'COMPLETED' : isActive ? 'PENDING' : isSkipped ? 'SKIPPED' : isNotStarted ? 'NOT STARTED' : 'PENDING'

            const showConnector = index < stages.length - 1
            const isConnectorDotted = index === 3

            // Selected (clicked) card: blue + black border — Figma fill_AAA3NO, fill_A1P7FB, stroke_PRROEP #081F40
            const selectedStyles = {
              cardBorder: '1.5px solid #081F40',
              cardBg: '#FFFFFF',
              statusBg: '#CCE1FF',
              statusBorder: '1px solid #CADBFF',
              statusDot: '#081F40',
              statusText: '#081F40',
              contentBg: '#ECF4FF',
              titleColor: '#001A4F',
              badgeBg: '#FFFFFF',
              badgeBorder: '#EAF1FF',
              badgeText: '#001A4F',
              downloadBg: '#FFFFFF',
              downloadBorder: '#EAF1FF',
              downloadText: '#001A4F',
              shadow: '0px 2px 4px 0px rgba(102, 102, 102, 0.1), 0px 7px 7px 0px rgba(102, 102, 102, 0.09), 0px 16px 10px 0px rgba(102, 102, 102, 0.05), 0px 28px 11px 0px rgba(102, 102, 102, 0.02), 0px 44px 12px 0px rgba(102, 102, 102, 0)'
            }

            const cardStyles = (() => {
              if (isSelectedNonActive) return selectedStyles
              // ACTIVE (in progress) should remain yellow even when selected.
              if (isActive) {
                return {
                  cardBorder: '1.5px solid #FFEFBB',
                  cardBg: '#FFFFFF',
                  statusBg: '#FFE893',
                  statusBorder: '1px solid #FFEEC1',
                  statusDot: '#413300',
                  statusText: '#413300',
                  contentBg: 'rgba(255, 209, 42, 0.1)',
                  titleColor: '#413300',
                  badgeBg: '#FFFFFF',
                  badgeBorder: '#F5F1E4',
                  badgeText: '#413300',
                  downloadBg: '#FFFFFF',
                  downloadBorder: '#FFEFBC',
                  downloadText: '#413300',
                  shadow: undefined as string | undefined
                }
              }
              // COMPLETED — Figma 126-6743: greenish (fill_8635CR #CFFFEE, fill_RL6WRD #EFFFF9, stroke_F28C9Q #90FFD6)
              if (isCompleted) {
                return {
                  cardBorder: '1px solid #90FFD6',
                  cardBg: '#FFFFFF',
                  statusBg: '#CFFFEE',
                  statusBorder: '0 0 1px 0 #BFFFE8',
                  statusDot: '#1FAA73',
                  statusText: '#002C1C',
                  contentBg: '#EFFFF9',
                  titleColor: '#002C1C',
                  badgeBg: '#FFFFFF',
                  badgeBorder: '#D6F5E9',
                  badgeText: '#002C1C',
                  downloadBg: '#FFFFFF',
                  downloadBorder: '#D6F5E9',
                  downloadText: '#002C1C',
                  shadow: undefined as string | undefined
                }
              }
              // PENDING — Figma fill_BS0J97, fill_ZKVDJJ, fill_D7AUUY #43546D, stroke_GMRTLJ
              return {
                cardBorder: '1.2px solid rgba(8, 31, 64, 0.07)',
                cardBg: '#FFFFFF',
                statusBg: 'rgba(8, 31, 64, 0.06)',
                statusBorder: 'none',
                statusDot: '#43546D',
                statusText: 'rgba(8, 31, 64, 0.75)',
                contentBg: 'rgba(8, 31, 64, 0.02)',
                titleColor: 'rgba(8, 31, 64, 0.75)',
                badgeBg: '#FFFFFF',
                badgeBorder: 'rgba(28, 51, 84, 0.07)',
                badgeText: 'rgba(8, 31, 64, 0.75)',
                downloadBg: '#FFFFFF',
                downloadBorder: 'rgba(28, 51, 84, 0.07)',
                downloadText: 'rgba(8, 31, 64, 0.75)',
                shadow: undefined as string | undefined
              }
            })()

            return (
              <div key={index} className="flex items-stretch flex-1 min-w-0" style={{ minWidth: 0 }}>
                <div
                  role="button"
                  tabIndex={canSelectStage ? 0 : -1}
                  onClick={() => {
                    if (!canSelectStage) return
                    setSelectedStageKey(stageName)
                    setUserSelectedStageKey(stageName)
                  }}
                  onKeyDown={(e) => {
                    if ((e.key === 'Enter' || e.key === ' ') && canSelectStage) {
                      e.preventDefault()
                      setSelectedStageKey(stageName)
                      setUserSelectedStageKey(stageName)
                    }
                  }}
                  aria-disabled={!canSelectStage}
                  className={`flex flex-col flex-1 min-w-0 rounded-xl text-left transition-all overflow-hidden ${canSelectStage ? 'hover:opacity-95 cursor-pointer' : 'cursor-not-allowed'}`}
                  style={{
                    border: cardStyles.cardBorder,
                    backgroundColor: cardStyles.cardBg,
                    boxShadow: cardStyles.shadow
                  }}
                >
                  {/* Status bar - Figma: padding 8px 16px, gap 10px, row */}
                  <div
                    className="flex items-center gap-[10px] w-full"
                    style={{
                      padding: '8px 16px',
                      backgroundColor: cardStyles.statusBg,
                      borderBottom: cardStyles.statusBorder
                    }}
                  >
                    <div
                      className="rounded-full flex-shrink-0"
                      style={{
                        width: 6,
                        height: 6,
                        backgroundColor: cardStyles.statusDot
                      }}
                    />
                    <span
                      className="uppercase font-medium"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        fontSize: 10,
                        lineHeight: 1.21,
                        color: cardStyles.statusText
                      }}
                    >
                      {stageStatus}
                    </span>
                  </div>

                  {/* Content - Figma: padding 16px, gap 24px */}
                  <div
                    className="flex flex-col flex-1"
                    style={{
                      padding: 16,
                      gap: 24,
                      backgroundColor: cardStyles.contentBg
                    }}
                  >
                    <div
                      className="font-medium"
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        fontSize: 13,
                        lineHeight: 1.21,
                        letterSpacing: '-0.14%',
                        color: cardStyles.titleColor
                      }}
                    >
                      {displayName}
                    </div>

                    {/* Footer - count + download */}
                    <div
                      className="flex items-center justify-between"
                      style={{ gap: 8 }}
                    >
                      <div
                        className="rounded-full flex items-center"
                        style={{
                          padding: '6px 10px',
                          backgroundColor: cardStyles.badgeBg,
                          border: `1px solid ${cardStyles.badgeBorder}`
                        }}
                      >
                        <span
                          className="font-medium"
                          style={{
                            fontFamily: 'Inter, sans-serif',
                            fontSize: 11,
                            lineHeight: 1.21,
                            color: cardStyles.badgeText
                          }}
                        >
                          {badgeLabel}
                        </span>
                      </div>

                      {isCompleted || isActive ? (
                        <div className="flex items-center gap-1 flex-shrink-0">
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <div
                                role="button"
                                className="flex items-center justify-center gap-1 rounded-full transition-opacity whitespace-nowrap cursor-pointer hover:opacity-90"
                                style={{
                                  padding: '6px 8px 6px 10px',
                                  backgroundColor: cardStyles.downloadBg,
                                  border: `1px solid ${cardStyles.downloadBorder}`,
                                  gap: 4
                                }}
                                tabIndex={0}
                                onClick={(e) => e.stopPropagation()}
                              >
                                <span
                                  className="font-medium"
                                  style={{
                                    fontFamily: 'Inter, sans-serif',
                                    fontSize: 12,
                                    lineHeight: 1.21,
                                    letterSpacing: '-1.17%',
                                    color: cardStyles.downloadText
                                  }}
                                >
                                  Preview
                                </span>
                                <ChevronDown className="flex-shrink-0" size={13} strokeWidth={2} style={{ color: cardStyles.downloadText }} />
                              </div>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent
                              align="end"
                              className="p-0 min-w-0 w-[120px] rounded-lg"
                              style={{
                                padding: '4px 0',
                                backgroundColor: '#FFFFFF',
                                border: '1px solid #ECECEE',
                                boxShadow: '0px 4px 10px 0px rgba(0, 0, 0, 0.03), 0px 18px 18px 0px rgba(0, 0, 0, 0.03), 0px 40px 24px 0px rgba(0, 0, 0, 0.02), 0px 71px 28px 0px rgba(0, 0, 0, 0.01), 0px 111px 31px 0px rgba(0, 0, 0, 0)'
                              }}
                            >
                              <DropdownMenuItem
                                className="flex cursor-pointer items-center gap-2 rounded-none px-3 py-0 min-h-[34px] focus:bg-accent/50"
                                style={{
                                  fontFamily: 'Roboto, sans-serif',
                                  fontWeight: 400,
                                  fontSize: 13,
                                  lineHeight: 1.3,
                                  color: 'rgba(8, 31, 64, 0.8)'
                                }}
                                onClick={(e) => {
                                  e.stopPropagation()
                                  handlePreview(stageName, displayName, 'report')
                                }}
                              >
                                <Eye className="flex-shrink-0" size={13} strokeWidth={1.5} />
                                Clean File
                              </DropdownMenuItem>
                              <DropdownMenuItem
                                className="flex cursor-pointer items-center gap-2 rounded-none px-3 py-0 min-h-[34px] focus:bg-accent/50"
                                style={{
                                  fontFamily: 'Roboto, sans-serif',
                                  fontWeight: 400,
                                  fontSize: 13,
                                  lineHeight: 1.3,
                                  color: 'rgba(8, 31, 64, 0.8)'
                                }}
                                onClick={(e) => {
                                  e.stopPropagation()
                                  handlePreview(stageName, displayName, 'scorecard')
                                }}
                              >
                                <Eye className="flex-shrink-0" size={13} strokeWidth={1.5} />
                                Scorecard
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                        </div>
                      ) : (
                        <div className="flex items-center gap-1 flex-shrink-0">
                          <div
                            className="flex items-center justify-center gap-1 rounded-full opacity-[0.35] pointer-events-none whitespace-nowrap"
                            style={{
                              padding: '6px 8px 6px 10px',
                              backgroundColor: cardStyles.downloadBg,
                              border: `1px solid ${cardStyles.downloadBorder}`,
                              gap: 4,
                            }}
                          >
                            <span
                              className="font-medium"
                              style={{
                                fontFamily: 'Inter, sans-serif',
                                fontSize: 12,
                                lineHeight: 1.21,
                                color: cardStyles.downloadText
                              }}
                            >
                              Preview
                            </span>
                            <ChevronDown className="flex-shrink-0" size={13} strokeWidth={2} />
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                {showConnector && (
                  <div
                    className="flex-shrink-0 self-center"
                    style={{
                      width: 32,
                      height: 1,
                      ...(isConnectorDotted
                        ? { borderTop: '1px dashed rgba(8, 31, 64, 0.2)', backgroundColor: 'transparent' }
                        : { backgroundColor: index === 2 ? 'rgba(8, 31, 64, 0.3)' : 'rgba(8, 31, 64, 0.1)' })
                    }}
                  />
                )}
              </div>
            )
          })}
        </div>

        {canManageAssignments && selectedStageKey && selectedRole && (
          <div
            className="w-full rounded-xl border mb-6"
            style={{
              borderColor: "rgba(8, 31, 64, 0.08)",
              backgroundColor: "#FFFFFF",
              padding: 12,
            }}
          >
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div
                  className="h-8 w-8 rounded-full flex items-center justify-center text-[11px] font-semibold"
                  style={{
                    backgroundColor: "rgba(8, 31, 64, 0.08)",
                    color: "rgba(8, 31, 64, 0.75)",
                  }}
                >
                  {assignmentLoading ? "..." : getInitials(selectedAssignment?.name)}
                </div>
                <div className="min-w-0">
                  <div className="text-[13px] font-semibold text-[#081F40] truncate">
                    {assignmentLoading ? "Loading assignee..." : selectedAssignment?.name || "No assignee"}
                  </div>
                  <div className="text-[11px] text-[rgba(8,31,64,0.6)] capitalize">
                    {selectedRole}
                  </div>
                </div>
              </div>

              <button
                type="button"
                className="rounded-md px-3 py-1 text-[11px] font-semibold uppercase tracking-wide transition-colors"
                style={{
                  backgroundColor: "#EFF4FF",
                  color: "#2E59D9",
                }}
                onClick={async () => {
                  setReassignExpanded((prev) => !prev)
                }}
              >
                {selectedAssignment ? "Reassign" : "Assign"}
              </button>
            </div>

            {reassignExpanded && (
              <div className="mt-3 flex items-center gap-2">
                <Popover>
                  <PopoverTrigger asChild>
                    <button
                      type="button"
                      className="h-8 flex-1 rounded-md border bg-white px-2 text-left text-sm disabled:opacity-60"
                      style={{ borderColor: "rgba(8, 31, 64, 0.14)" }}
                      disabled={isSavingAssignment}
                    >
                      <span className={reassignUserId ? "text-[#081F40]" : "text-[rgba(8,31,64,0.55)]"}>
                        {userOptions.find((u) => String(u.id) === reassignUserId)?.name ||
                          (isUsersLoading ? "Loading users..." : "Choose user")}
                      </span>
                    </button>
                  </PopoverTrigger>
                  <PopoverContent
                    align="start"
                    className="w-[var(--radix-popover-trigger-width)] p-0"
                    style={{ zIndex: 9999 }}
                  >
                    <Command shouldFilter={false}>
                      <CommandInput
                        placeholder="Search users"
                        value={reassignUserSearch}
                        onValueChange={setReassignUserSearch}
                        className="h-9"
                      />
                      <CommandList className="max-h-[260px]" onWheel={handleUsersWheel}>
                        {!isUsersLoading && userOptions.length === 0 && (
                          <CommandEmpty>No users found.</CommandEmpty>
                        )}
                        <CommandGroup>
                          {userOptions.map((u) => (
                            <CommandItem
                              key={u.id}
                              value={u.name}
                              onSelect={() => setReassignUserId(String(u.id))}
                            >
                              <Check
                                className={`mr-2 h-4 w-4 ${
                                  reassignUserId === String(u.id) ? "opacity-100" : "opacity-0"
                                }`}
                              />
                              <span className="truncate">{u.name}</span>
                            </CommandItem>
                          ))}
                          {(isUsersLoading || isFetchingMoreUsers) && (
                            <div className="px-3 py-2 text-xs text-[rgba(8,31,64,0.55)]">
                              Loading users...
                            </div>
                          )}
                          {!isFetchingMoreUsers && hasMoreUsers && (
                            <div ref={usersLoadMoreRef} className="px-3 py-2 text-xs text-[rgba(8,31,64,0.55)]">
                              Scroll for more
                            </div>
                          )}
                        </CommandGroup>
                      </CommandList>
                    </Command>
                  </PopoverContent>
                </Popover>
                <Button
                  type="button"
                  variant="outline"
                  className="h-8 text-xs"
                  onClick={() => {
                    setReassignExpanded(false)
                    setReassignUserId("")
                  }}
                  disabled={isSavingAssignment}
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  className="h-8 text-xs"
                  disabled={!reassignUserId || isSavingAssignment}
                  onClick={handleAssignOrReassign}
                >
                  {isSavingAssignment ? "Saving..." : "Assign"}
                </Button>
              </div>
            )}
          </div>
        )}

        {/* Analytics Charts — Figma node 126-6836 pixel-perfect */}
        <div className={`grid ${selectedStageKey === 'ai_processing' ? 'grid-cols-2' : 'grid-cols-3'}`}
          style={{ gap: 16 }}>
          {selectedStageKey !== 'ai_processing' && (
            <div
              className="flex flex-col items-center"
              style={{
                borderRadius: 14,
                border: '1px solid rgba(8, 31, 64, 0.05)',
                backgroundColor: 'rgba(8, 31, 64, 0.01)',
                padding: 18,
                gap: 18
              }}
            >
              <div className="flex flex-col w-full" style={{ gap: 24 }}>
                <h3
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 600,
                    fontSize: 14,
                    lineHeight: 1.21,
                    letterSpacing: '-0.01em',
                    color: '#081F40'
                  }}
                >
                  Workflow audit
                </h3>
                <div className="flex flex-col w-full" style={{ gap: 10 }}>
                  {Object.entries(workflowAudit).slice(0, 3).map(([key, value], idx) => {
                    const auditColors: Record<string, string> = {
                      'Agree': '#22A579',
                      'Disagree': '#FF9800',
                      'Adopt Translator': '#22A579',
                      'Accept': '#22A579',
                      'Edit': '#3B00ED',
                      'Hold Decision': '#FF9800',
                      'Reject': '#FF9800',
                      'Uphold Reviewer': '#22A579',
                      'Uphold Translator': '#FF9800',
                      'Accepted': '#22A579',
                      'Rejected': '#EF4444'
                    }
                    const color = auditColors[key] ?? (idx === 0 ? '#22A579' : idx === 1 ? '#FF9800' : '#3B00ED')

                    return (
                      <div
                        key={idx}
                        className="flex items-center justify-between w-full"
                        style={{
                          borderTop: idx > 0 ? '1px solid rgba(8, 31, 64, 0.04)' : undefined,
                          paddingTop: idx > 0 ? 10 : 0
                        }}
                      >
                        <div className="flex items-center" style={{ gap: 8, minWidth: 120 }}>
                          <div
                            className="rounded-full flex-shrink-0"
                            style={{ width: 8, height: 8, backgroundColor: color }}
                          />
                          <span
                            style={{
                              fontFamily: 'Roboto, sans-serif',
                              fontWeight: 400,
                              fontSize: 13,
                              lineHeight: 1.17,
                              letterSpacing: '0.0107em',
                              color: 'rgba(8, 31, 64, 0.7)'
                            }}
                          >
                            {key}
                          </span>
                        </div>
                        <span
                          style={{
                            fontFamily: 'Roboto, sans-serif',
                            fontWeight: 400,
                            fontSize: 13,
                            lineHeight: 1.17,
                            color: '#081F40'
                          }}
                        >
                          {value}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
              <div className="flex justify-center">
                <DonutChart
                  data={Object.fromEntries(Object.entries(workflowAudit).slice(0, 3))}
                  colors={Object.fromEntries(
                    Object.entries(workflowAudit).slice(0, 3).map(([k], i) => {
                      const auditColors: Record<string, string> = {
                        'Agree': '#22A579',
                        'Disagree': '#FF9800',
                        'Adopt Translator': '#22A579',
                        'Accept': '#22A579',
                        'Edit': '#3B00ED',
                        'Hold Decision': '#FF9800',
                        'Reject': '#FF9800',
                        'Uphold Reviewer': '#22A579',
                        'Uphold Translator': '#FF9800',
                        'Accepted': '#22A579',
                        'Rejected': '#EF4444'
                      }
                      return [k, auditColors[k] ?? ['#22A579', '#FF9800', '#3B00ED'][i]]
                    })
                  )}
                />
              </div>
            </div>
          )}

          {/* Error taxonomy */}
          <div
            className="flex flex-col items-center"
            style={{
              borderRadius: 14,
              border: '1px solid rgba(8, 31, 64, 0.05)',
              backgroundColor: 'rgba(8, 31, 64, 0.01)',
              padding: 18,
              gap: 18
            }}
          >
            <div className="flex flex-col w-full" style={{ gap: 24 }}>
              <div
                className="flex items-center justify-between w-full"
                style={{ gap: 24 }}
              >
                <h3
                  style={{
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 600,
                    fontSize: 14,
                    lineHeight: 1.21,
                    letterSpacing: '-0.01em',
                    color: '#081F40'
                  }}
                >
                  Error taxonomy
                </h3>
                {onViewErrorBreakdown && (
                  <button
                    onClick={() => onViewErrorBreakdown(selectedStageKey)}
                    className="flex items-center hover:opacity-80 transition-opacity"
                    style={{ gap: 2 }}
                  >
                    <span
                      style={{
                        fontFamily: 'Inter, sans-serif',
                        fontWeight: 500,
                        fontSize: 12,
                        lineHeight: 1.21,
                        letterSpacing: '-0.0117em',
                        color: '#002C1C'
                      }}
                    >
                      View breakdown
                    </span>
                    <ChevronRight size={13} strokeWidth={2} style={{ color: '#002C1C' }} />
                  </button>
                )}
              </div>
              <div className="flex flex-col w-full" style={{ gap: 10 }}>
                {Object.entries(errorTaxonomy).map(([category, count], idx) => {
                  const taxonomyColors: Record<string, string> = {
                    Accuracy: '#FF9800',
                    Terminology: '#22A579',
                    Style: '#3B00ED',
                    Other: '#EF4444'
                  }
                  const color = taxonomyColors[category] || '#9CA3AF'

                  return (
                    <div
                      key={idx}
                      className="flex items-center justify-between w-full"
                      style={{
                        borderTop: idx > 0 ? '1px solid rgba(8, 31, 64, 0.04)' : undefined,
                        paddingTop: idx > 0 ? 10 : 0
                      }}
                    >
                      <div className="flex items-center" style={{ gap: 8, minWidth: 120 }}>
                        <div
                          className="rounded-full flex-shrink-0"
                          style={{ width: 8, height: 8, backgroundColor: color }}
                        />
                        <span
                          style={{
                            fontFamily: 'Roboto, sans-serif',
                            fontWeight: 400,
                            fontSize: 13,
                            lineHeight: 1.17,
                            letterSpacing: '0.0107em',
                            color: 'rgba(8, 31, 64, 0.7)'
                          }}
                        >
                          {category}
                        </span>
                      </div>
                      <span
                        style={{
                          fontFamily: 'Roboto, sans-serif',
                          fontWeight: 400,
                          fontSize: 13,
                          lineHeight: 1.17,
                          color: '#081F40'
                        }}
                      >
                        {String(count)}
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
            <div className="flex justify-center">
              <DonutChart
                data={errorTaxonomy}
                colors={{
                  Accuracy: '#FF9800',
                  Terminology: '#22A579',
                  Style: '#3B00ED',
                  Other: '#EF4444'
                }}
              />
            </div>
          </div>

          {/* Severity profile */}
          <div
            className="flex flex-col items-center"
            style={{
              borderRadius: 14,
              border: '1px solid rgba(8, 31, 64, 0.05)',
              backgroundColor: 'rgba(8, 31, 64, 0.01)',
              padding: 18,
              gap: 18
            }}
          >
            <div className="flex flex-col w-full" style={{ gap: 24 }}>
              <h3
                style={{
                  fontFamily: 'Inter, sans-serif',
                  fontWeight: 600,
                  fontSize: 14,
                  lineHeight: 1.21,
                  letterSpacing: '-0.01em',
                  color: '#081F40'
                }}
              >
                Severity profile
              </h3>
              <div className="flex flex-col w-full" style={{ gap: 10 }}>
                {Object.entries(severityProfile).map(([severity, count], idx) => {
                  const severityColors: Record<string, string> = {
                    Minor: '#EF4444',
                    Major: '#3B00ED',
                    Critical: '#FF9800'
                  }
                  const color = severityColors[severity] || '#9CA3AF'

                  return (
                    <div
                      key={idx}
                      className="flex items-center justify-between w-full"
                      style={{
                        borderTop: idx > 0 ? '1px solid rgba(8, 31, 64, 0.04)' : undefined,
                        paddingTop: idx > 0 ? 10 : 0
                      }}
                    >
                      <div className="flex items-center" style={{ gap: 8, minWidth: 120 }}>
                        <div
                          className="rounded-full flex-shrink-0"
                          style={{ width: 8, height: 8, backgroundColor: color }}
                        />
                        <span
                          style={{
                            fontFamily: 'Roboto, sans-serif',
                            fontWeight: 400,
                            fontSize: 13,
                            lineHeight: 1.17,
                            letterSpacing: '0.0107em',
                            color: 'rgba(8, 31, 64, 0.7)'
                          }}
                        >
                          {severity}
                        </span>
                      </div>
                      <span
                        style={{
                          fontFamily: 'Roboto, sans-serif',
                          fontWeight: 400,
                          fontSize: 13,
                          lineHeight: 1.17,
                          color: '#081F40'
                        }}
                      >
                        {String(count)}
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
            <div className="flex justify-center">
              <DonutChart
                data={severityProfile}
                colors={{
                  Minor: '#EF4444',
                  Major: '#3B00ED',
                  Critical: '#FF9800'
                }}
              />
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
