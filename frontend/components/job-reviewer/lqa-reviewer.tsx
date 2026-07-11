"use client"

import React, { useState, useEffect, useRef } from 'react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  ChevronLeft,
  ChevronRight,
  ArrowLeft,
  PanelLeftClose,
  PanelLeftOpen,
  CheckCircle
} from 'lucide-react'
import { TooltipProvider } from '@/components/ui/tooltip'
import { apiRequest } from '@/services/api'
import { getTbMatches, TbMatch, TbMatchesResponse, getAiResults, AiResult, AiResultsResponse, editLqaResult, LqaEditPayload, getFirstReviewSegment, filterFileData, submitFirstReviewAction, FirstReviewActionPayload, submitFirstReviewerStage, getJobProjectInfo } from '@/services/jobService'
import { toast } from '@/lib/toast'
import { useRouter } from 'next/navigation'
import { SubmitStageConfirmationModal } from './components/SubmitStageConfirmationModal'
import { useAppSelector } from '@/store/hooks'

// Keep FileDataResponse for fallback
interface FileDataResponse {
  success: boolean
  data: {
    job_info: {
      id: number
      name: string
      status: string
      source_language: string
      target_language: string
      project: string
      created_at: string
      updated_at: string
    }
    file_info: {
      file_name: string
      file_path: string
      file_size: number
      total_rows: number
      total_columns: number
    }
    headers: {
      source_header: string
      target_header: string
      segment_order_header: string
      configured_columns: string[]
    }
    file_data: Array<{
      segment_order: number
      source_text: string
      target_text: string
    }>
    statistics: {
      total_segments: number
      processed_segments: number
      average_source_length: number
      average_target_length: number
    }
    review_stages: {
      [key: string]: {
        status: string
        assigned_to?: string
        due_date?: string
        results_count?: number
        completed_at?: string
      }
    }
  }
}

interface FileDataItem {
  segment_order: number
  source_text: string
  target_text: string
}

// Import smaller components
import {
  ContextDialog,
  TbMatchesDialog,
  ContextDrawer,
  TbMatchesDrawer,
  SegmentEditor,
  ErrorSection,
  ActionButtons,
  EditableErrorSection
} from './components'
import { useWordLevelDiff } from './hooks'

interface LQASegment {
  segmentId: string
  source: string
  target: string
  editedTarget: string
  rationale: string
  errors: Array<{
    category: string
    severity: string
  }>
  tb_matches: Array<{
    src: string
    trg: string
    score: number
  }>
}

interface JobReviewerProps {
  jobId: string
  jobName: string
  fileName: string
}

interface FileDataResponse {
  success: boolean
  data: {
    job_info: {
      id: number
      name: string
      status: string
      source_language: string
      target_language: string
      project: string
      created_at: string
      updated_at: string
    }
    file_info: {
      file_name: string
      file_path: string
      file_size: number
      total_rows: number
      total_columns: number
    }
    headers: {
      source_header: string
      target_header: string
      segment_order_header: string
      configured_columns: string[]
    }
    file_data: Array<{
      segment_order: number
      source_text: string
      target_text: string
    }>
    statistics: {
      total_segments: number
      processed_segments: number
      average_source_length: number
      average_target_length: number
    }
    review_stages: {
      [key: string]: {
        status: string
        assigned_to?: string
        due_date?: string
        results_count?: number
        completed_at?: string
      }
    }
  }
}




export function LQAReviewer({ jobId, jobName, fileName, initialSegmentOrder }: JobReviewerProps & { initialSegmentOrder?: string }) {
  const router = useRouter()
  const { user } = useAppSelector((state) => state.auth)

  // Hydration fix: Track if component is mounted on client
  const [isMounted, setIsMounted] = useState(false)

  const [currentSegmentIndex, setCurrentSegmentIndex] = useState(0)
  const [hasNavigatedToInitialSegment, setHasNavigatedToInitialSegment] = useState(false)
  const [isEditMode, setIsEditMode] = useState(false)
  const [hasChanges, setHasChanges] = useState(false)
  const [showContextDialog, setShowContextDialog] = useState(false)
  const [showTbMatchesDialog, setShowTbMatchesDialog] = useState(false)
  const [showContextDrawer, setShowContextDrawer] = useState(false)
  const [showTbMatchesDrawer, setShowTbMatchesDrawer] = useState(false)
  const [trackChanges, setTrackChanges] = useState(true)
  const [editedTarget, setEditedTarget] = useState("")
  const [editedRationale, setEditedRationale] = useState("")
  const [errors, setErrors] = useState<Array<{ category: string; severity: string }>>([])
  const [sourceFilter, setSourceFilter] = useState("")
  const [targetFilter, setTargetFilter] = useState("")

  // AI Results API states
  const [aiResults, setAiResults] = useState<AiResult[]>([])
  const [nextUrl, setNextUrl] = useState<string | null>(null)
  const [jobInfo, setJobInfo] = useState<AiResultsResponse['job_info'] | null>(null)
  const [totalCount, setTotalCount] = useState<number>(0)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isLoadingNext, setIsLoadingNext] = useState(false)

  // TB matches states
  const [tbMatches, setTbMatches] = useState<TbMatch[]>([])
  const [isLoadingTbMatches, setIsLoadingTbMatches] = useState(false)
  const [tbMatchesError, setTbMatchesError] = useState<string | null>(null)

  // Full Context states
  const [fileData, setFileData] = useState<FileDataItem[]>([])
  const [isLoadingContext, setIsLoadingContext] = useState(false)
  const [contextError, setContextError] = useState<string | null>(null)
  const [hasMoreContext, setHasMoreContext] = useState(true)
  const [contextPage, setContextPage] = useState(1)
  const [isLoadingMoreContext, setIsLoadingMoreContext] = useState(false)

  // Accepted segments tracking
  const [acceptedSegments, setAcceptedSegments] = useState<Set<number>>(new Set())

  // Submit stage state
  const [isSubmittingStage, setIsSubmittingStage] = useState(false)
  const [submitModalOpen, setSubmitModalOpen] = useState(false)

  // Rejected segments tracking
  const [rejectedSegments, setRejectedSegments] = useState<Set<number>>(new Set())

  // Edited segments tracking
  const [editedSegments, setEditedSegments] = useState<Set<number>>(new Set())

  // Editable errors state
  const [editableErrors, setEditableErrors] = useState<Array<{ category: string, severity: string }>>([])

  // Loading state for save changes
  const [isSavingChanges, setIsSavingChanges] = useState(false)

  const { generateWordLevelDiff } = useWordLevelDiff()
  const currentSegment = aiResults[currentSegmentIndex]

  // Fetch TB matches for current segment
  const fetchTbMatches = async (segmentId: string) => {
    if (!segmentId || !jobId) return

    setIsLoadingTbMatches(true)
    setTbMatchesError(null)

    try {
      const response = await getTbMatches(Number(jobId), segmentId) as TbMatchesResponse

      if (response?.success && response?.data?.matches) {
        setTbMatches(response.data.matches)
      } else {
        setTbMatches([])
      }
    } catch (err: any) {
      setTbMatchesError(`Error loading TB matches: ${err?.message || 'Unknown error'}`)
      setTbMatches([])
    } finally {
      setIsLoadingTbMatches(false)
    }
  }

  // Fetch AI results from API
  const fetchAiResults = async (url?: string) => {
    try {
      if (!url) {
        setIsLoading(true)
        setError(null)
      } else {
        setIsLoadingNext(true)
      }

      // Validate jobId before making the request
      if (!jobId || isNaN(Number(jobId))) {
        throw new Error(`Invalid job ID: ${jobId}`)
      }

      const response = await getAiResults(Number(jobId), url, { page: 1, page_size: 1000 }) as AiResultsResponse

      if (response?.results) {
        if (url) {
          // Append to existing results for pagination
          setAiResults(prev => {
            const next = [...prev, ...response.results]
            // Merge action states from newly appended items
            const newAccepted = new Set(acceptedSegments)
            const newRejected = new Set(rejectedSegments)
            const newEdited = new Set(editedSegments)
            response.results.forEach((r: any) => {
              const id = r.id
              if (!id) return
              // Clear previous state for this id
              newAccepted.delete(id); newRejected.delete(id); newEdited.delete(id)
              switch ((r as any).action) {
                case 'accept': newAccepted.add(id); break
                case 'reject': newRejected.add(id); break
                case 'edit': newEdited.add(id); break
              }
            })
            setAcceptedSegments(newAccepted)
            setRejectedSegments(newRejected)
            setEditedSegments(newEdited)
            return next
          })
        } else {
          // Initial load
          setAiResults(response.results)
          setJobInfo(response.job_info)
          setTotalCount(response.count || 0)
          // Initialize action state sets from API results
          const initAccepted = new Set<number>()
          const initRejected = new Set<number>()
          const initEdited = new Set<number>()
          response.results.forEach((r: any) => {
            const id = r.id
            if (!id) return
            switch ((r as any).action) {
              case 'accept': initAccepted.add(id); break
              case 'reject': initRejected.add(id); break
              case 'edit': initEdited.add(id); break
            }
          })
          setAcceptedSegments(initAccepted)
          setRejectedSegments(initRejected)
          setEditedSegments(initEdited)
        }
        setNextUrl(response.next)
      } else {
        setError('Failed to fetch AI results - no results in response')
      }
    } catch (err: any) {
      // More specific error messages
      let errorMessage = 'Unknown error'
      if (err?.message?.includes('404')) {
        errorMessage = 'AI results endpoint not found. The API might not be implemented yet.'
      } else if (err?.message?.includes('401') || err?.message?.includes('403')) {
        errorMessage = 'Authentication failed. Please check your login status.'
      } else if (err?.message?.includes('500')) {
        errorMessage = 'Server error. Please try again later.'
      } else if (err?.message?.includes('Network')) {
        errorMessage = 'Network error. Please check your connection.'
      } else if (err?.message) {
        errorMessage = err.message
      }

      setError(`Error loading AI results: ${errorMessage}`)

      // If this is the initial load and AI results API fails, try fallback to file-data API
      if (!url && err?.message?.includes('404')) {
        try {
          await fetchFallbackData()
        } catch (fallbackErr) {
          // Fallback failed, keep the original error
        }
      }
    } finally {
      setIsLoading(false)
      setIsLoadingNext(false)
    }
  }

  // Fetch Full Context data (supports pagination + source_search + target_search)
  const fetchFullContext = async (page: number = 1, append: boolean = false) => {
    try {
      if (append) {
        setIsLoadingMoreContext(true)
      } else {
        setIsLoadingContext(true)
        setContextError(null)
        setFileData([])
        setContextPage(1)
      }

      const response = await getFileDataWithParams(Number(jobId), {
        page,
        page_size: FILE_DATA_PAGE_SIZE,
        source_search: sourceFilter?.trim() || undefined,
        target_search: targetFilter?.trim() || undefined
      }) as FileDataResponse

      if (response?.success && response?.data?.file_data) {
        const newData = response.data.file_data
        const pagination = (response.data as any)?.pagination
        if (append) {
          setFileData(prev => {
            const existingSegmentOrders = new Set(prev.map(item => item.segment_order))
            const uniqueNewData = newData.filter(item => !existingSegmentOrders.has(item.segment_order))
            return [...prev, ...uniqueNewData]
          })
        } else {
          setFileData(newData)
        }
        const hasMore = pagination?.has_next ?? newData.length === FILE_DATA_PAGE_SIZE
        setHasMoreContext(hasMore)
        setContextPage(page)
        if (!hasMore) {
          setIsLoadingMoreContext(false)
        }
      } else {
        setContextError('Failed to load full context data')
        setHasMoreContext(false)
      }
    } catch (err: any) {
      setContextError(`Error loading full context: ${err.message}`)
    } finally {
      setIsLoadingContext(false)
      setIsLoadingMoreContext(false)
    }
  }

  // Refetch full context when filters change (with 2s debounce)
  useEffect(() => {
    const timeoutId = setTimeout(() => {
      if (jobId) {
        fetchFullContext(1, false)
      }
    }, 2000)
    return () => clearTimeout(timeoutId)
  }, [sourceFilter, targetFilter])

  // Load more context data
  const loadMoreContext = async () => {
    if (!isLoadingMoreContext && hasMoreContext && !isLoadingContext) {
      await fetchFullContext(contextPage + 1, true)
    }
  }

  // Fallback function to use file-data API if AI results API is not available
  const fetchFallbackData = async () => {
    try {
      const response = await apiRequest(`/jobs/${jobId}/file-data/`, 'GET') as FileDataResponse

      if (response?.success && response?.data?.file_data) {
        // Transform file data to AI results format
        const fallbackResults: AiResult[] = response.data.file_data.map((item, index) => ({
          id: index + 1,
          job: response.data.job_info.id,
          segment_order: item.segment_order,
          processing_status: 'completed',
          source_text: item.source_text,
          target_text: item.target_text,
          lqa_status: 'pending',
          edited_target: item.target_text, // Use target as edited target for fallback
          rationale: '',
          error_1_category: null,
          error_1_severity: null,
          error_2_category: null,
          error_2_severity: null,
          error_3_category: null,
          error_3_severity: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString()
        }))

        setAiResults(fallbackResults)
        setJobInfo({
          id: response.data.job_info.id,
          name: response.data.job_info.name,
          status: response.data.job_info.status,
          stages: response.data.job_info.source_language + ' → ' + response.data.job_info.target_language
        })
        setNextUrl(null) // No pagination for fallback
        setError(null)
      }
    } catch (fallbackErr) {
      throw fallbackErr
    }
  }

  // Hydration fix: Set mounted state after client-side hydration
  useEffect(() => {
    setIsMounted(true)
  }, [])

  // Fetch AI results and Full Context on mount (client-side only)
  useEffect(() => {
    if (isMounted && jobId) {
      fetchAiResults()
      fetchFullContext()
    }
  }, [isMounted, jobId])

  // When results are loaded and URL specifies a segment, jump to that segment
  useEffect(() => {
    if (!initialSegmentOrder) {
      setHasNavigatedToInitialSegment(true)
      return
    }
    if (hasNavigatedToInitialSegment) return
    if (aiResults.length === 0) return

    const targetOrder = Number(initialSegmentOrder)
    if (Number.isNaN(targetOrder)) {
      setHasNavigatedToInitialSegment(true)
      return
    }

    console.log('LQAReviewer - Looking for segment order:', targetOrder)
    const index = aiResults.findIndex(seg => seg.segment_order === targetOrder)

    if (index >= 0) {
      console.log('LQAReviewer - Navigating to segment:', targetOrder, 'at index:', index)
      setCurrentSegmentIndex(index)
    }
    setHasNavigatedToInitialSegment(true)
  }, [initialSegmentOrder, aiResults.length, hasNavigatedToInitialSegment])

  // Consolidated effect for segment changes - handles both data refresh and TB matches
  useEffect(() => {
    if (aiResults.length > 0 && currentSegmentIndex >= 0) {
      // If we have an initial segment to jump to, and we haven't jumped yet,
      // wait for the jump effect to handle it.
      if (initialSegmentOrder && !hasNavigatedToInitialSegment) {
        return
      }

      const currentSegmentData = aiResults[currentSegmentIndex]
      if (currentSegmentData && currentSegmentData.segment_order !== undefined) {
        console.log('Refetching current segment data:', currentSegmentData.segment_order)

        // First fetch the specific segment data
        fetchSpecificFirstReviewSegment(currentSegmentData.segment_order)

        // Then fetch TB matches for the current segment
        fetchTbMatches(currentSegmentData.segment_order.toString())
      }
    }
  }, [currentSegmentIndex, aiResults.length, hasNavigatedToInitialSegment])

  // Separate effect for UI state updates when currentSegment changes
  useEffect(() => {
    if (currentSegment) {
      setEditedTarget(currentSegment.edited_target || "")
      setEditedRationale(currentSegment.rationale || "") // Use rationale from AI results
      setErrors([]) // No errors in AI results
      setTrackChanges(true) // Reset track changes to enabled when switching segments

      // Initialize editable errors from AI results
      const errors = []
      if (currentSegment.error_1_category) {
        errors.push({
          category: currentSegment.error_1_category,
          severity: currentSegment.error_1_severity || ''
        })
      }
      if (currentSegment.error_2_category) {
        errors.push({
          category: currentSegment.error_2_category,
          severity: currentSegment.error_2_severity || ''
        })
      }
      if (currentSegment.error_3_category) {
        errors.push({
          category: currentSegment.error_3_category,
          severity: currentSegment.error_3_severity || ''
        })
      }
      setEditableErrors(errors)
    }
  }, [currentSegment]) // Only depend on currentSegment, not currentSegmentIndex

  const handleAccept = async () => {
    if (!currentSegment || !jobId || isSavingChanges) return

    setIsSavingChanges(true)
    try {
      const payload: FirstReviewActionPayload = {
        ai_processing_result_id: currentSegment.ai_processing_result_id,
        segment_id: currentSegment.segment_order,
        action: 'accept'
      }

      const response = await submitFirstReviewAction(parseInt(jobId), payload)

      if (response.success) {
        setAiResults(prev => prev.map(s =>
          s.segment_order === currentSegment.segment_order
            ? { ...s, action: 'accept' }
            : s
        ))
        setAcceptedSegments(prev => new Set(prev).add(currentSegment.segment_order))
        toast.success('Segment accepted successfully', { id: 'segment-action' })
        handleNext(false) // Don't show pagination toast to avoid duplicate toasts
      } else {
        toast.error(response.message || 'Failed to accept segment', { id: 'segment-action' })
      }
    } catch (error) {
      console.error('Error accepting segment:', error)
      toast.error('Failed to accept segment', { id: 'segment-action' })
    } finally {
      setIsSavingChanges(false)
    }
  }

  const handleReject = async () => {
    if (!currentSegment || !jobId || isSavingChanges) return

    setIsSavingChanges(true)
    try {
      const payload: FirstReviewActionPayload = {
        ai_processing_result_id: currentSegment.ai_processing_result_id,
        segment_id: currentSegment.segment_order,
        action: 'reject'
      }

      const response = await submitFirstReviewAction(parseInt(jobId), payload)

      if (response.success) {
        setAiResults(prev => prev.map(s =>
          s.segment_order === currentSegment.segment_order
            ? { ...s, action: 'reject' }
            : s
        ))
        setRejectedSegments(prev => new Set(prev).add(currentSegment.segment_order))
        toast.success('Segment rejected successfully', { id: 'segment-action' })
        handleNext(false) // Don't show pagination toast to avoid duplicate toasts
      } else {
        toast.error(response.message || 'Failed to reject segment', { id: 'segment-action' })
      }
    } catch (error) {
      console.error('Error rejecting segment:', error)
      toast.error('Failed to reject segment', { id: 'segment-action' })
    } finally {
      setIsSavingChanges(false)
    }
  }

  const handleNext = async (showPaginationToast = true) => {
    // Check if we need to load more data (when user reaches 20th segment of current page)
    const currentPage = Math.floor(currentSegmentIndex / 20) + 1
    const positionInPage = (currentSegmentIndex % 20) + 1

    // If user is at the 20th segment of current page and there's more data, load next page
    if (positionInPage === 20 && nextUrl && currentSegmentIndex < totalCount - 1) {
      try {
        await fetchAiResults(nextUrl)
        // Move to the first item of the newly loaded data
        setCurrentSegmentIndex(prev => prev + 1)
      } catch (err) {
        console.error('Error loading next page:', err)
        toast.error('Failed to load next page')
      }
    } else if (currentSegmentIndex < aiResults.length - 1) {
      // Move to next item in loaded results; fetching handled by effect
      const nextIndex = currentSegmentIndex + 1
      setCurrentSegmentIndex(nextIndex)
    } else if (currentSegmentIndex === aiResults.length - 1 && nextUrl) {
      // Fallback: We're at the last loaded item and there's more data to fetch
      try {
        await fetchAiResults(nextUrl)
        setCurrentSegmentIndex(prev => prev + 1)
      } catch (err) {
        console.error('Error loading next page:', err)
        toast.error('Failed to load next page')
      }
    }
  }

  const handlePrev = () => {
    if (currentSegmentIndex > 0) {
      const nextIndex = currentSegmentIndex - 1
      setCurrentSegmentIndex(nextIndex)
    }
  }

  const handleEdit = () => {
    setIsEditMode(true)
    setHasChanges(false)
  }

  const handleSubmit = async () => {
    if (!currentSegment || !jobId) return

    setIsSavingChanges(true)

    try {
      const payload: FirstReviewActionPayload = {
        ai_processing_result_id: currentSegment.ai_processing_result_id,
        segment_id: currentSegment.segment_order,
        action: "edit",
        edited_target: editedTarget,
        rationale: editedRationale
      }

      // Map up to three editable errors into payload fields if provided
      const nonEmptyErrors = (editableErrors || []).filter(e => (e.category && e.category.trim()) || (e.severity && e.severity.trim()))
      if (nonEmptyErrors[0]) {
        ; (payload as any).error_1_category = nonEmptyErrors[0].category || null
          ; (payload as any).error_1_severity = nonEmptyErrors[0].severity || null
      }
      if (nonEmptyErrors[1]) {
        ; (payload as any).error_2_category = nonEmptyErrors[1].category || null
          ; (payload as any).error_2_severity = nonEmptyErrors[1].severity || null
      }
      if (nonEmptyErrors[2]) {
        ; (payload as any).error_3_category = nonEmptyErrors[2].category || null
          ; (payload as any).error_3_severity = nonEmptyErrors[2].severity || null
      }

      const response = await submitFirstReviewAction(parseInt(jobId), payload)

      if (response.success) {
        setAiResults(prev => prev.map(s =>
          s.segment_order === currentSegment.segment_order
            ? { ...s, action: 'edit' }
            : s
        ))
        setEditedSegments(prev => new Set(prev).add(currentSegment.segment_order))
        setIsEditMode(false)
        setHasChanges(false)

        // Show success toast
        toast.success('Changes saved successfully!', {
          id: 'segment-action',
          description: 'Segment has been edited and saved.',
          duration: 3000,
        })

        handleNext(false) // Don't show pagination toast to avoid duplicate toasts
      } else {
        // Show error toast
        toast.error('Failed to save changes', {
          description: response.message || 'An error occurred while saving your changes.',
          duration: 4000,
        })
      }
    } catch (error: any) {
      // Show error toast
      toast.error('Failed to save changes', {
        description: error.message || 'An unexpected error occurred while saving your changes.',
        duration: 4000,
      })
    } finally {
      setIsSavingChanges(false)
    }
  }

  const handleCancel = () => {
    setIsEditMode(false)
    setHasChanges(false)
    if (currentSegment) {
      setEditedTarget(currentSegment.edited_target || "")
      setEditedRationale(currentSegment.rationale || "")
      setErrors([])

      // Reset editable errors to original state
      const errors = []
      if (currentSegment.error_1_category) {
        errors.push({
          category: currentSegment.error_1_category,
          severity: currentSegment.error_1_severity || ''
        })
      }
      if (currentSegment.error_2_category) {
        errors.push({
          category: currentSegment.error_2_category,
          severity: currentSegment.error_2_severity || ''
        })
      }
      if (currentSegment.error_3_category) {
        errors.push({
          category: currentSegment.error_3_category,
          severity: currentSegment.error_3_severity || ''
        })
      }
      setEditableErrors(errors)
    }
  }

  // Error handling functions
  const handleAddError = () => {
    if (editableErrors.length < 3) {
      setEditableErrors(prev => [...prev, { category: '', severity: '' }])
      setHasChanges(true)
    }
  }

  const handleRemoveError = (index: number) => {
    setEditableErrors(prev => prev.filter((_, i) => i !== index))
    setHasChanges(true)
  }

  const handleUpdateError = (index: number, field: 'category' | 'severity', value: string) => {
    setEditableErrors(prev => prev.map((error, i) =>
      i === index ? { ...error, [field]: value } : error
    ))
    setHasChanges(true)
  }

  // Check if any segment is pending (for linguist role)
  const hasPendingSegments = aiResults.some(segment =>
    !segment.action || segment.action.toLowerCase() === 'pending'
  )

  // For linguists, disable submit if any segment is pending
  const isSubmitDisabled = user?.role === 'linguist' && hasPendingSegments

  const handleSubmitStage = () => {
    setSubmitModalOpen(true)
  }

  const handleSubmitStageConfirm = async () => {
    setIsSubmittingStage(true)
    try {
      const result = await submitFirstReviewerStage(parseInt(jobId))
      if (result.success) {
        toast.success('First reviewer stage submitted successfully')
        setSubmitModalOpen(false)

        // Reload parent window if opened from job detail page
        if (window.opener && !window.opener.closed) {
          window.opener.location.reload()
        }

        // Close the editor tab instead of redirecting
        window.close()
      } else {
        toast.error(result.message || 'Failed to submit first reviewer stage')
      }
    } catch (error: any) {
      console.error('Error submitting first reviewer stage:', error)
      toast.error(error?.message || 'Failed to submit first reviewer stage')
    } finally {
      setIsSubmittingStage(false)
    }
  }

  const handleUndo = () => {
    if (currentSegment) {
      setAiResults(prev => prev.map(s =>
        s.segment_order === currentSegment.segment_order
          ? { ...s, action: null }
          : s
      ))
      // Remove segment from all action sets
      setAcceptedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(currentSegment.segment_order)
        return newSet
      })
      setRejectedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(currentSegment.segment_order)
        return newSet
      })
      setEditedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(currentSegment.segment_order)
        return newSet
      })

      // Reset edit mode if currently editing
      if (isEditMode) {
        setIsEditMode(false)
        setHasChanges(false)
      }

      // Show toast notification
      toast.success('Action undone', {
        id: 'segment-action',
        description: 'All actions have been reset for this segment.',
        duration: 2000,
      })
    }
  }


  // Handler functions
  const handleSegmentSelect = (segmentOrder: string) => {
    const segmentIndex = aiResults.findIndex(seg => seg.segment_order.toString() === segmentOrder)
    if (segmentIndex !== -1) {
      setCurrentSegmentIndex(segmentIndex)
    }
  }

  // Fetch specific first-review segment on navigation
  const fetchSpecificFirstReviewSegment = async (segmentOrder: number) => {
    try {
      const response = await getFirstReviewSegment(Number(jobId), segmentOrder)
      if (response.success && response.data) {
        setAiResults(prev => {
          const next = [...prev]
          const idx = next.findIndex(s => s.segment_order === segmentOrder)
          if (idx !== -1) next[idx] = response.data!
          return next
        })
        // Sync action sets for this updated segment
        const seg = response.data as any
        const segKey = seg?.segment_order
        if (segKey !== undefined && segKey !== null) {
          setAcceptedSegments(prev => { const s = new Set(prev); s.delete(segKey); if (seg.action === 'accept') s.add(segKey); return s })
          setRejectedSegments(prev => { const s = new Set(prev); s.delete(segKey); if (seg.action === 'reject') s.add(segKey); return s })
          setEditedSegments(prev => { const s = new Set(prev); s.delete(segKey); if (seg.action === 'edit') s.add(segKey); return s })
        }
      }
    } catch { }
  }



  // Keyboard shortcuts - only on client side
  useEffect(() => {
    if (!isMounted) return

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) {
        return
      }

      switch (e.key) {
        case 'ArrowLeft':
          e.preventDefault()
          handlePrev()
          break
        case 'ArrowRight':
          e.preventDefault()
          handleNext()
          break
        case 'a':
        case 'A':
          if (!isEditMode) {
            e.preventDefault()
            handleAccept()
          }
          break
        case 'r':
        case 'R':
          if (!isEditMode) {
            e.preventDefault()
            handleReject()
          }
          break
        case 'e':
        case 'E':
          if (!isEditMode) {
            e.preventDefault()
            handleEdit()
          }
          break
        case 'Enter':
          if (isEditMode && e.ctrlKey && hasChanges) {
            e.preventDefault()
            handleSubmit()
          }
          break
        case 'Escape':
          if (isEditMode) {
            e.preventDefault()
            handleCancel()
          }
          break
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [isMounted, currentSegmentIndex, isEditMode, hasChanges])

  // Hydration fix: Show loading skeleton during SSR and initial hydration
  if (!isMounted) {
    return (
      <div className="h-screen w-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-green-600"></div>
          <div className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-[#00ab7d]"></div>
            <span className="text-gray-600">Loading reviewer...</span>
          </div>
        </div>
      </div>
    )
  }

  // Show loading state while fetching AI results
  if (isLoading) {
    return (
      <div className="h-screen w-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-green-600"></div>
          <div className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-[#00ab7d]"></div>
            <span className="text-gray-600">Loading AI results...</span>
          </div>
        </div>
      </div>
    )
  }

  // Show error state
  if (error) {
    return (
      <div className="h-screen w-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4 max-w-md">
          <div className="text-red-600 text-center">
            <p className="text-lg font-semibold">Error Loading Data</p>
            <p className="text-sm">{error}</p>
          </div>
          <div className="flex gap-2">
            <Button onClick={() => fetchAiResults()} variant="outline">
              Retry AI Results
            </Button>
            <Button onClick={() => fetchFallbackData()} variant="outline">
              Try Fallback
            </Button>
          </div>
        </div>
      </div>
    )
  }

  // Show no data state
  if (aiResults.length === 0) {
    return (
      <div className="h-screen w-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <p className="text-gray-600 text-lg">No AI results available</p>
          <p className="text-gray-500 text-sm">No segments found for this job</p>
        </div>
      </div>
    )
  }

  if (!currentSegment) {
    return (
      <div className="flex items-center justify-center h-screen">
        <div className="flex items-center gap-2">
          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-[#00ab7d]"></div>
          <span className="text-gray-600">Initializing reviewer...</span>
        </div>
      </div>
    )
  }

  return (
    <TooltipProvider>
      <div className="h-screen w-screen bg-gray-50 flex overflow-hidden" suppressHydrationWarning>
        {/* Context Drawer - Client only */}
        {isMounted && (
          <ContextDrawer
            isOpen={showContextDrawer}
            onClose={() => setShowContextDrawer(false)}
            fileData={fileData}
            isLoading={isLoadingContext}
            isLoadingMore={isLoadingMoreContext}
            hasMore={hasMoreContext}
            error={contextError}
            onRetry={() => fetchFullContext(1, false)}
            onLoadMore={loadMoreContext}
            currentSegmentId={currentSegment?.segment_order?.toString() || ""}
            sourceFilter={sourceFilter}
            targetFilter={targetFilter}
            onSourceFilterChange={setSourceFilter}
            onTargetFilterChange={setTargetFilter}
            onSegmentSelect={handleSegmentSelect}
            serverFiltered={Boolean(sourceFilter || targetFilter)}
          />
        )}

        {/* TB Matches Drawer - Client only */}
        {isMounted && (
          <TbMatchesDrawer
            isOpen={showTbMatchesDrawer}
            onClose={() => setShowTbMatchesDrawer(false)}
            tbMatches={tbMatches}
            isLoading={isLoadingTbMatches}
            error={tbMatchesError}
            onRetry={() => currentSegment && fetchTbMatches(currentSegment.segmentId)}
          />
        )}

        {/* Main Content */}
        <div className={`flex-1 flex flex-col transition-all duration-300 ease-in-out ${showContextDrawer ? 'ml-0' : 'ml-0'
          }`}>
          {/* Header */}
          <div className="bg-gradient-to-r from-green-600 to-green-700 text-white shadow-lg flex-shrink-0">
            <div className="max-w-full mx-auto px-2 py-2">
              <div className="flex items-center justify-between">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    if (typeof window !== 'undefined') {
                      window.close()
                    }
                  }}
                  className="text-white hover:bg-white/20"
                >
                  <ArrowLeft className="h-4 w-4 mr-2" />
                  Close
                </Button>

                <div className="flex items-center gap-3">
                  <span className="text-sm opacity-90">{jobInfo?.name || fileName}</span>
                  <Badge variant="secondary" className="bg-white/20 text-white">
                    Segment {currentSegment.segment_order}
                  </Badge>
                  <span className="text-sm opacity-80">
                    ({currentSegmentIndex + 1} of {totalCount || aiResults.length})
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    onClick={handleSubmitStage}
                    disabled={isSubmittingStage || isSubmitDisabled}
                    size="sm"
                    className="bg-white text-green-700 hover:bg-white/90"
                    title={isSubmitDisabled ? "Cannot submit: Some segments are still pending" : ""}
                  >
                    {isSubmittingStage ? (
                      <>
                        <div className="w-4 h-4 border-2 border-green-700 border-t-transparent rounded-full animate-spin mr-2" />
                        Submitting...
                      </>
                    ) : (
                      <>
                        <CheckCircle className="h-4 w-4 mr-2" />
                        Submit Stage
                      </>
                    )}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={handlePrev}
                    disabled={currentSegmentIndex === 0}
                    className="text-white hover:bg-white/20"
                    title="Previous (←)"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={handleNext}
                    disabled={currentSegmentIndex >= (totalCount || aiResults.length) - 1}
                    className="text-white hover:bg-white/20 flex items-center gap-1"
                    title="Next (→)"
                  >
                    <ChevronRight className="h-4 w-4" />
                    {isLoadingNext && (
                      <div className="animate-spin rounded-full h-3 w-3 border-b border-white"></div>
                    )}
                  </Button>
                </div>
              </div>
            </div>
          </div>

          {/* Main Content */}
          <div className="flex-1 p-2 overflow-hidden">
            <div className="max-w-full mx-auto h-full flex flex-col space-y-3 px-2">
              {/* Context and TB Match Buttons */}
              <div className="flex items-center justify-between flex-shrink-0">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowContextDrawer(!showContextDrawer)}
                  className="flex items-center gap-2 bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100 hover:border-slate-300 hover:text-slate-800"
                >
                  {showContextDrawer ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
                  Full Context
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setShowTbMatchesDrawer(!showTbMatchesDrawer)}
                  className="flex items-center gap-2 bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100 hover:border-slate-300 hover:text-slate-800"
                >
                  {showTbMatchesDrawer ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
                  TB Matches
                </Button>
              </div>

              <div className="grid grid-cols-4 gap-3 flex-1 min-h-0">
                {/* Left Column - Source and Target */}
                <div className="col-span-3 space-y-3 overflow-hidden">
                  <SegmentEditor
                    source={currentSegment.source_text}
                    target={currentSegment.target_text}
                    editedTarget={editedTarget}
                    editedTargetHtml=""
                    rationale={editedRationale}
                    isEditMode={isEditMode}
                    trackChanges={trackChanges}
                    onEditedTargetChange={(value) => {
                      setEditedTarget(value)
                      setHasChanges(true)
                    }}
                    onRationaleChange={(value) => {
                      setEditedRationale(value)
                      setHasChanges(true)
                    }}
                    onTrackChangesToggle={() => setTrackChanges(!trackChanges)}
                    generateWordLevelDiff={(original, modified) => generateWordLevelDiff(original, modified, trackChanges)}
                  />
                </div>

                {/* Right Column - Editable Error Section */}
                <div className="col-span-1">
                  <EditableErrorSection
                    errors={editableErrors}
                    isEditMode={isEditMode}
                    onAddError={handleAddError}
                    onRemoveError={handleRemoveError}
                    onUpdateError={handleUpdateError}
                  />
                </div>
              </div>

              {/* Action Buttons */}
              {currentSegment && (
                <ActionButtons
                  isEditMode={isEditMode}
                  hasChanges={hasChanges}
                  isSaving={isSavingChanges}
                  saveDisabledExtra={isEditMode && editableErrors.some(e => !e.category || !e.severity)}
                  jobId={jobId}
                  currentResult={currentSegment}
                  isAccepted={acceptedSegments.has(currentSegment.segment_order)}
                  isRejected={rejectedSegments.has(currentSegment.segment_order)}
                  isEdited={editedSegments.has(currentSegment.segment_order)}
                  onAccept={handleAccept}
                  onReject={handleReject}
                  onEdit={handleEdit}
                  onSubmit={handleSubmit}
                  onCancel={handleCancel}
                  onUndo={handleUndo}
                  useCallbacksOnly={true}
                />
              )}
            </div>
          </div>
        </div>

        {/* Context Dialog - Client only */}
        {isMounted && (
          <ContextDialog
            open={showContextDialog}
            onOpenChange={setShowContextDialog}
            fileData={fileData}
            currentSegmentId={currentSegment?.segment_order?.toString() || ""}
            isLoading={isLoadingContext}
            error={contextError}
            onRetry={fetchFullContext}
          />
        )}

        {/* TB Matches Dialog - Client only */}
        {isMounted && (
          <TbMatchesDialog
            open={showTbMatchesDialog}
            onOpenChange={setShowTbMatchesDialog}
            tbMatches={tbMatches.map(match => ({
              src: match.source,
              trg: match.target,
              score: match.score || 0
            }))}
            isLoading={isLoadingTbMatches}
            error={tbMatchesError}
            onRetry={() => currentSegment && fetchTbMatches(currentSegment.segmentId)}
          />
        )}

        <SubmitStageConfirmationModal
          isOpen={submitModalOpen}
          onClose={() => setSubmitModalOpen(false)}
          onConfirm={handleSubmitStageConfirm}
          stageName="Reviewer 1"
          isSubmitting={isSubmittingStage}
        />
      </div>
    </TooltipProvider>
  )
}
