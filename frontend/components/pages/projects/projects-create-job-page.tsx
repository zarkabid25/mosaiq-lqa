"use client"

import { Suspense } from 'react'
import { useParams, useRouter, useSearchParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { getProject } from '@/services/projectService'
import { JobCreationFlow } from "@/components/job-creation-flow"
import { MultiFileJobCreationPage } from "@/components/job-creation-multi/multi-file-job-creation-page"
import { JobCreationLoadingShell } from "@/components/pages/projects/job-creation-loading-shell"

function CreateJobContent() {
    const params = useParams()
    const router = useRouter()
    const searchParams = useSearchParams()

    // Support both legacy draftId and the newer jobid param for draft-job editing
    const draftIdParam = searchParams.get('draftId') || searchParams.get('jobid')
    const draftId = draftIdParam ? parseInt(draftIdParam, 10) : undefined
    const useClassic = searchParams.get('classic') === '1' || Boolean(draftId)
    const projectId = parseInt(params.id as string)

    const handleJobSubmit = (jobData: any) => {
        console.log("Job created:", jobData)
        // Redirect to jobs table page after successful job creation
        router.push(`/projects/${params.id}`)
    }

    // The legacy multi-step wizard still wants the full Project shape; the
    // one-pager only needs projectId (it fetches its own project lookup
    // inside the provider, deduped via React Query). We share the same
    // ["project", projectId] cache key so both paths hit the network only
    // once if they happen to render together.
    const {
        data: project,
        isLoading,
        isError,
    } = useQuery({
        queryKey: ["project", projectId],
        queryFn: () => getProject(String(projectId)),
        enabled: useClassic && Boolean(projectId),
        staleTime: 5 * 60 * 1000,
    })

    if (useClassic) {
        if (isLoading) return <JobCreationLoadingShell />
        if (isError || !project) {
            return (
                <div className="flex h-screen bg-gray-50 items-center justify-center">
                    <div className="text-center">
                        <h2 className="text-xl font-semibold text-gray-900 mb-2">Error Loading Project</h2>
                        <p className="text-gray-600 mb-4">Project not found</p>
                        <button
                            onClick={() => window.history.back()}
                            className="text-[#00ab7d] hover:text-[#00ab7d] font-medium"
                        >
                            Go Back
                        </button>
                    </div>
                </div>
            )
        }
        return <JobCreationFlow project={project} onBack={() => {}} onSubmit={handleJobSubmit} draftId={draftId} />
    }

    return (
        <MultiFileJobCreationPage
            projectId={projectId}
            onBack={() => router.push(`/projects/${params.id}`)}
            onFinish={() => router.push(`/projects/${params.id}`)}
        />
    )
}

// Loading skeleton for Suspense fallback
function LoadingSkeleton() {
    return <JobCreationLoadingShell />
}

const Page = () => {
    return (
        <Suspense fallback={<LoadingSkeleton />}>
            <CreateJobContent />
        </Suspense>
    )
}

export default Page
