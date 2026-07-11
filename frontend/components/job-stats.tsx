import { Card, CardContent } from "@/components/ui/card"
import { useState } from "react"
import { generateProcessingReport, getProcessingReport, downloadProcessingReport } from "@/services/jobService"
import { toast } from "@/lib/toast"

interface JobStatsProps {
  totalJobs: number
  inProgress: number
  completed: number
  pending: number
  jobId?: number
  showReportDownload?: boolean
}

export function JobStats({ totalJobs, inProgress, completed, pending, jobId, showReportDownload = false }: JobStatsProps) {
  const stats = [
    {
      title: 'Total Jobs',
      value: totalJobs,
      icon: 'work',
      iconBg: '#6366F1',
    },
    {
      title: 'In Progress',
      value: inProgress,
      icon: 'pending_actions',
      iconBg: '#0284C7',
    },
    {
      title: 'Completed',
      value: completed,
      icon: 'task_alt',
      iconBg: '#16A34A',
    },
    {
      title: 'Pending',
      value: pending,
      icon: 'schedule',
      iconBg: '#F59E0B',
    },
  ]

  return (
    <>
      {stats.map((stat, index) => (
        <Card key={index} className="p-6 hover:shadow-lg transition-all duration-200 overflow-hidden relative group">
          <div className="absolute inset-0 opacity-10 group-hover:opacity-20 transition-opacity duration-200" 
            style={{
              background: `linear-gradient(135deg, ${stat.iconBg} 0%, transparent 100%)`
            }}
          />
          <div className="flex items-center gap-6">
            <div className="flex-shrink-0">
              <span className="material-icons-round text-4xl" style={{ color: stat.iconBg }}>
                {stat.icon}
              </span>
            </div>
            <div>
              <h3 className="text-3xl font-bold mb-1" style={{ color: stat.iconBg }}>
                {stat.value}
              </h3>
              <p className="text-gray-600 text-base">{stat.title}</p>
            </div>
          </div>
        </Card>
      ))}
      {showReportDownload && jobId && (
        <ProcessingReportCard jobId={jobId} />
      )}
    </>
  )
}

function ProcessingReportCard({ jobId }: { jobId: number }) {
  const [isGenerating, setIsGenerating] = useState(false)
  const [isDownloading, setIsDownloading] = useState(false)
  const [hasReport, setHasReport] = useState(false)
  const [checked, setChecked] = useState(false)

  const checkExisting = async () => {
    if (checked) return
    try {
      const res = await getProcessingReport(jobId)
      if (res.success && res.has_report) {
        setHasReport(true)
      }
    } catch {
      // ignore
    }
    setChecked(true)
  }

  const handleGenerate = async () => {
    setIsGenerating(true)
    try {
      const res = await generateProcessingReport(jobId)
      if (res.success) {
        setHasReport(true)
        toast.success("Processing report generated")
      } else {
        toast.error("Failed to generate report")
      }
    } catch {
      toast.error("Failed to generate report")
    } finally {
      setIsGenerating(false)
    }
  }

  const handleDownload = async () => {
    setIsDownloading(true)
    try {
      const { blob } = await downloadProcessingReport(jobId)
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `job_${jobId}_processing_report.json`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.URL.revokeObjectURL(url)
    } catch {
      toast.error("Failed to download report")
    } finally {
      setIsDownloading(false)
    }
  }

  if (!checked) {
    checkExisting()
  }

  return (
    <Card className="p-6 hover:shadow-lg transition-all duration-200 overflow-hidden relative group">
      <div
        className="absolute inset-0 opacity-10 group-hover:opacity-20 transition-opacity duration-200"
        style={{ background: "linear-gradient(135deg, #7C3AED 0%, transparent 100%)" }}
      />
      <div className="flex items-center gap-6">
        <div className="flex-shrink-0">
          <span className="material-icons-round text-4xl" style={{ color: "#7C3AED" }}>
            summarize
          </span>
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="text-lg font-bold mb-1" style={{ color: "#7C3AED" }}>
            Processing Log
          </h3>
          <div className="flex items-center gap-2 mt-1">
            {hasReport ? (
              <button
                onClick={handleDownload}
                disabled={isDownloading}
                className="inline-flex items-center gap-1.5 rounded-md bg-[#7C3AED] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#6D28D9] disabled:opacity-50"
              >
                <span className="material-icons-round text-sm">download</span>
                {isDownloading ? "Downloading..." : "Download Report"}
              </button>
            ) : null}
            <button
              onClick={handleGenerate}
              disabled={isGenerating}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#7C3AED]/30 px-3 py-1.5 text-xs font-medium text-[#7C3AED] transition-colors hover:bg-[#7C3AED]/5 disabled:opacity-50"
            >
              <span className="material-icons-round text-sm">
                {isGenerating ? "hourglass_empty" : "refresh"}
              </span>
              {isGenerating ? "Generating..." : hasReport ? "Regenerate" : "Generate Report"}
            </button>
          </div>
        </div>
      </div>
    </Card>
  )
}
