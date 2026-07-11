'use client'

import { useState, useEffect, useRef } from 'react'
import { useAppSelector, useAppDispatch } from '@/store/hooks'
import { ArrowLeft, ChevronDown, User, LogOut, FileText, CheckCircle2, Tooltip as TooltipIcon } from 'lucide-react'
import { useRouter, useSearchParams } from 'next/navigation'
import { toast } from '@/lib/toast'
import { 
  AlertDialog, 
  AlertDialogAction, 
  AlertDialogCancel, 
  AlertDialogContent, 
  AlertDialogDescription, 
  AlertDialogFooter, 
  AlertDialogHeader, 
  AlertDialogTitle, 
  AlertDialogTrigger 
} from "@/components/ui/alert-dialog"
import { 
  Tooltip, 
  TooltipContent, 
  TooltipProvider, 
  TooltipTrigger 
} from "@/components/ui/tooltip"
import { 
  getMyJobs, 
  getTranslatorResults, 
  getTranslatorFilters, 
  TranslatorResult, 
  MyJob, 
  acceptJobAssignment, 
  submitFirstReviewerStage, 
  submitTranslatorStage, 
  submitReviewer2Stage, 
  submitArbitratorStage 
} from '@/services/jobService'
import { DataTable } from '@/components/projects/enhanced-table/data-table'
import { getTranslatorSegmentColumns } from './translator-segments-columns'
import { logout } from '@/store/features/auth/authSlice'

interface JobDetailsViewProps {
  jobId: string;
}

export default function JobDetailsView({ jobId }: JobDetailsViewProps) {
  const { user } = useAppSelector((state) => state.auth)
  const dispatch = useAppDispatch()
  const router = useRouter()
  const [selectedJob, setSelectedJob] = useState<MyJob | null>(null)
  const [showDropdown, setShowDropdown] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  // Translator segments for selected job
  const [translatorRows, setTranslatorRows] = useState<TranslatorResult[]>([])
  const [isLoadingResults, setIsLoadingResults] = useState(false)
  const [resultsError, setResultsError] = useState<string | null>(null)
  const [isSubmittingStage, setIsSubmittingStage] = useState(false)
  
  // Server-side filters & pagination state for translator segments table
  const [segmentsPage, setSegmentsPage] = useState(1)
  const [segmentsPageSize, setSegmentsPageSize] = useState(20)
  const [segmentsTotal, setSegmentsTotal] = useState(0)
  const [segmentsFilters, setSegmentsFilters] = useState<{ id: string; value: any }[]>([])

  // Fetch job details
  useEffect(() => {
    const fetchJobInfo = async () => {
      try {
        const resp = await getMyJobs()
        if (resp.success) {
          const allJobs = [...resp.data.available_jobs, ...resp.data.completed_jobs]
          const found = allJobs.find(j => String(j.id) === String(jobId))
          if (found) {
            setSelectedJob(found)
          } else {
            toast.error('Job not found')
            router.push('/dashboard')
          }
        }
      } catch (err) {
        console.error('Error fetching job info:', err)
        toast.error('Failed to load job info')
      }
    }
    if (jobId) fetchJobInfo()
  }, [jobId, router])

  // Load translator segments
  useEffect(() => {
    const loadSegments = async () => {
      if (!selectedJob?.id) {
        setTranslatorRows([])
        setSegmentsTotal(0)
        return
      }
      try {
        setIsLoadingResults(true)
        setResultsError(null)

        let segment_order: number | undefined
        let segment_status: 'pending' | 'completed' | undefined
        let source_text: string | undefined
        let action: 'accept' | 'reject' | 'edit' | 'pending' | undefined

        segmentsFilters.forEach((f) => {
          if (f.id === 'segment_order' && f.value) segment_order = Number(f.value)
          if (f.id === 'segment_status' && f.value) segment_status = f.value
          if (f.id === 'source_text' && f.value) source_text = String(f.value)
          if (f.id === 'action' && f.value) action = f.value
        })

        const derivedStage = String((selectedJob as any)?.job_stage || '').toLowerCase() || 'translator'
        const res = await getTranslatorFilters(Number(selectedJob.id), {
          stage: derivedStage,
          segment_order,
          segment_status,
          source_text,
          action,
          page: segmentsPage,
          page_size: segmentsPageSize,
        })

        const items = (res as any)?.data?.results || (Array.isArray((res as any)?.results) ? (res as any).results : [])
        const count = (res as any)?.data?.count ?? (res as any)?.count ?? items.length

        setTranslatorRows(items || [])
        setSegmentsTotal(Number(count) || 0)
      } catch (e) {
        setTranslatorRows([])
        setSegmentsTotal(0)
        setResultsError('Failed to load segments')
      } finally {
        setIsLoadingResults(false)
      }
    }
    loadSegments()
  }, [selectedJob, segmentsPage, segmentsPageSize, segmentsFilters])

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setShowDropdown(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const handleLogout = () => {
    dispatch(logout())
    toast.success('Logged out successfully')
    setShowDropdown(false)
    window.location.href = '/login'
  }

  if (!selectedJob) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#f6fbf9]">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-emerald-600"></div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#f6fbf9]">
      {/* Fixed Header */}
      <header className="page-header fixed top-4 left-0 right-0 z-50 flex justify-center">
        <div className="w-[70%] mx-4 bg-white rounded-lg px-6 py-4 shadow-sm">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4 min-w-0">
              <button
                onClick={() => router.push('/dashboard')}
                className="back-button flex items-center justify-center w-8 h-8 rounded-lg hover:bg-gray-100 transition-colors"
              >
                <ArrowLeft className="w-4 h-4 text-gray-600" />
              </button>
              <div className="min-w-0">
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <h1 className="text-xl font-semibold text-gray-900 truncate max-w-[420px] block">{selectedJob.job_name}</h1>
                    </TooltipTrigger>
                    <TooltipContent side="top" align="start" className="max-w-[360px] z-50">
                      <div className="text-xs">
                        <div className="font-medium break-words">{selectedJob.job_name}</div>
                      </div>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
                <p className="text-sm text-gray-500 truncate max-w-[420px]">{selectedJob.project_name}</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="chip bg-gradient-to-r from-emerald-50 to-teal-50 text-emerald-700 px-3 py-1 rounded-full text-xs font-medium">
                Linguist
              </span>

              {/* Profile Dropdown */}
              <div className="relative" ref={dropdownRef}>
                <button
                  onClick={() => setShowDropdown(!showDropdown)}
                  className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-gray-700 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                >
                  <User className="w-4 h-4" />
                  <span>{user?.display_name || user?.email}</span>
                  <ChevronDown className={`w-3 h-3 transition-transform ${showDropdown ? 'rotate-180' : ''}`} />
                </button>

                {showDropdown && (
                  <div className="absolute top-full right-0 mt-1 w-48 bg-white border border-gray-200 rounded-lg shadow-lg z-50">
                    <div className="py-1">
                      <AlertDialog>
                        <AlertDialogTrigger asChild>
                          <button className="flex items-center gap-2 w-full px-4 py-2 text-sm text-red-600 hover:bg-red-50 transition-colors">
                            <LogOut className="w-4 h-4" />
                            Logout
                          </button>
                        </AlertDialogTrigger>
                        <AlertDialogContent>
                          <AlertDialogHeader>
                            <AlertDialogTitle>Logout?</AlertDialogTitle>
                            <AlertDialogDescription>
                              Are you sure you want to sign out? Make sure to save any work in progress before continuing.
                            </AlertDialogDescription>
                          </AlertDialogHeader>
                          <AlertDialogFooter>
                            <AlertDialogCancel>Cancel</AlertDialogCancel>
                            <AlertDialogAction onClick={handleLogout} className="bg-red-600 hover:bg-red-700">Logout</AlertDialogAction>
                          </AlertDialogFooter>
                        </AlertDialogContent>
                      </AlertDialog>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Details Screen Content */}
      <div className="pt-32 px-6">
        <div className="w-[65%] mx-auto">
          <div className="details-screen">
            {/* Accept assignment banner */}
            {String((selectedJob as any)?.status || '').toLowerCase() === 'assigned' && (
              <div className="mb-3">
                <div className="w-full rounded-2xl border border-amber-200 bg-amber-50/60 px-6 py-4 flex items-center justify-between">
                  <div className="text-sm text-amber-800">You have been assigned this job. Accept to start working.</div>
                  <button
                    className="rounded-lg px-3 py-1 text-sm font-medium bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100"
                    onClick={async () => {
                      try {
                        const resp = await acceptJobAssignment(Number(selectedJob.id), 'translator')
                        if (!(resp && resp.success)) {
                          toast.error(resp?.message || 'Failed to accept assignment')
                        } else {
                          toast.success('Assignment accepted')
                          setSelectedJob((prev: any) => ({
                            ...prev,
                            status: 'in_progress'
                          }))
                        }
                      } catch (e) {
                        toast.error('Failed to accept assignment')
                      }
                    }}
                  >
                    Accept Assignment
                  </button>
                </div>
              </div>
            )}

            {/* Completion banner */}
            {(() => {
              const assigned = String((selectedJob as any)?.status || '').toLowerCase() === 'assigned'
              const canWork = !assigned
              const allCompleted = canWork && translatorRows.length > 0 && translatorRows.every(r => (r.segment_status || '').toLowerCase() === 'completed')
              if (!canWork) return null
              return (
                <div className="mb-3">
                  <div className="w-full rounded-2xl border border-blue-100 bg-blue-50/70">
                    <div className="flex items-center justify-between gap-4 px-6 py-5">
                      <div className="flex items-start gap-3">
                        <div className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-full border bg-blue-500/10 border-blue-300 text-blue-600">
                          <CheckCircle2 className="h-4 w-4" />
                        </div>
                        <div>
                          <div className="text-sm font-semibold text-blue-700">Job accepted and work has started</div>
                        </div>
                      </div>
                      <button
                        className={`shrink-0 rounded-lg px-2.5 py-1 text-sm font-medium transition-colors ${allCompleted ? 'bg-[#2563eb] text-white hover:bg-[#1d4ed8]' : 'bg-gray-200 text-gray-500 cursor-not-allowed'} ${isSubmittingStage ? 'opacity-80 cursor-wait' : ''}`}
                        disabled={!allCompleted || isSubmittingStage}
                        title={allCompleted ? '' : 'Please complete all segments before submitting this stage'}
                        onClick={async () => {
                          if (!selectedJob?.id || !allCompleted || isSubmittingStage) return
                          try {
                            setIsSubmittingStage(true)
                            const stage = String((selectedJob as any)?.job_stage || '').toLowerCase()
                            let resp: any = null
                            if (stage.includes('translator')) {
                              resp = await submitTranslatorStage(Number(selectedJob.id))
                            } else if (stage.includes('reviewer 2') || stage.includes('reviewer2')) {
                              resp = await submitReviewer2Stage(Number(selectedJob.id))
                            } else if (stage.includes('arbitrator') || stage.includes('adjudication')) {
                              resp = await submitArbitratorStage(Number(selectedJob.id))
                            } else if (stage.includes('reviewer 1') || stage.includes('first')) {
                              resp = await submitFirstReviewerStage(Number(selectedJob.id))
                            } else {
                              resp = await submitTranslatorStage(Number(selectedJob.id))
                            }
                            if (resp && resp.success) {
                              toast.success('Stage submitted successfully')
                              router.push('/dashboard')
                            } else {
                              toast.error(resp?.message || 'Failed to submit stage')
                            }
                          } catch (e: any) {
                            toast.error(e?.message || 'Failed to submit stage')
                          } finally {
                            setIsSubmittingStage(false)
                          }
                        }}
                      >
                        {isSubmittingStage ? 'Submitting...' : 'Mark as Complete'}
                      </button>
                    </div>
                  </div>
                </div>
              )
            })()}

            <div className="rounded-lg border bg-white overflow-hidden shadow-sm">
              <DataTable
                columns={getTranslatorSegmentColumns(
                  Number(selectedJob.id),
                  String((selectedJob as any)?.job_stage || 'translator'),
                  String((selectedJob as any)?.status || '').toLowerCase() !== 'assigned'
                )}
                data={translatorRows}
                totalItems={segmentsTotal}
                currentPage={segmentsPage}
                pageSize={segmentsPageSize}
                defaultShowFilters={false}
                manualFiltering={true}
                selectable={false}
                isLoading={isLoadingResults}
                emptyMessage={resultsError ? resultsError : 'No segments found'}
                onPaginationChange={(page, size) => {
                  setSegmentsPage(page)
                  setSegmentsPageSize(size)
                }}
                onFiltersChange={(filters) => {
                  setSegmentsPage(1)
                  setSegmentsFilters(filters)
                }}
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

