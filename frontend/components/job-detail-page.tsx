"use client"

import { useState, useEffect, useRef } from "react"
import { Card } from "./ui/card"
import { Button } from "./ui/button"
import { Users, Calendar, FileText, Globe, Target, CheckCircle, CheckCircle2, Clock, XCircle, Bot, Eye, Download, FileDown, FileSpreadsheet, AlertTriangle, Info, ScrollText, Loader2 } from "lucide-react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "./ui/dialog"
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem } from "./ui/dropdown-menu"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "./ui/tooltip"
import { getJobFileDetails, getJobsCurrentStatus, downloadJobFile, getProcessingStatistics, downloadScorecard, submitFirstReviewerStage, submitTranslatorStage, submitReviewer2Stage, submitArbitratorStage, getJobAssignment, updateJobAssignment, getJobDetails, generateProcessingReport, getProcessingReport, downloadProcessingReport, getMqmAudibleDashboard, type MqmAudibleDashboard } from '@/services/jobService'
import { getUsers } from '@/services/userService'
import { useAppSelector } from '@/store/hooks'
import { Skeleton } from "./ui/skeleton"
import { toast } from "@/lib/toast"
import { SubmitStageConfirmationModal } from "./job-reviewer/components/SubmitStageConfirmationModal"
import { ReassignDialog } from "./job-detail/ReassignDialog"
import { ErrorBreakdownDialog } from "./job-detail/ErrorBreakdownDialog"
import { ErrorTaxonomySidebar } from "./job-detail/error-taxonomy-sidebar"
import { WorkflowAnalyticsSection } from "./job-detail/workflow-analytics-section"
import { WorkflowAnalyticsSkeleton } from "./job-detail/workflow-analytics-skeleton"
import { MqmAudibleWorkflow } from "./job-detail/mqm-audible-workflow"


interface JobDetailPageProps {
  job: {
    id: string;
    name: string;
    language: string;
    stages: any[];
    status: "pending" | "in-progress" | "review" | "completed" | "on-hold";
    progress: number;
  };
  onBack: () => void;
  /** When provided (e.g. from wrapper), avoids a duplicate getJobFileDetails call */
  initialFileDetails?: {
    job_id: number;
    job_name?: string;
    created_at?: string;
    total_segments: number;
    total_words: number;
    total_file_segments: number;
    total_file_words: number;
    source_language: string;
    target_language: string;
    project_id?: number;
    project_name?: string;
  } | null;
  /** When true (e.g. from /jobs/[id] wrapper), file details are only used from initialFileDetails once loaded */
  skipFileDetailsFetch?: boolean;
  /** When true, renders the static MQM Audible AI workflow variant and skips all API calls. Driven by ?job=mqm. */
  isMqmDemoJob?: boolean;
}

export function JobDetailPage({ job, onBack, initialFileDetails, skipFileDetailsFetch, isMqmDemoJob = false }: JobDetailPageProps) {
  type DownloadState = {
    status: "idle" | "loading" | "success"
  }

  const { token, user } = useAppSelector((s: any) => s.auth);
  const [jobScore, setJobScore] = useState<any>(null);
  const [jobScoreLoading, setJobScoreLoading] = useState<boolean>(false);
  const [fileDetails, setFileDetails] = useState<{
    job_id: number;
    job_name?: string;
    created_at?: string;
    total_segments: number;
    total_words: number;
    total_file_segments: number;
    total_file_words: number;
    source_language: string;
    target_language: string;
    project_id?: number;
    project_name?: string;
  } | null>(initialFileDetails ?? null);
  const [isMetaLoading, setIsMetaLoading] = useState<boolean>(!initialFileDetails && !skipFileDetailsFetch);
  const [jobMetadata, setJobMetadata] = useState<{
    id?: number;
    name?: string;
    created_by?: {
      id?: number;
      email?: string;
      display_name?: string;
      role?: string;
    };
  } | null>(null);

  const getDownloadExtension = (headers: Headers, fallbackExtension = ".xlsx") => {
    const headerValue = headers.get("X-File-Extension")?.trim();

    if (!headerValue) {
      return fallbackExtension;
    }

    const normalizedExtension = headerValue.startsWith(".") ? headerValue : `.${headerValue}`;
    return /^[.][a-z0-9]+$/i.test(normalizedExtension) ? normalizedExtension : fallbackExtension;
  };

  // Submit stage confirmation modal state
  const [submitModalOpen, setSubmitModalOpen] = useState(false);
  const [stageToSubmit, setStageToSubmit] = useState<any>(null);
  const [isSubmittingStage, setIsSubmittingStage] = useState(false);

  // Quality framework scores from API
  const [qualityScores, setQualityScores] = useState<Record<string, any>>({})

  // Workflow graph data from API
  const [workflowGraphData, setWorkflowGraphData] = useState<any>(null)
  const [stageProgressData, setStageProgressData] = useState<any>(null)

  // Processing log report
  const [hasReport, setHasReport] = useState(false)
  const [reportGenerationLoading, setReportGenerationLoading] = useState(false)
  const [reportDownloadState, setReportDownloadState] = useState<DownloadState>({ status: "idle" })
  const [reportChecked, setReportChecked] = useState(false)
  const reportDownloadSuccessTimerRef = useRef<ReturnType<typeof window.setTimeout> | null>(null)

  // Error taxonomy breakdown sidebar (View breakdown) — stage key for which breakdown is shown
  const [errorTaxonomySidebarOpen, setErrorTaxonomySidebarOpen] = useState(false)
  const [errorTaxonomyStageKey, setErrorTaxonomyStageKey] = useState<string | null>(null)

  // MQM Audible dashboard payload (only fetched when isMqmDemoJob)
  const [mqmDashboard, setMqmDashboard] = useState<MqmAudibleDashboard | null>(null)
  const [mqmDashboardFetchedAt, setMqmDashboardFetchedAt] = useState<string | null>(null)
  const [mqmDashboardInitialLoading, setMqmDashboardInitialLoading] = useState<boolean>(false)

  useEffect(() => {
    const jobId = job?.id ? Number(job.id) : null;
    if (!jobId || Number.isNaN(jobId) || !isMqmDemoJob) {
      setMqmDashboard(null);
      setMqmDashboardFetchedAt(null);
      setMqmDashboardInitialLoading(false);
      return;
    }
    let mounted = true;
    setMqmDashboardInitialLoading(true);
    const load = async () => {
      const res = await getMqmAudibleDashboard(jobId);
      if (!mounted) return;
      if (res.success) {
        setMqmDashboard(res.data);
        setMqmDashboardFetchedAt(res.meta?.timestamp ?? new Date().toISOString());
      } else {
        setMqmDashboard(null);
        setMqmDashboardFetchedAt(null);
      }
      setMqmDashboardInitialLoading(false);
    };
    load();
    const intervalId = window.setInterval(load, 30_000);
    return () => {
      mounted = false;
      window.clearInterval(intervalId);
    };
  }, [job?.id, isMqmDemoJob]);

  // Single coordinated fetch: getJobDetails (score + workflow + quality + project) and optionally getJobFileDetails
  useEffect(() => {
    const jobId = job?.id ? Number(job.id) : null;
    if (!jobId || Number.isNaN(jobId)) return;
    if (isMqmDemoJob) {
      setJobMetadata({
        id: jobId,
        name: "MQM Audible AI Demo",
        created_by: { id: 1, email: "jawad@gmail.com", display_name: "jawad jawad", role: "project_manager" },
      });
      setJobScoreLoading(false);
      return;
    }

    let mounted = true;
    setJobScoreLoading(true);

    const load = async () => {
      try {
        const res = await getJobDetails(jobId) as any;
        if (!mounted) return;

        setJobScore(res);
        if (res?.data?.quality_framework_scores) setQualityScores(res.data.quality_framework_scores);
        if (res?.data?.workflow_graph_data) setWorkflowGraphData(res.data.workflow_graph_data);
        if (res?.data?.stage_progress) setStageProgressData(res.data.stage_progress);
        if (res?.data?.project) {
          const p = res.data.project;
          setJobMetadata({
            id: p.id ?? p.project_id,
            name: p.project_name ?? p.name,
            created_by: res?.data?.created_by ?? undefined,
          });
        } else if (res?.data?.created_by) {
          setJobMetadata((prev) => (prev ? { ...prev, created_by: res.data.created_by } : { created_by: res.data.created_by }));
        }
      } catch (err) {
        if (!mounted) return;
        setJobScore(null);
      } finally {
        if (!mounted) return;
        setJobScoreLoading(false);
      }
    };

    load();
    return () => { mounted = false; };
  }, [job?.id]);

  // File details: use initial from wrapper or fetch once (skip when wrapper will supply)
  useEffect(() => {
    const jobId = job?.id ? Number(job.id) : null;
    if (!jobId || Number.isNaN(jobId)) return;
    if (isMqmDemoJob) {
      if (initialFileDetails) setFileDetails(initialFileDetails);
      setIsMetaLoading(false);
      return;
    }
    if (initialFileDetails != null) {
      setFileDetails(initialFileDetails);
      setIsMetaLoading(false);
      return;
    }
    if (skipFileDetailsFetch) {
      setIsMetaLoading(false);
      return;
    }
    let mounted = true;
    setIsMetaLoading(true);
    getJobFileDetails(jobId).then((res) => {
      if (!mounted) return;
      setFileDetails(res.success && res.data ? res.data : null);
    }).finally(() => {
      if (mounted) setIsMetaLoading(false);
    });
    return () => { mounted = false; };
  }, [job?.id, initialFileDetails, skipFileDetailsFetch]);

  useEffect(() => {
    const jobId = job?.id ? Number(job.id) : null;
    if (!jobId || Number.isNaN(jobId)) return;
    if (isMqmDemoJob) {
      setReportChecked(true);
      return;
    }
    let mounted = true;
    getProcessingReport(jobId).then((res: any) => {
      if (!mounted) return;
      if (res?.has_report) setHasReport(true);
    }).catch(() => {}).finally(() => { if (mounted) setReportChecked(true); });
    return () => { mounted = false; };
  }, [job?.id]);

  useEffect(() => {
    return () => {
      if (reportDownloadSuccessTimerRef.current) {
        window.clearTimeout(reportDownloadSuccessTimerRef.current)
      }
    };
  }, []);

  const handleGenerateReport = async () => {
    const jobId = job?.id ? Number(job.id) : null;
    if (!jobId) return;
    setReportGenerationLoading(true);
    try {
      const res = await generateProcessingReport(jobId) as any;
      if (res?.success) {
        setHasReport(true);
        toast.success("Processing log report generated");
      } else {
        toast.error(res?.error || "Failed to generate report");
      }
    } catch {
      toast.error("Failed to generate report");
    } finally {
      setReportGenerationLoading(false);
    }
  };

  const handleDownloadReport = async () => {
    const jobId = job?.id ? Number(job.id) : null;
    if (!jobId || reportDownloadState.status === "loading") return;

    if (reportDownloadSuccessTimerRef.current) {
      window.clearTimeout(reportDownloadSuccessTimerRef.current);
      reportDownloadSuccessTimerRef.current = null;
    }

    setReportDownloadState({ status: "loading" });
    try {
      const { blob } = await downloadProcessingReport(jobId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `job_${jobId}_processing_report.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      setReportDownloadState({ status: "success" });
      reportDownloadSuccessTimerRef.current = window.setTimeout(() => {
        setReportDownloadState((current) => (current.status === "success" ? { status: "idle" } : current));
        reportDownloadSuccessTimerRef.current = null;
      }, 1800);
    } catch {
      toast.error("Failed to download report");
      setReportDownloadState({ status: "idle" });
    }
  };

  const jobDetails = {
    ...job,
    sourceLanguage: "English (US)",
    targetLanguage: job.language,
    createdBy: "John Smith",
    createdOn: "Nov 25, 2024",
    dueDate: "Dec 15, 2024",
    wordCount: 12450,
    fileType: "XLIFF",
    priority: "high" as const,
  };

  const totalTasks = 50;

  const workflowData = {
    aiProcessing: {
      totalSegments: 1250,
      evaluatedSegments: 1250,
      flaggedSegments: 89,
      totalErrors: 156,
      errorBreakdown: [
        { severity: "critical" as const, category: "Grammar", count: 23 },
        { severity: "major" as const, category: "Terminology", count: 45 },
        { severity: "minor" as const, category: "Style", count: 67 },
        { severity: "suggestion" as const, category: "Fluency", count: 21 },
      ],
      status: "completed" as const,
    },
    reviewer1: {
      errorsGiven: 156,
      acceptedErrors: 156,
      rejectedErrors: 0,
      editedErrors: 0,
      status: "completed" as const,
      assignedTo: "Sarah Johnson",
    },
    translator: {
      errorsGiven: 0,
      acceptedErrors: 0,
      rejectedErrors: 0,
      status: "pending" as const,
      needsAssignment: true,
    },
    reviewer2: {
      errorsGiven: 0,
      acceptedErrors: 0,
      rejectedErrors: 0,
      editedErrors: 0,
      status: "pending" as const,
      needsAssignment: true,
    },
    adjudication: {
      errorsGiven: 0,
      preferencesApplied: 0,
      status: "pending" as const,
    },
  };

  return (
    <div className="min-h-screen bg-white">
      {/* Sidebar */}
      {/* <AppSidebar currentPage="jobs" showBackButton={true} backButtonText="Back to Jobs" onBack={onBack} /> */}

      {/* Main Content */}
      <div className="flex-1 flex flex-col">
        <main className="flex-1 overflow-auto">
          <div className="w-full space-y-4 px-6 py-4">
            {/* Job info cards – Figma Frame 126:7365 (CREATED BY, LANGUAGES, PROJECT SCOPE, ANALYSIS SCOPE) */}
            <section className="flex flex-col gap-3" style={{ fontFamily: "Inter, sans-serif" }}>
              <div className="flex flex-1 flex-row items-stretch gap-3">
                {/* CREATED BY */}
                <div
                  className="flex min-w-0 flex-1 flex-col gap-[18px] rounded-xl border p-[18px]"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                  }}
                >
                  <div className="flex flex-row items-center justify-start gap-2">
                    <span
                      className="uppercase"
                      style={{
                        fontSize: 11,
                        fontWeight: 500,
                        lineHeight: 1.21,
                        color: "rgba(8, 31, 64, 0.8)",
                      }}
                    >
                      Created by
                    </span>
                  </div>
                  <div className="flex flex-col gap-3">
                    <span
                      style={{
                        fontSize: 15,
                        fontWeight: 600,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {jobMetadata?.created_by?.display_name ?? (isMetaLoading ? "..." : "—")}
                    </span>
                    <span
                      style={{
                        fontSize: 12,
                        fontWeight: 400,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {fileDetails?.created_at
                        ? (() => {
                          const d = new Date(fileDetails.created_at);
                          return `${d.getDate()} ${d.toLocaleString("en", { month: "short" })}, ${d.getFullYear()}`;
                        })()
                        : isMetaLoading
                          ? "..."
                          : "—"}
                    </span>
                  </div>
                </div>

                {/* LANGUAGES */}
                <div
                  className="flex min-w-0 flex-1 flex-col gap-[18px] rounded-xl border p-[18px]"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                  }}
                >
                  <div className="flex flex-row items-center justify-start gap-2">
                    <span
                      className="uppercase"
                      style={{
                        fontSize: 11,
                        fontWeight: 500,
                        lineHeight: 1.21,
                        color: "rgba(8, 31, 64, 0.8)",
                      }}
                    >
                      Languages
                    </span>
                  </div>
                  <div className="flex flex-col gap-3">
                    <span
                      style={{
                        fontSize: 15,
                        fontWeight: 600,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {fileDetails
                        ? `${(fileDetails.source_language || "").toUpperCase()} → ${(fileDetails.target_language || "").toUpperCase()}`
                        : isMetaLoading
                          ? "..."
                          : "—"}
                    </span>
                  </div>
                </div>

                {/* PROJECT SCOPE */}
                <div
                  className="flex min-w-0 flex-1 flex-col gap-[18px] rounded-xl border p-[18px]"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                  }}
                >
                  <div className="flex flex-row items-center justify-start gap-2">
                    <span
                      className="uppercase"
                      style={{
                        fontSize: 11,
                        fontWeight: 500,
                        lineHeight: 1.21,
                        color: "rgba(8, 31, 64, 0.8)",
                      }}
                    >
                      Full scope
                    </span>
                  </div>
                  <div className="flex flex-col gap-3">
                    <span
                      style={{
                        fontSize: 15,
                        fontWeight: 600,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {fileDetails
                        ? `${fileDetails.total_file_words.toLocaleString()} Words`
                        : isMetaLoading
                          ? "..."
                          : "—"}
                    </span>
                    <span
                      style={{
                        fontSize: 12,
                        fontWeight: 400,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {fileDetails
                        ? `${fileDetails.total_file_segments.toLocaleString()} Segments`
                        : isMetaLoading
                          ? "..."
                          : "—"}
                    </span>
                  </div>
                </div>

                {/* ANALYSIS SCOPE */}
                <div
                  className="flex min-w-0 flex-1 flex-col gap-[18px] rounded-xl border p-[18px]"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                  }}
                >
                  <div className="flex flex-row items-center justify-start gap-2">
                    <span
                      className="uppercase"
                      style={{
                        fontSize: 11,
                        fontWeight: 500,
                        lineHeight: 1.21,
                        color: "rgba(8, 31, 64, 0.8)",
                      }}
                    >
                      Analysis scope
                    </span>
                  </div>
                  <div className="flex flex-col gap-3">
                    <span
                      style={{
                        fontSize: 15,
                        fontWeight: 600,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {fileDetails
                        ? `${fileDetails.total_words.toLocaleString()} Words`
                        : isMetaLoading
                          ? "..."
                          : "—"}
                    </span>
                    <span
                      style={{
                        fontSize: 12,
                        fontWeight: 400,
                        lineHeight: 1.21,
                        color: "#081F40",
                      }}
                    >
                      {fileDetails
                        ? `${fileDetails.total_segments.toLocaleString()} Segments`
                        : isMetaLoading
                          ? "..."
                          : "—"}
                    </span>
                  </div>
                </div>

                {/* PROCESSING LOG */}
                <div
                  className="flex min-w-0 flex-1 flex-col gap-[18px] rounded-xl border p-[18px]"
                  style={{
                    background: "rgba(8, 31, 64, 0.02)",
                    borderColor: "rgba(8, 31, 64, 0.04)",
                  }}
                >
                  <div className="flex flex-row items-center justify-start gap-2">
                    <ScrollText className="h-3.5 w-3.5" style={{ color: "rgba(8, 31, 64, 0.8)" }} />
                    <span
                      className="uppercase"
                      style={{
                        fontSize: 11,
                        fontWeight: 500,
                        lineHeight: 1.21,
                        color: "rgba(8, 31, 64, 0.8)",
                      }}
                    >
                      Processing log
                    </span>
                  </div>
                  <div className="flex flex-col gap-3">
                    {hasReport ? (
                      <div className="flex flex-row items-center gap-2">
                        <button
                          type="button"
                          onClick={handleDownloadReport}
                          disabled={reportDownloadState.status === "loading"}
                          className="inline-flex items-center rounded-full border border-[#c2d1df] bg-white text-[#0f223d] transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-80"
                          style={{ padding: "6px 10px 6px 12px", gap: 4 }}
                        >
                          <span className="text-xs font-medium leading-[1.21]">Download</span>
                          {reportDownloadState.status === "loading" ? (
                            <Loader2 className="animate-spin" size={13} strokeWidth={2} />
                          ) : reportDownloadState.status === "success" ? (
                            <CheckCircle2 className="text-emerald-600" size={13} strokeWidth={2} />
                          ) : (
                            <Download size={13} strokeWidth={1.5} />
                          )}
                        </button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-7 gap-1.5 text-xs text-muted-foreground"
                          onClick={handleGenerateReport}
                          disabled={reportGenerationLoading}
                        >
                          {reportGenerationLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
                          Regenerate
                        </Button>
                      </div>
                    ) : (
                      <Button
                        variant="outline"
                        size="sm"
                        className="h-7 w-fit gap-1.5 text-xs"
                        onClick={handleGenerateReport}
                        disabled={reportGenerationLoading || !reportChecked}
                      >
                        {reportGenerationLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <FileDown className="h-3 w-3" />}
                        Generate Report
                      </Button>
                    )}
                  </div>
                </div>
              </div>
            </section>

            {/* Workflow Analytics Section */}
            {isMqmDemoJob ? (
              (() => {
                const aiStep = mqmDashboard?.workflow_steps?.find((s) => s.key === "ai_error_detection");
                const mqmStep = mqmDashboard?.workflow_steps?.find((s) => s.key === "mqm_audible_ai");
                return (
                  <MqmAudibleWorkflow
                    totalErrors={mqmDashboard?.workflow_summary.total_errors ?? 0}
                    qualityScore={mqmDashboard?.workflow_summary.quality_score ?? null}
                    isPass={mqmDashboard?.workflow_summary.is_pass ?? null}
                    workflowProgress={mqmDashboard?.workflow_summary.workflow_progress_percent ?? 0}
                    aiStepStatus={aiStep?.status ?? "pending"}
                    mqmStepStatus={mqmStep?.status ?? "pending"}
                    issuesFound={aiStep?.issues_found}
                    connected={mqmDashboard?.mqm_audible.connected ?? false}
                    totalIssues={mqmDashboard?.mqm_audible.total_issues ?? 0}
                    lastSyncedAt={mqmDashboard?.mqm_audible.last_synced_at ?? mqmDashboardFetchedAt}
                    partnerUrl={
                      mqmDashboard?.mqm_audible.partner_url ??
                      process.env.NEXT_PUBLIC_MQM_AUDIBLE_URL ??
                      null
                    }
                    isLoading={mqmDashboardInitialLoading}
                  />
                );
              })()
            ) : workflowGraphData && stageProgressData ? (
              <WorkflowAnalyticsSection
                workflowGraphData={workflowGraphData}
                qualityFrameworkScores={qualityScores}
                stageProgress={stageProgressData}
                totalErrors={(() => {
                  // Get the latest stage's total errors (not sum, as each stage shows cumulative errors)
                  const stages = ['arbitrator', 'reviewer_2', 'translator', 'reviewer_1', 'ai_processing']
                  for (const stage of stages) {
                    if (workflowGraphData[stage]?.total_errors !== undefined) {
                      return workflowGraphData[stage].total_errors
                    }
                  }
                  return 0
                })()}
                currentStage={
                  stageProgressData?.stages?.find((s: { is_current?: boolean; name?: string }) => s.is_current)?.name
                  ?? jobScore?.data?.current_stage
                  ?? jobScore?.data?.current_step
                  ?? ''
                }
                jobId={Number(job.id)}
                userRole={user?.role}
                onDownload={async (stageName, type) => {
                  try {
                    const stageTypeMap: Record<string, string> = {
                      'ai_processing': 'ai_processed',
                      'reviewer_1': 'first_review_processed',
                      'translator': 'translator_processed',
                      'reviewer_2': 'reviewer2_processed',
                      'arbitrator': 'arbitrator_processed'
                    }

                    if (type === 'file') {
                      const fileType = stageTypeMap[stageName] || 'original'
                      const { blob, headers } = await downloadJobFile(Number(job.id), fileType as any, token)
                      const extension = getDownloadExtension(headers)
                      const url = window.URL.createObjectURL(blob)
                      const a = document.createElement('a')
                      a.href = url
                      a.download = `${job.name || 'job'}_${fileType}${extension}`
                      document.body.appendChild(a)
                      a.click()
                      a.remove()
                      window.URL.revokeObjectURL(url)
                    } else if (type === 'scorecard') {
                      const resultTypeMap: Record<string, string> = {
                        'ai_processing': 'ai_results',
                        'reviewer_1': 'first_review_results',
                        'translator': 'translator_results',
                        'reviewer_2': 'reviewer2_results',
                        'arbitrator': 'arbitrator_results'
                      }
                      const resultType = resultTypeMap[stageName] || 'ai_results'
                      const { blob, headers } = await downloadScorecard(Number(job.id), resultType as any, token)
                      const extension = getDownloadExtension(headers)
                      const url = window.URL.createObjectURL(blob)
                      const a = document.createElement('a')
                      a.href = url
                      a.download = `${job.name || 'job'}_${resultType}_scorecard${extension}`
                      document.body.appendChild(a)
                      a.click()
                      a.remove()
                      window.URL.revokeObjectURL(url)
                    }
                    return true
                  } catch (err) {
                    console.error('Download failed:', err)
                    toast.error('Failed to download file')
                    return false
                  }
                }}
                onViewErrorBreakdown={(stageKey) => {
                  setErrorTaxonomyStageKey(stageKey ?? null)
                  setErrorTaxonomySidebarOpen(true)
                }}
              />
            ) : (
              <WorkflowAnalyticsSkeleton />
            )}

          </div>
        </main>
      </div>

      <ErrorTaxonomySidebar
        open={errorTaxonomySidebarOpen}
        onOpenChange={setErrorTaxonomySidebarOpen}
        errorTaxonomyDetails={
          errorTaxonomyStageKey && workflowGraphData?.[errorTaxonomyStageKey]?.error_taxonomy_details
            ? workflowGraphData[errorTaxonomyStageKey].error_taxonomy_details
            : null
        }
      />
    </div>
  );
}
