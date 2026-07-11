"use client"

import { TranslatorReviewer } from '@/components/job-reviewer/TranslatorReviewer'
import { useParams, useSearchParams } from 'next/navigation'
import { usePathname, useRouter } from 'next/navigation'
import { useEffect, useState } from 'react'
import { useAppSelector } from '@/store/hooks'

export default function TranslatorReviewPage() {
  const params = useParams()
  const jobId = params.id as string
  const searchParams = useSearchParams()
  const pathname = usePathname()
  const router = useRouter()
  const { isAuthenticated, token } = useAppSelector((state) => state.auth)
  const [isClient, setIsClient] = useState(false)

  // Handle client-side rendering
  useEffect(() => {
    setIsClient(true)
  }, [])

  // Handle authentication for translator page
  useEffect(() => {
    if (isClient && (!isAuthenticated || !token)) {
      router.replace('/login')
      return
    }
  }, [isAuthenticated, token, router, isClient])

  // Show loading while client-side rendering or authentication check
  if (!isClient || !isAuthenticated || !token) {
    return (
      <div className="h-screen w-screen flex items-center justify-center bg-gray-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600 mx-auto mb-4"></div>
          <div className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-[#00ab7d]"></div>
            <span className="text-gray-600">Loading translator...</span>
          </div>
        </div>
      </div>
    )
  }

  // Mock data - replace with actual API calls
  const jobData = {
    jobId: jobId,
    jobName: "Sample Translation Job",
    fileName: "LQE_Samples_FR_before SME.xlsx"
  }

  return (
    <>
      <div className="h-screen w-screen overflow-hidden">
        <TranslatorReviewer 
          jobId={jobData.jobId}
          jobName={jobData.jobName}
          fileName={jobData.fileName}
          initialSegmentOrder={searchParams.get('segment') || undefined}
        />
      </div>
    </>
  )
} 