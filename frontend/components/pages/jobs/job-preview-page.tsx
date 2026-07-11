"use client"

import { useEffect, useMemo, useState } from "react"
import { useParams, useSearchParams } from "next/navigation"
import { CheckCircle2, Download, Loader2 } from "lucide-react"
import { Skeleton } from "@/components/ui/skeleton"
import { toast } from "@/lib/toast"
import {
  downloadJobFile,
  downloadScorecard,
  getErrorReportPreview,
  getScorecardPreview,
  type ErrorReportFileType,
  type PreviewTableResponse,
  type ScorecardResultType,
} from "@/services/jobService"
import { useAppSelector } from "@/store/hooks"

const SCORECARD_RESULT_TYPE_MAP: Record<string, ScorecardResultType> = {
  ai_processing: "ai_results",
  reviewer_1: "first_review_results",
  translator: "translator_results",
  reviewer_2: "reviewer2_results",
  arbitrator: "arbitrator_results",
}

const REPORT_FILE_TYPE_MAP: Record<string, ErrorReportFileType> = {
  ai_processing: "ai_processed",
  reviewer_1: "first_review_processed",
  translator: "translator_processed",
  reviewer_2: "reviewer2_processed",
  arbitrator: "arbitrator_processed",
}

const DOWNLOAD_FILE_TYPE_MAP: Record<string, "original" | "ai_processed" | "first_review_processed" | "translator_processed" | "reviewer2_processed" | "arbitrator_processed"> = {
  ai_processing: "ai_processed",
  reviewer_1: "first_review_processed",
  translator: "translator_processed",
  reviewer_2: "reviewer2_processed",
  arbitrator: "arbitrator_processed",
}

const PREVIEW_PAGE_SIZE = 50

type PreviewState = {
  response: PreviewTableResponse | null
  nextPage: number
  hasMore: boolean
  isLoadingMore: boolean
}

type DownloadState = {
  status: "idle" | "loading" | "success"
}

function PreviewPageSkeleton() {
  return (
    <main className="min-h-screen bg-white">
      <div className="mx-auto grid max-w-[1800px] gap-5 px-6 py-4">
        <section className="overflow-hidden rounded-[18px] border border-[#d7e2ed] bg-white shadow-[0_16px_44px_rgba(15,34,61,0.08)]">
          <div className="flex items-center justify-between border-b border-[#d7e2ed] px-5 py-4">
            <Skeleton className="h-5 w-36 rounded-md" />
            <Skeleton className="h-7 w-24 rounded-full" />
          </div>

          <div className="w-full">
            <div
              className="grid w-full gap-4 border-b border-[#1a3958] bg-[#234b74] px-4 py-3"
              style={{ gridTemplateColumns: "1.2fr 1.2fr 1fr 1fr 1fr 1fr" }}
            >
              {Array.from({ length: 6 }).map((_, index) => (
                <Skeleton key={`header-${index}`} className="h-4 w-20 rounded bg-white/20" />
              ))}
            </div>

            {Array.from({ length: 10 }).map((_, rowIndex) => (
              <div
                key={`row-${rowIndex}`}
                className={`grid w-full gap-4 border-b border-[#8ca3ba] px-4 py-4 ${
                  rowIndex % 2 === 0 ? "bg-[#dff3df]" : "bg-[#edf8ed]"
                }`}
                style={{ gridTemplateColumns: "1.2fr 1.2fr 1fr 1fr 1fr 1fr" }}
              >
                {Array.from({ length: 6 }).map((__, cellIndex) => (
                  <Skeleton
                    key={`cell-${rowIndex}-${cellIndex}`}
                    className={`h-4 rounded ${
                      cellIndex === 0 ? "w-[92%]" : cellIndex === 1 ? "w-[84%]" : cellIndex % 3 === 1 ? "w-[68%]" : "w-[54%]"
                    }`}
                  />
                ))}
              </div>
            ))}
          </div>
        </section>
      </div>
    </main>
  )
}

function formatPreviewCell(value: unknown, header?: string): string {
  if (value === null || value === undefined || value === "") {
    return "—"
  }

  if (typeof value === "object") {
    try {
      return JSON.stringify(value, null, 2)
    } catch {
      return String(value)
    }
  }

  const str = String(value)
  if (header && /tb[_\s]?match/i.test(header)) {
    return formatTbMatchesCell(str)
  }

  return str
}

function formatTbMatchesCell(value: string): string {
  let cleaned = value.replace(/^\s*TB matches:\s*\n?/i, "")
  cleaned = cleaned.replace(/\n\s*TB matches:\s*\n?/gi, "\n\n")
  cleaned = cleaned.replace(/\n(\s*•\s*Source term:)/g, "\n\n$1")
  return cleaned.trim()
}

function getNextPageState(response: PreviewTableResponse) {
  const pagination = response.data?.pagination

  if (!pagination) {
    const loadedRows = response.data?.rows.length ?? 0
    return {
      nextPage: 2,
      hasMore: loadedRows === PREVIEW_PAGE_SIZE,
    }
  }

  return {
    nextPage: pagination.page + 1,
    hasMore: pagination.page < pagination.total_pages,
  }
}

function mergePreviewResponses(
  current: PreviewTableResponse | null,
  incoming: PreviewTableResponse,
): PreviewTableResponse {
  if (!current?.success || !current.data) {
    return incoming
  }

  if (!incoming.success || !incoming.data) {
    return incoming
  }

  return {
    ...incoming,
    data: {
      ...incoming.data,
      headers: incoming.data.headers.length ? incoming.data.headers : current.data.headers,
      rows: [...current.data.rows, ...incoming.data.rows],
    },
  }
}

function getDownloadExtension(headers: Headers, fallbackExtension = ".xlsx") {
  const headerValue = headers.get("X-File-Extension")?.trim()

  if (!headerValue) {
    return fallbackExtension
  }

  const normalizedExtension = headerValue.startsWith(".") ? headerValue : `.${headerValue}`
  return /^[.][a-z0-9]+$/i.test(normalizedExtension) ? normalizedExtension : fallbackExtension
}

function PreviewTableSection({
  title,
  description,
  response,
  downloadState,
  onDownload,
  hasMore,
  isLoadingMore,
  onLoadMore,
}: {
  title: string
  description: string
  response: PreviewTableResponse | null
  downloadState: DownloadState
  onDownload: () => Promise<void>
  hasMore: boolean
  isLoadingMore: boolean
  onLoadMore: () => void
}) {
  const rowBase = ["bg-[#dff3df]", "bg-[#edf8ed]"]

  if (!response?.success || !response?.data) {
    return (
      <section className="overflow-hidden rounded-[18px] border border-[#d7e2ed] bg-white shadow-[0_16px_44px_rgba(15,34,61,0.08)]">
        <div className="flex flex-col gap-3 border-b border-[#d7e2ed] p-5 md:flex-row md:items-start md:justify-between">
          <div>
            <h2 className="text-[15px] font-semibold text-[#081f40]">{title}</h2>
            <p className="mt-1 text-sm text-[#4f637d]">{description}</p>
          </div>
        </div>
        <div className="bg-[#f8fbfe] px-5 py-4 text-sm text-[#4f637d]">
          {response?.message || "The backend preview endpoint returned an error."}
        </div>
      </section>
    )
  }

  const { headers, rows } = response.data
  const isDownloading = downloadState.status === "loading"
  const isDownloaded = downloadState.status === "success"

  return (
    <section className="overflow-hidden rounded-[18px] border border-[#d7e2ed] bg-white shadow-[0_16px_44px_rgba(15,34,61,0.08)]">
      <div className="flex flex-col gap-3 border-b border-[#d7e2ed] px-5 py-4 md:flex-row md:items-start md:justify-between">
        <div>
          <h2 className="text-[15px] font-semibold text-[#081f40]">{title}</h2>
          <p className="mt-1 text-sm text-[#4f637d]">{description}</p>
        </div>
        <button
          type="button"
          onClick={() => void onDownload()}
          disabled={isDownloading}
          className="inline-flex items-center rounded-full border border-[#c2d1df] bg-white text-[#0f223d] transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-80"
          style={{ padding: "6px 10px 6px 12px", gap: 4 }}
        >
          <span className="text-xs font-medium leading-[1.21]">Download</span>
          {isDownloading ? (
            <Loader2 className="animate-spin" size={13} strokeWidth={2} />
          ) : isDownloaded ? (
            <CheckCircle2 className="text-emerald-600" size={13} strokeWidth={2} />
          ) : (
            <Download size={13} strokeWidth={1.5} />
          )}
        </button>
      </div>

      {headers.length ? (
        <div className="overflow-auto">
          <table className="min-w-[1100px] w-full border-collapse">
            <thead>
              <tr>
                {headers.map((header) => (
                  <th
                    key={header}
                    className="sticky top-0 z-[1] border border-[#1a3958] bg-[#234b74] px-2 py-2 text-center text-xs font-bold text-white"
                  >
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.length ? (
                rows.map((row, rowIndex) => (
                  <tr key={`row-${rowIndex}`}>
                    {headers.map((header) => (
                      <td
                        key={`${rowIndex}-${header}`}
                        className={`border border-[#8ca3ba] align-top text-xs text-[#0f223d] ${rowBase[rowIndex % 2]}`}
                      >
                        <div className="whitespace-pre-wrap break-words px-2.5 py-2 leading-[1.45]">
                          {formatPreviewCell(row?.[header], header)}
                        </div>
                      </td>
                    ))}
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={headers.length} className="bg-[#f8fbfe] px-5 py-4 text-sm text-[#4f637d]">
                    No rows returned.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-[#f8fbfe] px-5 py-4 text-sm text-[#4f637d]">
          The request succeeded, but the response did not include table headers.
        </div>
      )}

      {(hasMore || isLoadingMore) && (
        <div className="border-t border-[#d7e2ed] bg-[#f8fbfe] px-5 py-4">
          <button
            type="button"
            onClick={onLoadMore}
            disabled={isLoadingMore}
            className="inline-flex min-w-[132px] items-center justify-center rounded-full border border-[#c2d1df] bg-white px-4 py-2 text-sm font-semibold text-[#0f223d] transition hover:bg-[#eef4fa] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isLoadingMore ? "Loading..." : "Load more"}
          </button>
        </div>
      )}
    </section>
  )
}

export default function JobPreviewPage() {
  const params = useParams<{ id: string }>()
  const searchParams = useSearchParams()
  const { token } = useAppSelector((state: any) => state.auth)
  const jobId = Number(params?.id)
  const stageName = searchParams.get("stage") || "ai_processing"
  const displayName = searchParams.get("label") || "Preview"
  const previewType = searchParams.get("type") || "scorecard"

  const [scorecardState, setScorecardState] = useState<PreviewState>({
    response: null,
    nextPage: 1,
    hasMore: false,
    isLoadingMore: false,
  })
  const [scorecardDownloadState, setScorecardDownloadState] = useState<DownloadState>({ status: "idle" })

  const [reportState, setReportState] = useState<PreviewState>({
    response: null,
    nextPage: 1,
    hasMore: false,
    isLoadingMore: false,
  })
  const [reportDownloadState, setReportDownloadState] = useState<DownloadState>({ status: "idle" })

  const scorecardResultType = useMemo(
    () => SCORECARD_RESULT_TYPE_MAP[stageName] ?? "ai_results",
    [stageName],
  )

  const reportFileType = useMemo(
    () => REPORT_FILE_TYPE_MAP[stageName] ?? "ai_processed",
    [stageName],
  )

  const downloadFileType = useMemo(
    () => DOWNLOAD_FILE_TYPE_MAP[stageName] ?? "ai_processed",
    [stageName],
  )

  const triggerScorecardDownload = async () => {
    const jobName = scorecardState.response?.data?.job_name || displayName || `job_${jobId}`

    setScorecardDownloadState({ status: "loading" })

    try {
      const { blob, headers } = await downloadScorecard(jobId, scorecardResultType, token)
      const extension = getDownloadExtension(headers)
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `${jobName}_${scorecardResultType}_scorecard${extension}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.URL.revokeObjectURL(url)

      setScorecardDownloadState({ status: "success" })
      window.setTimeout(() => {
        setScorecardDownloadState((current) => (current.status === "success" ? { status: "idle" } : current))
      }, 1800)
    } catch (error) {
      console.error("Download failed:", error)
      toast.error("Failed to download scorecard")
      setScorecardDownloadState({ status: "idle" })
    }
  }

  const triggerReportDownload = async () => {
    const jobName = reportState.response?.data?.job_name || displayName || `job_${jobId}`

    setReportDownloadState({ status: "loading" })

    try {
      const { blob, headers } = await downloadJobFile(jobId, downloadFileType, token)
      const extension = getDownloadExtension(headers)
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `${jobName}_${reportFileType}_report${extension}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.URL.revokeObjectURL(url)

      setReportDownloadState({ status: "success" })
      window.setTimeout(() => {
        setReportDownloadState((current) => (current.status === "success" ? { status: "idle" } : current))
      }, 1800)
    } catch (error) {
      console.error("Download failed:", error)
      toast.error("Failed to download report")
      setReportDownloadState({ status: "idle" })
    }
  }

  // Load scorecard preview
  useEffect(() => {
    if (previewType !== "scorecard") return
    if (!jobId || Number.isNaN(jobId)) {
      setScorecardState({
        response: { success: false, message: "Invalid job id." },
        nextPage: 1,
        hasMore: false,
        isLoadingMore: false,
      })
      return
    }

    let mounted = true

    const load = async () => {
      const scorecardResponse = await getScorecardPreview(jobId, scorecardResultType, undefined, 1, PREVIEW_PAGE_SIZE)

      if (!mounted) return

      const scorecardPagination = getNextPageState(scorecardResponse)
      setScorecardState({
        response: scorecardResponse,
        nextPage: scorecardPagination.nextPage,
        hasMore: scorecardPagination.hasMore,
        isLoadingMore: false,
      })
    }

    load()

    return () => {
      mounted = false
    }
  }, [jobId, scorecardResultType, previewType])

  // Load report preview
  useEffect(() => {
    if (previewType !== "report") return
    if (!jobId || Number.isNaN(jobId)) {
      setReportState({
        response: { success: false, message: "Invalid job id." },
        nextPage: 1,
        hasMore: false,
        isLoadingMore: false,
      })
      return
    }

    let mounted = true

    const load = async () => {
      const reportResponse = await getErrorReportPreview(jobId, reportFileType, undefined, 1, PREVIEW_PAGE_SIZE)

      if (!mounted) return

      const reportPagination = getNextPageState(reportResponse)
      setReportState({
        response: reportResponse,
        nextPage: reportPagination.nextPage,
        hasMore: reportPagination.hasMore,
        isLoadingMore: false,
      })
    }

    load()

    return () => {
      mounted = false
    }
  }, [jobId, reportFileType, previewType])

  const loadMoreScorecard = async () => {
    if (scorecardState.isLoadingMore || !scorecardState.hasMore) return

    setScorecardState((current) => ({ ...current, isLoadingMore: true }))

    try {
      const nextResponse = await getScorecardPreview(
        jobId,
        scorecardResultType,
        undefined,
        scorecardState.nextPage,
        PREVIEW_PAGE_SIZE,
      )

      setScorecardState((current) => {
        const merged = mergePreviewResponses(current.response, nextResponse)
        const nextPageState = getNextPageState(nextResponse)

        return {
          response: merged,
          nextPage: nextPageState.nextPage,
          hasMore: nextPageState.hasMore,
          isLoadingMore: false,
        }
      })
    } catch {
      setScorecardState((current) => ({ ...current, isLoadingMore: false }))
    }
  }

  const loadMoreReport = async () => {
    if (reportState.isLoadingMore || !reportState.hasMore) return

    setReportState((current) => ({ ...current, isLoadingMore: true }))

    try {
      const nextResponse = await getErrorReportPreview(
        jobId,
        reportFileType,
        undefined,
        reportState.nextPage,
        PREVIEW_PAGE_SIZE,
      )

      setReportState((current) => {
        const merged = mergePreviewResponses(current.response, nextResponse)
        const nextPageState = getNextPageState(nextResponse)

        return {
          response: merged,
          nextPage: nextPageState.nextPage,
          hasMore: nextPageState.hasMore,
          isLoadingMore: false,
        }
      })
    } catch {
      setReportState((current) => ({ ...current, isLoadingMore: false }))
    }
  }

  if (previewType === "report") {
    if (!reportState.response) {
      return <PreviewPageSkeleton />
    }

    return (
      <main className="min-h-screen bg-white">
        <div className="mx-auto grid max-w-[1800px] gap-5 px-6 py-4">
          <PreviewTableSection
            title="Clean File Preview"
            description="Live preview of the Clean File for this workflow stage. It contains the full dataset."
            response={reportState.response}
            downloadState={reportDownloadState}
            onDownload={triggerReportDownload}
            hasMore={reportState.hasMore}
            isLoadingMore={reportState.isLoadingMore}
            onLoadMore={loadMoreReport}
          />
        </div>
      </main>
    )
  }

  if (!scorecardState.response) {
    return <PreviewPageSkeleton />
  }

  return (
    <main className="min-h-screen bg-white">
      <div className="mx-auto grid max-w-[1800px] gap-5 px-6 py-4">
        <PreviewTableSection
          title="Scorecard Preview"
          description="Live preview of the scorecard for this workflow stage."
          response={scorecardState.response}
          downloadState={scorecardDownloadState}
          onDownload={triggerScorecardDownload}
          hasMore={scorecardState.hasMore}
          isLoadingMore={scorecardState.isLoadingMore}
          onLoadMore={loadMoreScorecard}
        />
      </div>
    </main>
  )
}
