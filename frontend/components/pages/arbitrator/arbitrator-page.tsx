"use client"

import { useState, useEffect } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import { ArbitratorReviewer } from '@/components/job-reviewer/ArbitratorReviewer'

// Mock authentication check
const isAuthenticated = true
const token = "mock-token"

// Mock job data
const mockJob = {
  id: "4",
  name: "Sample Translation Job",
  fileName: "document.pdf"
}

export default function ArbitratorPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const [isClient, setIsClient] = useState(false)

  useEffect(() => {
    setIsClient(true)
  }, [])

  if (!isClient || !isAuthenticated || !token) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-32 w-32 border-b-2 border-gray-900"></div>
      </div>
    )
  }

  return (
    <ArbitratorReviewer 
      jobId={params.id as string} 
      jobName={mockJob.name} 
      fileName={mockJob.fileName} 
      initialSegmentOrder={searchParams.get('segment') || undefined}
    />
  )
} 