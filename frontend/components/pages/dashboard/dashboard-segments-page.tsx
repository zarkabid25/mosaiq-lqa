"use client"

import { useSearchParams } from 'next/navigation'
import JobDetailsView from '@/components/translator-dashboard/JobDetailsView'
import { useSession } from '@/hooks/useSession'
import { Suspense } from 'react'

function JobSegmentsContent() {
  const searchParams = useSearchParams()
  const jobId = searchParams.get('jobId')

  if (!jobId) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#f6fbf9]">
        <div className="text-center">
          <h1 className="text-xl font-semibold text-gray-900">No Job Selected</h1>
          <p className="text-gray-500 mt-2">Please go back to dashboard and select a job.</p>
        </div>
      </div>
    )
  }

  return <JobDetailsView jobId={jobId} />
}

export default function JobSegmentsPage() {
  const { isLoading } = useSession({ requireAuth: true })

  if (isLoading) {
    return null
  }

  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center bg-[#f6fbf9]">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-emerald-600"></div>
      </div>
    }>
      <JobSegmentsContent />
    </Suspense>
  )
}
