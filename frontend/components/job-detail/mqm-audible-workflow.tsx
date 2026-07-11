"use client"

import { AudioLines, Check, CircleAlert, Diamond, ExternalLink, RefreshCw } from "lucide-react"
import { formatDistanceToNow } from "date-fns"
import type { MqmDashboardStepStatus } from "@/services/jobService"

interface MqmAudibleWorkflowProps {
  totalErrors?: number
  qualityScore?: number | null
  isPass?: boolean | null
  workflowProgress?: number
  totalIssues?: number
  lastSyncedAt?: string | null
  aiStepStatus?: MqmDashboardStepStatus
  mqmStepStatus?: MqmDashboardStepStatus
  issuesFound?: number
  connected?: boolean
  partnerUrl?: string | null
  onOpenInMqm?: () => void
  isLoading?: boolean
}

const STEP_STATUS_LABEL: Record<MqmDashboardStepStatus, string> = {
  pending: "Pending",
  in_progress: "In Progress",
  completed: "Completed",
}

function formatLastSynced(iso: string | null | undefined) {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return formatDistanceToNow(date, { addSuffix: true })
}

function Skeleton({ className = "" }: { className?: string }) {
  return <span className={`inline-block animate-pulse rounded bg-[#E5E7EB] ${className}`} />
}

export function MqmAudibleWorkflow({
  totalErrors = 0,
  qualityScore = null,
  isPass = null,
  workflowProgress = 0,
  totalIssues = 0,
  lastSyncedAt = null,
  aiStepStatus = "pending",
  mqmStepStatus = "pending",
  issuesFound,
  connected = false,
  partnerUrl = null,
  onOpenInMqm,
  isLoading = false,
}: MqmAudibleWorkflowProps) {
  const qualityScoreLabel =
    qualityScore == null ? "—" : `${qualityScore.toFixed(2)}%`
  const showQualityBadge = isPass != null
  const qualityBadgeIsPass = isPass === true
  const progressIsComplete = workflowProgress >= 100
  const lastSyncedLabel = formatLastSynced(lastSyncedAt)
  const step1IssueCount = issuesFound ?? totalErrors
  const hasPartnerHref = Boolean(partnerUrl || onOpenInMqm)

  const handleOpenInMqm = () => {
    if (onOpenInMqm) {
      onOpenInMqm()
      return
    }
    if (partnerUrl) {
      window.open(partnerUrl, "_blank", "noopener,noreferrer")
    }
  }

  return (
    <div className="flex flex-col gap-4" style={{ fontFamily: "Inter, sans-serif" }}>
      {/* Workflow summary */}
      <section
        className="rounded-xl border bg-white p-5"
        style={{ borderColor: "rgba(8, 31, 64, 0.06)" }}
      >
        <h3 className="mb-4 text-[14px] font-semibold leading-none text-[#081F40]">
          Workflow summary
        </h3>
        <div className="grid grid-cols-3 gap-6">
          {/* Total errors */}
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#FCE7E4]">
              <CircleAlert className="h-[18px] w-[18px] text-[#E26A5A]" strokeWidth={1.75} />
            </span>
            <div className="flex flex-col gap-1">
              <span className="text-[12px] font-normal text-[#526279]">Total errors</span>
              {isLoading ? (
                <Skeleton className="h-[18px] w-12" />
              ) : (
                <span className="text-[18px] font-semibold leading-none text-[#081F40]">
                  {totalErrors}
                </span>
              )}
            </div>
          </div>

          {/* Quality score */}
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#FEF3C7]">
              <Diamond className="h-[18px] w-[18px] text-[#D97706]" strokeWidth={1.75} />
            </span>
            <div className="flex flex-1 flex-col gap-1">
              <span className="text-[12px] font-normal text-[#526279]">Quality score</span>
              <div className="flex items-center justify-between gap-3">
                {isLoading ? (
                  <Skeleton className="h-[18px] w-20" />
                ) : (
                  <span className="text-[18px] font-semibold leading-none text-[#081F40]">
                    {qualityScoreLabel}
                  </span>
                )}
                {isLoading ? (
                  <Skeleton className="h-[20px] w-14 rounded-full" />
                ) : showQualityBadge ? (
                  qualityBadgeIsPass ? (
                    <span className="inline-flex items-center gap-[6px] rounded-full bg-[#DCFCE7] px-[10px] py-[3px] text-[11px] font-medium text-[#15803D]">
                      Pass
                      <span className="flex h-[14px] w-[14px] items-center justify-center rounded-full bg-[#16A34A] text-white">
                        <Check className="h-[10px] w-[10px]" strokeWidth={2.5} />
                      </span>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-[6px] rounded-full bg-[#FCE7E4] px-[10px] py-[3px] text-[11px] font-medium text-[#C13D2A]">
                      Fail
                      <span className="flex h-[14px] w-[14px] items-center justify-center rounded-full bg-[#E26A5A] text-white">
                        <svg viewBox="0 0 8 8" width="6" height="6" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
                          <path d="M1 1 L7 7 M7 1 L1 7" />
                        </svg>
                      </span>
                    </span>
                  )
                ) : null}
              </div>
            </div>
          </div>

          {/* Workflow progress */}
          <div className="flex items-center gap-3">
            <span
              className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${
                progressIsComplete ? "bg-[#DCFCE7]" : "bg-[#DBEAFE]"
              }`}
            >
              <Check
                className={`h-[18px] w-[18px] ${
                  progressIsComplete ? "text-[#16A34A]" : "text-[#3B82F6]"
                }`}
                strokeWidth={2.25}
              />
            </span>
            <div className="flex flex-1 flex-col gap-[6px]">
              <div className="flex items-center justify-between">
                <span className="text-[12px] font-normal text-[#526279]">Workflow progress</span>
                {isLoading ? (
                  <Skeleton className="h-[20px] w-20 rounded-full" />
                ) : progressIsComplete ? (
                  <span className="inline-flex items-center gap-[6px] rounded-full bg-[#DCFCE7] px-[10px] py-[3px] text-[11px] font-medium text-[#15803D]">
                    <Check className="h-3 w-3" strokeWidth={2.5} />
                    Completed
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-[6px] rounded-full bg-[#DBEAFE] px-[10px] py-[3px] text-[11px] font-medium text-[#1D4ED8]">
                    <span className="h-[6px] w-[6px] rounded-full bg-[#3B82F6]" />
                    In Progress
                  </span>
                )}
              </div>
              {isLoading ? (
                <Skeleton className="h-[18px] w-16" />
              ) : (
                <span className="text-[18px] font-semibold leading-none text-[#081F40]">
                  {workflowProgress.toFixed(2)}%
                </span>
              )}
              <div className="h-[6px] w-full overflow-hidden rounded-full bg-[#E8EBEF]">
                {isLoading ? null : (
                  <div
                    className={`h-full rounded-full ${
                      progressIsComplete ? "bg-[#16A34A]" : "bg-[#3B82F6]"
                    }`}
                    style={{ width: `${Math.min(100, Math.max(0, workflowProgress))}%` }}
                  />
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Workflow progress steps */}
      <section className="flex flex-col gap-3">
        <h3 className="text-[14px] font-semibold leading-none text-[#081F40]">
          Workflow progress
        </h3>
        <div className="flex items-stretch gap-3">
          {/* Step 1 — AI Error Detection */}
          <div
            className="relative flex flex-1 flex-col gap-4 rounded-xl border p-4"
            style={{
              borderColor:
                aiStepStatus === "completed"
                  ? "rgba(22, 163, 74, 0.25)"
                  : "rgba(59, 130, 246, 0.3)",
              background:
                aiStepStatus === "completed"
                  ? "linear-gradient(135deg, rgba(22, 163, 74, 0.05) 0%, rgba(255, 255, 255, 1) 60%)"
                  : "linear-gradient(135deg, rgba(59, 130, 246, 0.05) 0%, rgba(255, 255, 255, 1) 60%)",
            }}
          >
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-3">
                <span
                  className={`flex h-7 w-7 items-center justify-center rounded-[6px] text-[13px] font-semibold text-white ${
                    aiStepStatus === "completed" ? "bg-[#16A34A]" : "bg-[#3B82F6]"
                  }`}
                >
                  1
                </span>
                <span className="text-[14px] font-semibold text-[#081F40]">
                  AI Error Detection
                </span>
              </div>
              {isLoading ? (
                <Skeleton className="h-6 w-6 rounded-full" />
              ) : aiStepStatus === "completed" ? (
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#16A34A] text-white">
                  <Check className="h-[14px] w-[14px]" strokeWidth={2.5} />
                </span>
              ) : null}
            </div>
            <div className="flex items-end justify-between gap-4">
              <p className="max-w-[300px] text-[12px] leading-[1.5] text-[#526279]">
                AI scans the content to detect potential issues based on quality guidelines.
              </p>
              <div className="flex flex-col items-end gap-1">
                <span className="text-[11px] text-[#526279]">Issues found</span>
                {isLoading ? (
                  <Skeleton className="h-[18px] w-10" />
                ) : (
                  <span className="text-[18px] font-semibold leading-none text-[#081F40]">
                    {step1IssueCount}
                  </span>
                )}
              </div>
            </div>
            <div>
              {isLoading ? (
                <Skeleton className="h-[20px] w-24 rounded-full" />
              ) : (
                <span
                  className={`inline-flex items-center gap-[6px] rounded-full bg-white px-[10px] py-[3px] text-[11px] font-medium ${
                    aiStepStatus === "completed"
                      ? "text-[#15803D] ring-1 ring-[rgba(22,163,74,0.2)]"
                      : "text-[#1D4ED8] ring-1 ring-[rgba(59,130,246,0.2)]"
                  }`}
                >
                  <span
                    className={`h-[6px] w-[6px] rounded-full ${
                      aiStepStatus === "completed" ? "bg-[#16A34A]" : "bg-[#3B82F6]"
                    }`}
                  />
                  {STEP_STATUS_LABEL[aiStepStatus]}
                </span>
              )}
            </div>
          </div>

          {/* Connector */}
          <div className="flex flex-col items-center justify-center">
            <span
              className={`flex h-6 w-6 items-center justify-center rounded-full text-white ${
                aiStepStatus === "completed" ? "bg-[#16A34A]" : "bg-[#CBD5E1]"
              }`}
            >
              <Check className="h-[14px] w-[14px]" strokeWidth={2.5} />
            </span>
          </div>

          {/* Step 2 — MQM Audible AI */}
          <div
            className="relative flex flex-1 flex-col gap-4 rounded-xl border p-4"
            style={{
              borderColor:
                mqmStepStatus === "completed"
                  ? "rgba(22, 163, 74, 0.25)"
                  : "rgba(59, 130, 246, 0.3)",
              background:
                mqmStepStatus === "completed"
                  ? "linear-gradient(135deg, rgba(22, 163, 74, 0.05) 0%, rgba(255, 255, 255, 1) 60%)"
                  : "linear-gradient(135deg, rgba(59, 130, 246, 0.05) 0%, rgba(255, 255, 255, 1) 60%)",
            }}
          >
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-3">
                <span
                  className={`flex h-7 w-7 items-center justify-center rounded-[6px] text-[13px] font-semibold text-white ${
                    mqmStepStatus === "completed" ? "bg-[#16A34A]" : "bg-[#3B82F6]"
                  }`}
                >
                  2
                </span>
                <span className="text-[14px] font-semibold text-[#081F40]">
                  MQM Audible AI
                </span>
              </div>
              <span className="flex h-7 w-7 items-center justify-center rounded-[6px] bg-white ring-1 ring-[rgba(59,130,246,0.2)]">
                <AudioLines className="h-[16px] w-[16px] text-[#3B82F6]" strokeWidth={1.75} />
              </span>
            </div>
            <p className="text-[12px] leading-[1.5] text-[#526279]">
              Review and score errors in MQM Audible AI.
              <br />
              Changes will be synced in real-time.
            </p>
            <div>
              {isLoading ? (
                <Skeleton className="h-[20px] w-24 rounded-full" />
              ) : (
                <span
                  className={`inline-flex items-center gap-[6px] rounded-full bg-white px-[10px] py-[3px] text-[11px] font-medium ${
                    mqmStepStatus === "completed"
                      ? "text-[#15803D] ring-1 ring-[rgba(22,163,74,0.2)]"
                      : "text-[#1D4ED8] ring-1 ring-[rgba(59,130,246,0.2)]"
                  }`}
                >
                  <span
                    className={`h-[6px] w-[6px] rounded-full ${
                      mqmStepStatus === "completed" ? "bg-[#16A34A]" : "bg-[#3B82F6]"
                    }`}
                  />
                  {STEP_STATUS_LABEL[mqmStepStatus]}
                </span>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* MQM Audible AI connection card */}
      <section
        className="flex items-start justify-between gap-4 rounded-xl border bg-white p-4"
        style={{ borderColor: "rgba(8, 31, 64, 0.06)" }}
      >
        <div className="flex items-start gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#3B82F6] text-white">
            <AudioLines className="h-[18px] w-[18px]" strokeWidth={1.75} />
          </span>
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2">
              <span className="text-[14px] font-semibold text-[#081F40]">MQM Audible AI</span>
              {isLoading ? (
                <Skeleton className="h-[20px] w-24 rounded-full" />
              ) : connected ? (
                <span className="inline-flex items-center gap-[6px] rounded-full bg-[#DCFCE7] px-[10px] py-[3px] text-[11px] font-medium text-[#15803D]">
                  <span className="h-[6px] w-[6px] rounded-full bg-[#16A34A]" />
                  Connected
                </span>
              ) : (
                <span className="inline-flex items-center gap-[6px] rounded-full bg-[#F2F4F7] px-[10px] py-[3px] text-[11px] font-medium text-[#526279]">
                  <span className="h-[6px] w-[6px] rounded-full bg-[#94A3B8]" />
                  Not connected
                </span>
              )}
            </div>
            <p className="text-[12px] leading-[1.5] text-[#526279]">
              Review and score errors in MQM Audible AI. Changes will be synced here in
              real-time.
            </p>
            <div className="mt-2 inline-flex w-fit items-center gap-2 rounded-full bg-[#F2F4F7] px-3 py-[5px]">
              <span className="text-[11px] font-medium text-[#526279]">Total issues</span>
              {isLoading ? (
                <Skeleton className="h-[16px] w-8 rounded-full" />
              ) : (
                <span className="rounded-full bg-white px-[8px] py-[1px] text-[11px] font-semibold text-[#081F40]">
                  {totalIssues}
                </span>
              )}
            </div>
          </div>
        </div>
        <div className="flex flex-col items-end gap-3">
          <button
            type="button"
            onClick={handleOpenInMqm}
            disabled={!hasPartnerHref}
            className="inline-flex items-center gap-[6px] rounded-[8px] border border-[#3B82F6] bg-white px-3 py-[7px] text-[12px] font-medium text-[#3B82F6] transition hover:bg-[#EFF6FF] disabled:cursor-not-allowed disabled:opacity-50"
          >
            Open in MQM Audible AI
            <ExternalLink className="h-3 w-3" strokeWidth={2} />
          </button>
          <span className="inline-flex items-center gap-[6px] text-[11px] text-[#526279]">
            Last synced:{" "}
            {isLoading ? <Skeleton className="h-3 w-16" /> : lastSyncedLabel ?? "Never"}
            <RefreshCw className="h-3 w-3" strokeWidth={1.75} />
          </span>
        </div>
      </section>
    </div>
  )
}
