'use client'

import { useState, useEffect, useRef } from 'react'
import { useAppSelector, useAppDispatch } from '@/store/hooks'
import { logout } from '@/store/features/auth/authSlice'
import { Eye, ArrowLeft, LogOut, ChevronDown, User, FileText, CheckCircle2, Clock } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { toast } from '@/lib/toast'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from "@/components/ui/alert-dialog"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { getMyJobs, getMyCompletedJobs, MyJob, MyJobsResponse } from '@/services/jobService'
import { DataTable } from '@/components/projects/enhanced-table/data-table'
import { completedJobColumns, CompletedJobRow } from './completed-jobs-columns'

export default function TranslatorDashboard() {
  const { user } = useAppSelector((state) => state.auth)
  const dispatch = useAppDispatch()
  const router = useRouter()
  const [showDropdown, setShowDropdown] = useState(false)
  const dropdownRef = useRef<HTMLDivElement>(null)

  // API data state
  const [availableJobs, setAvailableJobs] = useState<MyJob[]>([])
  const [completedJobs, setCompletedJobs] = useState<MyJob[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const openJobDetails = (job: any) => {
    router.push(`/dashboard/segments?jobId=${job.id}`)
  }

  const closeJobDetails = () => {
    // This is no longer needed since it's on a different page
  }

  const openEditor = (taskId: string) => {
    console.log('Opening editor for task:', taskId)
    // TODO: Navigate to editor view
  }

  const handleLogout = () => {
    dispatch(logout())
    toast.success('Logged out successfully')
    setShowDropdown(false)

    // Immediate redirect to login page
    window.location.href = '/login'
  }


  // Fetch my jobs from API
  const fetchMyJobs = async () => {
    try {
      setIsLoading(true)
      setError(null)

      const [respAvailable, respCompleted] = await Promise.all([
        getMyJobs(),
        getMyCompletedJobs(),
      ])

      if (respAvailable.success) {
        setAvailableJobs(respAvailable.data.available_jobs)
      } else {
        setAvailableJobs([])
      }

      if (respCompleted.success) {
        setCompletedJobs(respCompleted.data)
      } else {
        setCompletedJobs([])
      }
    } catch (error: any) {
      console.error('Error fetching my jobs:', error)
      setError('Failed to fetch jobs')
      toast.error('Failed to load jobs')
    } finally {
      setIsLoading(false)
    }
  }

  // Load jobs on component mount
  useEffect(() => {
    fetchMyJobs()
  }, [])

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setShowDropdown(false)
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [])

  return (
    <div className="min-h-screen bg-[#f6fbf9]">
      {/* Fixed Header */}
      <header className="page-header fixed top-4 left-0 right-0 z-50 flex justify-center">
        <div className="w-[70%] mx-4 bg-white rounded-lg px-6 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold text-gray-900">Linguist Dashboard</h1>
              <p className="text-sm text-gray-600 mt-1">Manage available and completed jobs at a glance</p>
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
                      <button
                        onClick={handleLogout}
                        className="flex items-center gap-2 w-full px-4 py-2 text-sm text-red-600 hover:bg-red-50 transition-colors"
                      >
                        <LogOut className="w-4 h-4" />
                        Logout
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Main Dashboard Content */}
      <div className="pt-36 px-6">
        <div className="w-[75%] mx-auto space-y-8">
          {/* Available Jobs Section */}
          <section>
            <h2 className="text-xl font-semibold text-gray-900 mb-4">Available Jobs</h2>
            {isLoading ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-[18px]">
                {[...Array(3)].map((_, index) => (
                  <div key={index} className="bg-white border border-gray-200 rounded-[14px] p-4 shadow-sm animate-pulse">
                    <div className="h-4 bg-gray-200 rounded mb-2"></div>
                    <div className="h-6 bg-gray-200 rounded mb-3"></div>
                    <div className="h-4 bg-gray-200 rounded w-20 mb-3"></div>
                    <div className="space-y-2">
                      <div className="h-3 bg-gray-200 rounded"></div>
                      <div className="h-3 bg-gray-200 rounded"></div>
                      <div className="h-3 bg-gray-200 rounded"></div>
                    </div>
                  </div>
                ))}
              </div>
            ) : error ? (
              <div className="text-center py-8">
                <p className="text-red-600 mb-4">{error}</p>
                <button
                  onClick={fetchMyJobs}
                  className="px-4 py-2 bg-[#2b7a66] text-white rounded-lg hover:bg-[#246b5a] transition-colors"
                >
                  Retry
                </button>
              </div>
            ) : availableJobs.length === 0 ? (
              <div className="text-center py-12">
                <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <Clock className="w-8 h-8 text-gray-400" />
                </div>
                <h3 className="text-lg font-medium text-gray-900 mb-2">No Available Jobs</h3>
                <p className="text-sm text-gray-500">
                  There are no jobs available for translation at the moment. Check back later for new assignments.
                </p>
              </div>
            ) : (
              <div className="cards-grid grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-[18px]">
                {availableJobs.map((job) => (
                  <div
                    key={job.id}
                    className="job-card bg-white border border-gray-200 rounded-[14px] p-4 shadow-sm hover:shadow-lg hover:-translate-y-1 hover:border-[#2b7a66] transition-all duration-200 cursor-pointer relative min-w-[300px]"
                    onClick={() => openJobDetails(job)}
                  >
                    {/* Status chip + Eye Icon */}
                    <div className="absolute top-3 right-3 flex items-center gap-2">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] tracking-wide border ${(job as any).status === 'completed'
                        ? 'bg-[rgba(5,150,105,0.12)] text-[#065f46] border-[rgba(5,150,105,0.35)]'
                        : (job as any).status === 'in_progress'
                          ? 'bg-[rgba(59,130,246,0.12)] text-[#1e3a8a] border-[rgba(59,130,246,0.35)]'
                          : 'bg-[rgba(247,206,70,0.15)] text-[#8a6b11] border-[rgba(247,206,70,0.45)]'
                        }`}>
                        {String((job as any).status || '').replace('_', ' ')}
                      </span>
                      <button
                        className="card-eye w-6 h-6 flex items-center justify-center text-gray-400 hover:text-[#2b7a66] transition-colors"
                        onClick={(e) => {
                          e.stopPropagation()
                          openJobDetails(job)
                        }}
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                    </div>

                    {/* Project Name */}
                    <p className="text-xs uppercase text-gray-500 font-medium tracking-wide mb-2">
                      {job.project_name}
                    </p>

                    {/* Job Title */}
                    <TooltipProvider>
                      <Tooltip>
                        <TooltipTrigger asChild>
                          <h3 className="text-lg font-semibold text-gray-900 mb-3 truncate block max-w-[200px]">
                            {job.job_name}
                          </h3>
                        </TooltipTrigger>
                        <TooltipContent side="top" align="start" className="max-w-[300px] z-50">
                          <div className="text-xs">
                            <div className="font-medium break-words">{job.job_name}</div>
                          </div>
                        </TooltipContent>
                      </Tooltip>
                    </TooltipProvider>

                    {/* Language Direction */}
                    <div className="flex items-center gap-2 mb-3">
                      <span className="chip bg-gradient-to-r from-purple-50 to-pink-50 text-purple-700 px-2 py-1 rounded-full text-xs font-medium">
                        {job.source_language} → {job.target_language}
                      </span>
                    </div>

                    {/* Job Stage */}
                    <div className="text-sm text-gray-600 mb-3 flex items-center gap-2">
                      <span>Stage:</span>
                      <span className="font-medium text-[#2b7a66]">{job.job_stage}</span>
                    </div>

                    {/* Stats */}
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-gray-600">Total Segments:</span>
                        <span className="font-medium text-gray-900">{job.total_segments}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-gray-600">Completed:</span>
                        <span className="font-medium text-[#2e7d58]">{job.completed_tasks}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-gray-600">Pending:</span>
                        <span className="font-medium text-[#f2c94c]">{job.pending_tasks}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* All Jobs Section (includes available + completed) */}
          <section>
            <h2 className="text-xl font-semibold text-gray-900 mb-4">All Jobs</h2>
            {isLoading ? (
              <div className="grid grid-cols-1 gap-3">
                {[...Array(6)].map((_, i) => (
                  <div key={i} className="h-10 bg-gray-200 rounded animate-pulse" />
                ))}
              </div>
            ) : (availableJobs.length + completedJobs.length) === 0 ? (
              <div className="text-center py-12">
                <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <CheckCircle2 className="w-8 h-8 text-gray-400" />
                </div>
                <h3 className="text-lg font-medium text-gray-900 mb-2">No Jobs</h3>
                <p className="text-sm text-gray-500">
                  No jobs to show right now.
                </p>
              </div>
            ) : (
              <DataTable
                columns={completedJobColumns}
                data={[...availableJobs, ...completedJobs] as unknown as CompletedJobRow[]}
                totalItems={availableJobs.length + completedJobs.length}
                currentPage={1}
                pageSize={(availableJobs.length + completedJobs.length) || 10}
                selectable={false}
                defaultShowFilters={false}
                manualFiltering={false}
              />
            )}
          </section>
        </div>
      </div>
    </div>
  )
}
