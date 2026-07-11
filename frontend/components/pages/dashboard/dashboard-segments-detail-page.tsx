"use client"

import { useParams } from 'next/navigation'
import JobDetailsView from '@/components/translator-dashboard/JobDetailsView'
import { useSession } from '@/hooks/useSession'

export default function JobSegmentsPage() {
  const { isLoading } = useSession({ requireAuth: true })
  const params = useParams()
  const jobId = params.jobId as string

  if (isLoading) {
    return null
  }

  return <JobDetailsView jobId={jobId} />
}
