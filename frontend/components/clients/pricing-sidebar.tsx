"use client"

import { useState, useRef, useCallback, useEffect } from "react"
import {
  Sheet,
  SheetContent,
  SheetTitle,
} from "@/components/ui/sheet"
import {
  Dialog,
  DialogContent,
} from "@/components/ui/dialog"
import { CloudUpload, FileText, X } from "lucide-react"
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs"
import {
  estimateCostByWordCount,
  estimateCostByFiles,
  type CostByModel,
  type CostEstimateFile,
} from "@/services/costEstimationService"

interface PricingSidebarProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  clientName?: string
}

interface FileEntry {
  file: File
  name: string
  size: string
  words: number | null
}

const PROVIDER_ICONS: Record<string, string> = {
  anthropic: "/anthropic-icon.jpg",
  openai: "/openai-icon.png",
  google: "/google-ai-icon.jpg",
  bedrock: "/aws-bedrock-icon.svg",
}

const PROVIDER_LABELS: Record<string, string> = {
  anthropic: "Anthropic",
  openai: "Open AI",
  google: "Google AI",
  bedrock: "AWS Bedrock",
}

export function formatModelName(model: string): string {
  return model
    .replace(/-/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .replace(/Gpt/g, "GPT")
    .replace(/^Claude /, "Claude ")
}

export function formatCost(cost: number): string {
  if (!Number.isFinite(cost)) return "—"
  const abs = Math.abs(cost)
  if (abs >= 1e12) {
    return `$${cost.toExponential(2)}`
  }
  if (abs >= 1e6) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(cost)
  }
  return `$${cost.toFixed(2)}`
}

function friendlyCostError(e: any): string {
  const status = e?.status
  if (status >= 500) return "Something went wrong while calculating the estimate. Please try again."
  const msg = e?.message
  if (!msg || msg === "API Error") return "Unable to calculate the estimate. Please try again."
  return msg
}

// ── Skeleton (matches Figma 2133:18133) ─────────────────────────

function SkeletonCard({ nameW = 66 }: { nameW?: number }) {
  return (
    <div
      className="relative w-full h-[170px] rounded-[14px]"
      style={{ background: "rgba(8, 31, 64, 0.02)" }}
    >
      {/* Header: provider name + icon */}
      <div className="absolute left-4 top-4 right-4 flex items-center justify-between">
        <div className="h-[12px] rounded-full bg-[#e6e7e7]" style={{ width: nameW }} />
        <div className="h-[18px] w-[18px] rounded-full bg-[#e6e7e7] border border-[#e6e7e7]" />
      </div>
      {/* 3 model rows */}
      <div className="absolute left-4 right-4 top-[58px] flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <div className="h-[11px] w-[91px] rounded-full bg-[#e6e7e7]" />
          <div className="h-[11px] w-[42px] rounded-full bg-[#e6e7e7]" />
        </div>
        <div className="w-full" style={{ height: 0, borderTop: "1px solid rgba(8,31,64,0.06)" }} />
        <div className="flex items-center justify-between">
          <div className="h-[11px] w-[79px] rounded-full bg-[#e6e7e7]" />
          <div className="h-[11px] w-[42px] rounded-full bg-[#e6e7e7]" />
        </div>
        <div className="w-full" style={{ height: 0, borderTop: "1px solid rgba(8,31,64,0.06)" }} />
        <div className="flex items-center justify-between">
          <div className="h-[11px] w-[82px] rounded-full bg-[#e6e7e7]" />
          <div className="h-[11px] w-[46px] rounded-full bg-[#e6e7e7]" />
        </div>
      </div>
    </div>
  )
}

function EstimateSkeleton() {
  return (
    <>
      {/* Skeleton estimate text bar */}
      <div className="h-4 w-[241px]">
        <div className="h-[11px] w-[233px] ml-1 rounded-full bg-[#ebecec]" />
      </div>
      {/* 3 skeleton cards */}
      <SkeletonCard nameW={66} />
      <SkeletonCard nameW={54} />
      <SkeletonCard nameW={65} />
    </>
  )
}

// ── Provider card (now driven by API data) ──────────────────────

export interface ProviderGroup {
  provider: string
  models: CostByModel[]
}

function ProviderCard({ group }: { group: ProviderGroup }) {
  const icon = PROVIDER_ICONS[group.provider] ?? "/placeholder-logo.svg"
  const label = PROVIDER_LABELS[group.provider] ?? group.provider

  return (
    <div
      className="flex flex-col gap-6 w-full rounded-[14px] p-4 border"
      style={{
        background: "rgba(8, 31, 64, 0.02)",
        borderColor: "rgba(8, 31, 64, 0.04)",
      }}
    >
      <div className="flex items-center justify-between w-full">
        <span
          className="font-medium text-[14px] text-[#081f40] leading-normal whitespace-nowrap"
          style={{ fontFamily: "Inter, sans-serif" }}
        >
          {label}
        </span>
        <div className="w-[18px] h-[18px] rounded-full overflow-hidden shrink-0">
          <img src={icon} alt={label} className="w-full h-full object-cover" />
        </div>
      </div>
      <div className="flex flex-col gap-3 w-full">
        {group.models.map((m, idx) => (
          <div key={m.model}>
            {idx > 0 && (
              <div
                className="w-full mb-3"
                style={{ height: 0, borderTop: "1px solid rgba(8, 31, 64, 0.06)" }}
              />
            )}
            <div className="flex items-start justify-between gap-2 w-full">
              <span
                className="flex-1 min-w-0 truncate font-normal text-[13px] text-black leading-normal"
                style={{ fontFamily: "Inter, sans-serif" }}
                title={formatModelName(m.model)}
              >
                {formatModelName(m.model)}
              </span>
              <span
                className="shrink-0 font-medium text-[13px] text-[#081f40] leading-normal tracking-normal whitespace-nowrap"
                style={{ fontFamily: "Inter, sans-serif" }}
              >
                {formatCost(m.estimated_total_cost)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── Discard modal ───────────────────────────────────────────────

function DiscardModal({
  open,
  onClose,
  onDiscard,
}: {
  open: boolean
  onClose: () => void
  onDiscard: () => void
}) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        className="p-0 gap-0 border-0 rounded-[14px] max-w-[360px] [&>button:last-child]:hidden"
        style={{
          boxShadow:
            "0px 45px 13px 0px rgba(0,0,0,0), 0px 29px 12px 0px rgba(0,0,0,0.01), 0px 16px 10px 0px rgba(0,0,0,0.02), 0px 7px 7px 0px rgba(0,0,0,0.04), 0px 2px 4px 0px rgba(0,0,0,0.04)",
        }}
      >
        <div className="flex flex-col gap-6 py-5">
          <div className="flex flex-col gap-4 px-5">
            <div className="flex items-center justify-between">
              <span
                className="font-semibold text-[14px] text-[#081f40] leading-normal tracking-normal"
                style={{ fontFamily: "Inter, sans-serif" }}
              >
                Discard estimate?
              </span>
              <button
                type="button"
                onClick={onClose}
                className="flex items-center justify-center w-5 h-5 rounded-sm opacity-70 hover:opacity-100 transition-opacity cursor-pointer"
                aria-label="Close"
              >
                <X className="h-5 w-5 text-[#081f40]" strokeWidth={1.5} />
              </button>
            </div>
            <p
              className="font-normal text-[13px] leading-[23px]"
              style={{ fontFamily: "Roboto, sans-serif", color: "rgba(8, 31, 64, 0.7)" }}
            >
              Your current estimate will be lost if you continue.
            </p>
          </div>
          <div className="flex items-center justify-end gap-3 px-5">
            <button
              type="button"
              onClick={onClose}
              className="flex items-center justify-center w-[74px] h-[34px] rounded-[8px] overflow-hidden px-[14px] py-[10px] cursor-pointer hover:bg-[#f0f1f3] transition-colors"
              style={{ background: "#fafbfb", border: "1.3px solid #f0f1f3" }}
            >
              <span
                className="font-medium text-[13px] text-[#384a65] leading-normal tracking-[0.5px] whitespace-nowrap"
                style={{ fontFamily: "Inter, sans-serif" }}
              >
                Cancel
              </span>
            </button>
            <button
              type="button"
              onClick={onDiscard}
              className="flex items-center justify-center h-[34px] rounded-[8px] overflow-hidden px-[14px] py-2 cursor-pointer hover:opacity-90 transition-opacity"
              style={{ background: "#f23d40" }}
            >
              <span
                className="font-medium text-[13px] text-white leading-normal tracking-[0.5px] whitespace-nowrap"
                style={{ fontFamily: "Inter, sans-serif" }}
              >
                Discard
              </span>
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}

// ── File card ───────────────────────────────────────────────────

function FileCard({ file, onRemove }: { file: FileEntry; onRemove: () => void }) {
  return (
    <div
      className="flex flex-col items-center justify-center w-full rounded-[10px] px-[14px] py-4 border"
      style={{ background: "#fafbfb", borderColor: "rgba(8, 31, 64, 0.04)" }}
    >
      <div className="flex gap-2 items-start w-full">
        <FileText className="w-5 h-5 shrink-0 text-[#384a65]" strokeWidth={1.5} />
        <div className="flex-1 min-w-0 flex flex-col gap-[6px]">
          <div className="flex items-start justify-between w-full">
            <span
              className="font-medium text-[13px] leading-normal whitespace-nowrap"
              style={{ fontFamily: "Inter, sans-serif", color: "rgba(8, 31, 64, 0.8)" }}
            >
              {file.name}
            </span>
            <button
              type="button"
              onClick={onRemove}
              className="flex items-center justify-center w-[14px] h-[14px] shrink-0 cursor-pointer opacity-70 hover:opacity-100 transition-opacity"
              aria-label={`Remove ${file.name}`}
            >
              <X className="w-[14px] h-[14px] text-[#081f40]" strokeWidth={1.5} />
            </button>
          </div>
          <p
            className="font-normal text-[11px] text-[#526279] leading-normal tracking-[0.14px]"
            style={{ fontFamily: "Inter, sans-serif" }}
          >
            {file.words != null ? `${file.words.toLocaleString()} words ` : ""}
            {file.words != null && (
              <span style={{ color: "rgba(82, 98, 121, 0.8)" }}>&bull; </span>
            )}
            {file.size}
          </p>
        </div>
      </div>
    </div>
  )
}

// ── Helper: group cost_by_model by provider ─────────────────────

function groupByProvider(models: CostByModel[]): ProviderGroup[] {
  const map = new Map<string, CostByModel[]>()
  for (const m of models) {
    const list = map.get(m.provider) ?? []
    list.push(m)
    map.set(m.provider, list)
  }
  // Order: anthropic, openai, google, bedrock, then any others
  const order = ["anthropic", "openai", "google", "bedrock"]
  const sorted = [...map.entries()].sort(
    (a, b) => (order.indexOf(a[0]) === -1 ? 99 : order.indexOf(a[0])) - (order.indexOf(b[0]) === -1 ? 99 : order.indexOf(b[0]))
  )
  return sorted.map(([provider, models]) => ({ provider, models }))
}

// ── Main component ──────────────────────────────────────────────

export function PricingSidebar({ open, onOpenChange, clientName }: PricingSidebarProps) {
  const [wordCount, setWordCount] = useState("")
  const [fileEntries, setFileEntries] = useState<FileEntry[]>([])
  const [discardOpen, setDiscardOpen] = useState(false)
  const [activeTab, setActiveTab] = useState<string>("word-count")
  const [pdfLoading, setPdfLoading] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // API state — word count tab
  const [wcLoading, setWcLoading] = useState(false)
  const [wcProviders, setWcProviders] = useState<ProviderGroup[]>([])
  const [wcTotalWords, setWcTotalWords] = useState<number | null>(null)
  const [wcError, setWcError] = useState<string | null>(null)

  // API state — file upload tab
  const [fuLoading, setFuLoading] = useState(false)
  const [fuProviders, setFuProviders] = useState<ProviderGroup[]>([])
  const [fuSummaryText, setFuSummaryText] = useState<string | null>(null)
  const [fuApiFiles, setFuApiFiles] = useState<CostEstimateFile[]>([])
  const [fuError, setFuError] = useState<string | null>(null)

  // Debounced word count estimation
  useEffect(() => {
    const num = parseInt(wordCount, 10)
    if (!num || num <= 0) {
      setWcProviders([])
      setWcTotalWords(null)
      return
    }

    const timeout = setTimeout(async () => {
      setWcLoading(true)
      setWcError(null)
      try {
        const res = await estimateCostByWordCount(num)
        if (res.success) {
          setWcProviders(groupByProvider(res.data.cost_by_model))
          setWcTotalWords(res.data.summary.total_words)
        } else {
          setWcError(friendlyCostError({ message: res.error }))
        }
      } catch (e: any) {
        setWcError(friendlyCostError(e))
      } finally {
        setWcLoading(false)
      }
    }, 600)

    return () => clearTimeout(timeout)
  }, [wordCount])

  // File upload estimation — triggered when files change
  const estimateFiles = useCallback(async (entries: FileEntry[]) => {
    if (entries.length === 0) {
      setFuProviders([])
      setFuSummaryText(null)
      setFuApiFiles([])
      return
    }
    setFuLoading(true)
    setFuError(null)
    try {
      const rawFiles = entries.map((e) => e.file)
      const res = await estimateCostByFiles(rawFiles)
      if (res.success) {
        setFuProviders(groupByProvider(res.data.cost_by_model))
        const s = res.data.summary
        setFuSummaryText(
          `Estimated cost based on ${s.total_files} ${s.total_files === 1 ? "file" : "files"} (${s.total_words.toLocaleString()} words)`
        )
        setFuApiFiles(res.data.files)
        // Update file entries with real word counts + sizes from API
        setFileEntries((prev) =>
          prev.map((entry) => {
            const apiFile = res.data.files.find((f) => f.file_name === entry.name)
            if (apiFile) {
              return {
                ...entry,
                words: apiFile.total_words,
                size: `${apiFile.file_size_mb} MB`,
              }
            }
            return entry
          })
        )
      } else {
        setFuError(friendlyCostError({ message: res.error }))
      }
    } catch (e: any) {
      setFuError(friendlyCostError(e))
    } finally {
      setFuLoading(false)
    }
  }, [])

  const handleClose = useCallback(() => {
    if (fileEntries.length > 0) {
      setDiscardOpen(true)
    } else {
      onOpenChange(false)
    }
  }, [fileEntries.length, onOpenChange])

  const handleDiscard = useCallback(() => {
    setDiscardOpen(false)
    setFileEntries([])
    setFuProviders([])
    setFuSummaryText(null)
    setFuApiFiles([])
    setFuError(null)
    onOpenChange(false)
  }, [onOpenChange])

  const handleFileSelect = useCallback(
    (files: FileList | null) => {
      if (!files) return
      const newEntries: FileEntry[] = Array.from(files).map((f) => ({
        file: f,
        name: f.name,
        size: f.size < 1024 * 1024
          ? `${(f.size / 1024).toFixed(0)} KB`
          : `${(f.size / (1024 * 1024)).toFixed(1)} MB`,
        words: null,
      }))
      const updated = [...fileEntries, ...newEntries]
      setFileEntries(updated)
      estimateFiles(updated)
    },
    [estimateFiles, fileEntries]
  )

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault()
      handleFileSelect(e.dataTransfer.files)
    },
    [handleFileSelect]
  )

  const removeFile = useCallback(
    (idx: number) => {
      const updated = fileEntries.filter((_, i) => i !== idx)
      setFileEntries(updated)
      estimateFiles(updated)
    },
    [estimateFiles, fileEntries]
  )

  const handleDownloadPdf = useCallback(async () => {
    const providers = activeTab === "file-upload" ? fuProviders : wcProviders
    const summaryText =
      activeTab === "file-upload"
        ? fuSummaryText ?? ""
        : wcTotalWords != null
          ? `Estimated cost based on ${wcTotalWords.toLocaleString()} words`
          : ""

    if (providers.length === 0) return

    setPdfLoading(true)
    try {
      const { generatePricingPdf } = await import("@/lib/generate-pricing-pdf")
      const blob = await generatePricingPdf({
        clientName: clientName ?? "Client",
        summaryText,
        providers,
        generatedDate: new Date().toLocaleDateString("en-GB", {
          day: "2-digit",
          month: "long",
          year: "numeric",
        }),
      })

      const url = window.URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `${(clientName ?? "pricing").replace(/\s+/g, "_")}_cost_estimate.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.URL.revokeObjectURL(url)
    } catch (err) {
      console.error("PDF generation failed:", err)
    } finally {
      setPdfLoading(false)
    }
  }, [activeTab, wcProviders, fuProviders, wcTotalWords, fuSummaryText, clientName])

  const hasData =
    activeTab === "file-upload" ? fuProviders.length > 0 : wcProviders.length > 0

  return (
    <>
      <Sheet open={open} onOpenChange={(v) => { if (!v) handleClose(); else onOpenChange(true) }}>
        <SheetContent
          side="right"
          className="flex flex-col w-full sm:max-w-[400px] p-0 gap-0 [&>button:last-child]:hidden"
          style={{ borderLeft: "1px solid rgba(8, 31, 64, 0.06)" }}
        >
          {/* Header */}
          <div className="flex items-center justify-between px-5 py-4 bg-white shrink-0">
            <SheetTitle
              className="font-semibold text-[14px] text-[#081f40] leading-normal tracking-normal"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              Pricing preview
            </SheetTitle>
            <button
              type="button"
              onClick={handleClose}
              className="flex items-center justify-center w-[18px] h-[18px] rounded-sm opacity-70 hover:opacity-100 transition-opacity cursor-pointer"
              aria-label="Close"
            >
              <X className="h-[18px] w-[18px] text-[#081f40]" strokeWidth={1.5} />
            </button>
          </div>

          {/* Scrollable body */}
          <div className="flex-1 min-h-0 flex flex-col gap-5 overflow-x-hidden overflow-y-auto px-5 py-4">
            <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
              <TabsList className="w-full h-[36px] rounded-[8px] bg-[#f5f5f5] p-px">
                <TabsTrigger
                  value="word-count"
                  className="flex-1 h-full rounded-[6px] text-[13px] font-medium leading-5 tracking-normal data-[state=active]:bg-white data-[state=active]:border data-[state=active]:border-[#e5e5e5] data-[state=active]:shadow-[0px_1px_3px_0px_rgba(0,0,0,0.1)] data-[state=active]:text-[#0a0a0a]"
                >
                  Word count
                </TabsTrigger>
                <TabsTrigger
                  value="file-upload"
                  className="flex-1 h-full rounded-[6px] text-[13px] font-normal leading-5 tracking-normal data-[state=active]:bg-white data-[state=active]:border data-[state=active]:border-[#e5e5e5] data-[state=active]:shadow-[0px_1px_3px_0px_rgba(0,0,0,0.1)] data-[state=active]:text-[#0a0a0a] data-[state=active]:font-medium"
                >
                  File upload
                </TabsTrigger>
              </TabsList>

              {/* ── Word count tab ── */}
              <TabsContent value="word-count" className="mt-5">
                <div className="flex flex-col gap-5">
                  <div className="flex flex-col gap-[6px]">
                    <label
                      className="px-[2px] font-medium text-[12px] text-[#526279] leading-normal tracking-[0.14px]"
                      style={{ fontFamily: "Inter, sans-serif" }}
                    >
                      Word count
                    </label>
                    <div className="flex items-center h-[36px] w-full rounded-[8px] border border-[#ececee] bg-white px-[10px]">
                      <input
                        type="text"
                        inputMode="numeric"
                        maxLength={32}
                        value={wordCount}
                        onChange={(e) =>
                          setWordCount(e.target.value.replace(/\D/g, "").slice(0, 32))
                        }
                        className="w-full h-full bg-transparent text-[13px] font-normal text-[#081f40] tracking-[0.14px] leading-normal outline-none"
                        style={{ fontFamily: "Inter, sans-serif" }}
                      />
                    </div>
                  </div>

                  {wcLoading && <EstimateSkeleton />}

                  {wcError && (
                    <p className="text-[13px] text-red-500" style={{ fontFamily: "Inter, sans-serif" }}>
                      {wcError}
                    </p>
                  )}

                  {!wcLoading && !wcError && wcTotalWords != null && (
                    <>
                      <p
                        className="px-1 font-normal text-[13px] text-[#081f40] leading-normal"
                        style={{ fontFamily: "Inter, sans-serif" }}
                      >
                        Estimated cost based on {wcTotalWords.toLocaleString()} words
                      </p>
                      {wcProviders.map((g) => (
                        <ProviderCard key={g.provider} group={g} />
                      ))}
                    </>
                  )}
                </div>
              </TabsContent>

              {/* ── File upload tab ── */}
              <TabsContent value="file-upload" className="mt-5">
                <div className="flex flex-col gap-5">
                  {/* Drop zone */}
                  <div
                    className="flex flex-col gap-[14px] items-center justify-center w-full rounded-[12px] px-[10px] py-4 border border-dashed cursor-pointer"
                    style={{ background: "#fafbfb", borderColor: "rgba(8, 31, 64, 0.08)" }}
                    onClick={() => fileInputRef.current?.click()}
                    onDrop={handleDrop}
                    onDragOver={(e) => e.preventDefault()}
                  >
                    <CloudUpload className="w-[18px] h-[18px] text-[#526279]" strokeWidth={1.5} />
                    <p
                      className="font-normal text-[13px] text-[#526279] leading-normal tracking-[0.14px]"
                      style={{ fontFamily: "Inter, sans-serif" }}
                    >
                      Drop your file here, or{" "}
                      <span className="underline">browse</span>
                    </p>
                    <p
                      className="font-normal text-[12px] leading-normal tracking-[0.14px] text-center"
                      style={{ fontFamily: "Roboto, sans-serif", color: "rgba(8, 31, 64, 0.6)" }}
                    >
                      Supported: .xlf, .xliff, .mqxliff, .mxliff,
                      <br />
                      .sdlxliff, .xlsx, .csv, .tsv
                    </p>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".xlf,.xliff,.mqxliff,.mxliff,.sdlxliff,.xlsx,.csv,.tsv"
                      multiple
                      className="hidden"
                      onChange={(e) => {
                        handleFileSelect(e.target.files)
                        e.target.value = ""
                      }}
                    />
                  </div>

                  {/* Uploaded file cards */}
                  {fileEntries.length > 0 && (
                    <div className="flex flex-col gap-2 w-full">
                      {fileEntries.map((entry, idx) => (
                        <FileCard
                          key={`${entry.name}-${idx}`}
                          file={entry}
                          onRemove={() => removeFile(idx)}
                        />
                      ))}
                    </div>
                  )}

                  {fuLoading && <EstimateSkeleton />}

                  {fuError && (
                    <p className="text-[13px] text-red-500" style={{ fontFamily: "Inter, sans-serif" }}>
                      {fuError}
                    </p>
                  )}

                  {!fuLoading && !fuError && fuSummaryText && (
                    <>
                      <p
                        className="px-1 font-normal text-[13px] text-[#081f40] leading-normal"
                        style={{ fontFamily: "Inter, sans-serif" }}
                      >
                        {fuSummaryText}
                      </p>
                      {fuProviders.map((g) => (
                        <ProviderCard key={g.provider} group={g} />
                      ))}
                    </>
                  )}
                </div>
              </TabsContent>
            </Tabs>
          </div>

          {/* Footer — Download as PDF */}
          <div className="flex flex-col items-end justify-center px-5 py-4 shrink-0">
            <button
              type="button"
              onClick={handleDownloadPdf}
              disabled={pdfLoading || !hasData}
              className="flex items-center justify-center gap-[9px] w-[171px] h-[36px] rounded-[8px] overflow-hidden px-3 py-[13px] cursor-pointer hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed"
              style={{ background: "#1faa73" }}
            >
              {pdfLoading ? (
                <span
                  className="font-medium text-[14px] text-white leading-normal tracking-[0.5px] whitespace-nowrap"
                  style={{ fontFamily: "Inter, sans-serif" }}
                >
                  Generating...
                </span>
              ) : (
                <>
                  <img
                    src="/download-icon.svg"
                    alt=""
                    aria-hidden="true"
                    className="w-[13px] h-[13px] shrink-0"
                  />
                  <span
                    className="font-medium text-[14px] text-white leading-normal tracking-[0.5px] whitespace-nowrap"
                    style={{ fontFamily: "Inter, sans-serif" }}
                  >
                    Download as PDF
                  </span>
                </>
              )}
            </button>
          </div>
        </SheetContent>
      </Sheet>

      <DiscardModal
        open={discardOpen}
        onClose={() => setDiscardOpen(false)}
        onDiscard={handleDiscard}
      />
    </>
  )
}
