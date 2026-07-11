"use client"

import React, { useState, useEffect, useMemo, useCallback } from 'react'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useRouter } from 'next/navigation'
import { toast } from '@/lib/toast'
import { apiRequest } from '@/services/api'
import { filterFileData } from '@/services/jobService'
import { getTbMatches, TbMatch, TbMatchesResponse, getReviewer2Results, getReviewer2Segment, Reviewer2Result, Reviewer2ResultsResponse, Reviewer2SegmentResponse, submitReviewer2Action, Reviewer2ActionPayload, submitReviewer2Stage, getJobProjectInfo } from '@/services/jobService'

// Import components
import { Header } from './components/Header'
import { DrawerToggle } from './components/DrawerToggle'
import { FullContextDrawer } from './components/FullContextDrawer'
import { TbMatchesDrawer } from './components/TbMatchesDrawer'
import { SegmentContent } from './components/SegmentContent'
import { EditSection } from './components/EditSection'
import { ErrorsSection } from './components/ErrorsSection'
import { ActionButtons } from './components/ActionButtons'
import { CommentSection } from './components/CommentSection'
import { ContextDialog, TbMatchesDialog } from './components/Dialogs'
import { SubmitStageConfirmationModal } from './components/SubmitStageConfirmationModal'
import { useAppSelector } from '@/store/hooks'

// Import types and utilities
import { JobReviewerProps, Segment, ContextData } from './types'
import { MOCK_SEGMENT_DATA, MOCK_CORPUS_DATA, MOCK_TB_MATCHES } from './constants'
import { filterContextData, getKeyboardShortcuts } from './utils'

// FileDataResponse interface for context API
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

export function LQAReviewer2({ jobId, jobName, fileName, initialSegmentOrder }: JobReviewerProps & { initialSegmentOrder?: string }) {
  const router = useRouter()
  const { user } = useAppSelector((state) => state.auth)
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
  const [comment, setComment] = useState("")

  // Comment persistence per segment
  const [segmentComments, setSegmentComments] = useState<{ [key: string]: string }>({})

  // Track segments that have been submitted with comments (readonly state)
  const [submittedSegmentsWithComments, setSubmittedSegmentsWithComments] = useState<Set<string>>(new Set())

  // Track action states based on API data
  const [acceptedSegments, setAcceptedSegments] = useState<Set<string>>(new Set())
  const [rejectedSegments, setRejectedSegments] = useState<Set<string>>(new Set())
  const [editedSegments, setEditedSegments] = useState<Set<string>>(new Set())

  // API data states
  const [reviewer2Results, setReviewer2Results] = useState<Reviewer2Result[]>([])
  const [contextData, setContextData] = useState<FileDataItem[]>([])
  const [tbMatches, setTbMatches] = useState<TbMatch[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isLoadingContext, setIsLoadingContext] = useState(false)
  const [contextError, setContextError] = useState<string | null>(null)
  const [hasMoreContext, setHasMoreContext] = useState(true)
  const [contextPage, setContextPage] = useState(1)
  const [isLoadingMoreContext, setIsLoadingMoreContext] = useState(false)
  const [isLoadingTbMatches, setIsLoadingTbMatches] = useState(false)
  const [isLoadingSegment, setIsLoadingSegment] = useState(false)
  const [isSubmittingAction, setIsSubmittingAction] = useState(false)
  const [isMounted, setIsMounted] = useState(false)

  // Submit stage state
  const [isSubmittingStage, setIsSubmittingStage] = useState(false)
  const [submitModalOpen, setSubmitModalOpen] = useState(false)

  const transformToSegment = useCallback((apiData: Reviewer2Result): Segment | null => {
    if (!apiData) return null

    // Build errors array from API data
    const errors = []

    if (apiData.error_1_category && apiData.error_1_severity) {
      errors.push({ category: apiData.error_1_category, severity: apiData.error_1_severity })
    }

    if (apiData.error_2_category && apiData.error_2_severity) {
      errors.push({ category: apiData.error_2_category, severity: apiData.error_2_severity })
    }

    if (apiData.error_3_category && apiData.error_3_severity) {
      errors.push({ category: apiData.error_3_category, severity: apiData.error_3_severity })
    }

    return {
      segmentId: apiData.segment_order?.toString() || apiData.id?.toString() || '',
      source: apiData.source_text || '',
      target: apiData.target_text || '',
      editedTarget: apiData.edited_target || apiData.target_text || '',
      rationale: apiData.rationale || '',
      comment: apiData.comment || '',
      translator_comment: apiData.translator_comment || '',
      action: apiData.action || '',
      errors: errors,
      tb_matches: []
    }
  }, [])

  const currentSegment = useMemo(() => {
    const transformedSegment = transformToSegment(reviewer2Results[currentSegmentIndex])
    return transformedSegment || MOCK_SEGMENT_DATA[currentSegmentIndex]
  }, [reviewer2Results, currentSegmentIndex, transformToSegment])

  // Debug logging for action states
  console.log('Reviewer2 - Current segment:', currentSegment)
  console.log('Reviewer2 - Action states:', {
    accepted: Array.from(acceptedSegments),
    rejected: Array.from(rejectedSegments),
    edited: Array.from(editedSegments),
    submitted: Array.from(submittedSegmentsWithComments)
  })
  console.log('Reviewer2 - IsReadonly check:', {
    segmentId: currentSegment?.segmentId,
    inSubmitted: submittedSegmentsWithComments.has(currentSegment?.segmentId || ''),
    inAccepted: acceptedSegments.has(currentSegment?.segmentId || ''),
    inRejected: rejectedSegments.has(currentSegment?.segmentId || ''),
    inEdited: editedSegments.has(currentSegment?.segmentId || '')
  })

  // Restore comment when segment changes
  useEffect(() => {
    if (currentSegment) {
      const segmentId = currentSegment.segmentId

      // If segment has submitted action, use comment from API (readonly)
      if (submittedSegmentsWithComments.has(segmentId) || acceptedSegments.has(segmentId) || rejectedSegments.has(segmentId) || editedSegments.has(segmentId)) {
        // Use comment from API data if available, otherwise use saved comment
        const apiComment = currentSegment.comment || segmentComments[segmentId] || ""
        setComment(apiComment)
      } else {
        // For non-submitted segments, use saved comment or empty
        setComment(segmentComments[segmentId] || "")
      }
    }
  }, [currentSegmentIndex, submittedSegmentsWithComments, acceptedSegments, rejectedSegments, editedSegments])

  // Update action states based on API data
  useEffect(() => {
    if (reviewer2Results.length > 0) {
      const accepted = new Set<string>()
      const rejected = new Set<string>()
      const edited = new Set<string>()
      const submitted = new Set<string>()
      const newComments: { [key: string]: string } = {}

      reviewer2Results.forEach((result) => {
        const segmentId = result.segment_order?.toString() || result.id?.toString() || ''

        if (result.action) {
          submitted.add(segmentId)

          switch (result.action.toLowerCase()) {
            case 'accept':
            case 'agree':
              accepted.add(segmentId)
              break
            case 'reject':
            case 'disagree':
              rejected.add(segmentId)
              break
            case 'edit':
              edited.add(segmentId)
              break
          }

          if (result.comment) {
            newComments[segmentId] = result.comment
          }
        }
      })

      setAcceptedSegments(accepted)
      setRejectedSegments(rejected)
      setEditedSegments(edited)
      setSubmittedSegmentsWithComments(submitted)

      if (Object.keys(newComments).length > 0) {
        setSegmentComments(prev => {
          const combined = { ...prev, ...newComments }
          return JSON.stringify(prev) !== JSON.stringify(combined) ? combined : prev
        })
      }

      console.log('Reviewer2 - Updated action states:', { accepted, rejected, edited, submitted })
    }
  }, [reviewer2Results])

  // Filter context data based on search terms
  const filteredContextData: ContextData[] = contextData.length > 0
    ? contextData.filter(item => {
      const sourceMatch = item.source_text.toLowerCase().includes(sourceFilter.toLowerCase())
      const targetMatch = item.target_text.toLowerCase().includes(targetFilter.toLowerCase())
      return sourceMatch && targetMatch
    }).map((item, index) => ({
      id: item.segment_order.toString() || `api-${index}`,
      source: item.source_text,
      target: item.target_text
    }))
    : filterContextData(MOCK_CORPUS_DATA, sourceFilter, targetFilter).map((row, index) => ({
      id: row[0] || `mock-${index}`,
      source: row[1],
      target: row[2]
    }))

  // API fetch functions
  const fetchReviewer2Results = async () => {
    try {
      setIsLoading(true)
      const response = await getReviewer2Results(Number(jobId), { page: 1, page_size: 1000 })

      if (response.success && response.data?.results) {
        setReviewer2Results(response.data.results)
      } else {
        console.warn('No reviewer 2 results found, using mock data')
      }
    } catch (error) {
      console.error('Error fetching reviewer 2 results:', error)
      // Keep using mock data on error
    } finally {
      setIsLoading(false)
    }
  }

  const fetchSpecificSegment = async (segmentOrder: number) => {
    try {
      setIsLoadingSegment(true)
      const response = await getReviewer2Segment(Number(jobId), segmentOrder)

      if (response.success && response.data) {
        // Update the specific segment in the results array
        setReviewer2Results(prev => {
          const newResults = [...prev]
          const segmentIndex = newResults.findIndex(segment => segment.segment_order === segmentOrder)
          if (segmentIndex !== -1) {
            newResults[segmentIndex] = response.data!
          }
          return newResults
        })

        // If API returns a reviewer2 comment, mark for readonly display and store value
        if ((response.data as any).comment) {
          const segId = ((response.data as any).segment_order?.toString() || (response.data as any).id?.toString() || '')
          if (segId) {
            setSegmentComments(prev => ({
              ...prev,
              [segId]: (response.data as any).comment || ''
            }))
            setSubmittedSegmentsWithComments(prev => {
              const next = new Set(prev)
              next.add(segId)
              return next
            })
          }
        }
      } else {
        console.warn(`No data found for segment ${segmentOrder}`)
      }
    } catch (error) {
      console.error(`Error fetching segment ${segmentOrder}:`, error)
    } finally {
      setIsLoadingSegment(false)
    }
  }

  const fetchContextData = async (page: number = 1, append: boolean = false) => {
    try {
      if (append) {
        setIsLoadingMoreContext(true)
      } else {
        setIsLoadingContext(true)
        setContextError(null)
        setContextData([])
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
          setContextData(prev => {
            const existingOrders = new Set(prev.map(item => item.segment_order))
            const uniqueNew = newData.filter(item => !existingOrders.has(item.segment_order))
            return [...prev, ...uniqueNew]
          })
        } else {
          setContextData(newData)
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
    } catch (error: any) {
      setContextError(error?.message || 'Error fetching context data')
    } finally {
      setIsLoadingContext(false)
      setIsLoadingMoreContext(false)
    }
  }

  const loadMoreContext = async () => {
    if (!isLoadingMoreContext && hasMoreContext && !isLoadingContext) {
      await fetchContextData(contextPage + 1, true)
    }
  }

  // Refetch context when filters change (with 2s debounce)
  useEffect(() => {
    const timeoutId = setTimeout(() => {
      if (jobId) {
        fetchContextData(1, false)
      }
    }, 2000)
    return () => clearTimeout(timeoutId)
  }, [sourceFilter, targetFilter])

  const fetchTbMatches = async (segmentId: string) => {
    if (!segmentId || !jobId) return

    try {
      setIsLoadingTbMatches(true)
      const response = await getTbMatches(Number(jobId), segmentId) as TbMatchesResponse

      if (response?.success && response?.data?.matches) {
        setTbMatches(response.data.matches)
      } else {
        setTbMatches([])
      }
    } catch (error) {
      console.error('Error fetching TB matches:', error)
      setTbMatches([])
    } finally {
      setIsLoadingTbMatches(false)
    }
  }

  // Hydration fix: Set mounted state after client-side hydration
  useEffect(() => {
    setIsMounted(true)
  }, [])

  // Fetch initial data
  useEffect(() => {
    if (isMounted && jobId) {
      fetchReviewer2Results()
      fetchContextData()
    }
  }, [isMounted, jobId])

  // When results are loaded and URL specifies a segment, jump to that segment
  useEffect(() => {
    if (!initialSegmentOrder || !isMounted) {
      if (isMounted) setHasNavigatedToInitialSegment(true)
      return
    }
    if (hasNavigatedToInitialSegment) return
    if (reviewer2Results.length === 0) return

    const targetOrder = Number(initialSegmentOrder)
    if (Number.isNaN(targetOrder)) {
      setHasNavigatedToInitialSegment(true)
      return
    }

    console.log('LQAReviewer2 - Looking for segment order:', targetOrder)
    const index = reviewer2Results.findIndex(seg => seg.segment_order === targetOrder)

    if (index >= 0) {
      console.log('LQAReviewer2 - Navigating to segment:', targetOrder, 'at index:', index)
      setCurrentSegmentIndex(index)
    }
    setHasNavigatedToInitialSegment(true)
  }, [initialSegmentOrder, reviewer2Results.length, isMounted, hasNavigatedToInitialSegment])

  useEffect(() => {
    if (currentSegment) {
      console.log('LQAReviewer2 - Synchronizing UI state with currentSegment:', currentSegment.segmentId)

      // Use transformed segment data - only update if values actually changed to prevent infinite loops
      const newEditedTarget = currentSegment.editedTarget
      const newEditedRationale = currentSegment.rationale
      const newErrors = currentSegment.errors

      setEditedTarget(prev => prev !== newEditedTarget ? newEditedTarget : prev)
      setEditedRationale(prev => prev !== newEditedRationale ? newEditedRationale : prev)

      // For errors array, we need a deep comparison or stringification check
      setErrors(prev => {
        const prevStr = JSON.stringify(prev)
        const nextStr = JSON.stringify(newErrors)
        return prevStr !== nextStr ? [...newErrors] : prev
      })

      setTrackChanges(true)
    }
  }, [currentSegment]) // Depend on currentSegment so it updates when fetchSpecificSegment finishes

  // Consolidated effect for segment changes - handles both data refresh and TB matches
  useEffect(() => {
    if (reviewer2Results.length > 0 && currentSegmentIndex >= 0) {
      // If we have an initial segment to jump to, and we haven't jumped yet,
      // wait for the jump effect to handle it.
      if (initialSegmentOrder && !hasNavigatedToInitialSegment) {
        return
      }

      const currentSegmentData = reviewer2Results[currentSegmentIndex]
      if (currentSegmentData && currentSegmentData.segment_order !== undefined) {
        console.log('Refetching current segment data:', currentSegmentData.segment_order)

        // First fetch the specific segment data
        fetchSpecificSegment(currentSegmentData.segment_order)

        // Then fetch TB matches for the current segment
        if (currentSegmentData.segment_order) {
          fetchTbMatches(currentSegmentData.segment_order.toString())
        }
      }
    }
  }, [currentSegmentIndex, reviewer2Results.length, hasNavigatedToInitialSegment]) // Only depend on index and results length, not the full results array

  // Event handlers
  const handleAccept = async () => {
    if (!currentSegment?.segmentId || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      // Get the original API data to access the ID
      const currentApiData = reviewer2Results[currentSegmentIndex]
      if (!currentApiData) {
        toast.error('No data available for current segment', { id: 'segment-action' })
        return
      }

      if (!currentApiData.id || !currentApiData.segment_order) {
        toast.error('Missing required segment data (ID or segment_order)', { id: 'segment-action' })
        return
      }

      const payload: Reviewer2ActionPayload = {
        segment_id: currentApiData.segment_order,
        action: 'accept',
        reviewer2_rationale: editedRationale,
        comment: comment
      }


      const response = await submitReviewer2Action(Number(jobId), payload)
      if (response.success) {
        const segmentOrder = currentApiData.segment_order

        setReviewer2Results(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'accept' }
            : s
        ))
        const segmentId = currentSegment.segmentId

        // Mark segment as accepted and submitted
        setAcceptedSegments(prev => new Set(prev).add(segmentId))
        setSubmittedSegmentsWithComments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (comment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: comment
          }))
        }

        // Clear comment field for next segment
        setComment("")

        toast.success('Segment accepted successfully!', { id: 'segment-action' })

        const totalSegments = reviewer2Results.length > 0 ? reviewer2Results.length : MOCK_SEGMENT_DATA.length
        if (currentSegmentIndex < totalSegments - 1) {
          const nextIndex = currentSegmentIndex + 1
          const nextSeg = reviewer2Results[nextIndex]
          if (nextSeg?.segment_order) {
            fetchSpecificSegment(nextSeg.segment_order)
          }
          setCurrentSegmentIndex(nextIndex)
        }
      } else {
        toast.error(response.message || 'Failed to accept segment', { id: 'segment-action' })
      }
    } catch (error) {
      console.error('Error accepting segment:', error)
      toast.error('Error accepting segment', { id: 'segment-action' })
    } finally {
      setIsSubmittingAction(false)
    }
  }

  const handleReject = async () => {
    if (!currentSegment?.segmentId || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      // Get the original API data to access the ID
      const currentApiData = reviewer2Results[currentSegmentIndex]
      if (!currentApiData) {
        toast.error('No data available for current segment', { id: 'segment-action' })
        return
      }

      if (!currentApiData.id || !currentApiData.segment_order) {
        toast.error('Missing required segment data (ID or segment_order)', { id: 'segment-action' })
        return
      }

      const payload: Reviewer2ActionPayload = {
        segment_id: currentApiData.segment_order,
        action: 'reject',
        reviewer2_rationale: editedRationale,
        comment: comment,
        reviewer2_error_1_category: errors[0]?.category,
        reviewer2_error_1_severity: errors[0]?.severity,
        reviewer2_error_2_category: errors[1]?.category,
        reviewer2_error_2_severity: errors[1]?.severity,
        reviewer2_error_3_category: errors[2]?.category,
        reviewer2_error_3_severity: errors[2]?.severity
      }


      const response = await submitReviewer2Action(Number(jobId), payload)
      if (response.success) {
        const segmentOrder = currentApiData.segment_order

        setReviewer2Results(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'reject' }
            : s
        ))
        const segmentId = currentSegment.segmentId

        // Mark segment as rejected and submitted
        setRejectedSegments(prev => new Set(prev).add(segmentId))
        setSubmittedSegmentsWithComments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (comment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: comment
          }))
        }

        // Clear comment field for next segment
        setComment("")

        toast.success('Segment rejected successfully!', { id: 'segment-action' })

        const totalSegments = reviewer2Results.length > 0 ? reviewer2Results.length : MOCK_SEGMENT_DATA.length
        if (currentSegmentIndex < totalSegments - 1) {
          const nextIndex = currentSegmentIndex + 1
          const nextSeg = reviewer2Results[nextIndex]
          if (nextSeg?.segment_order) {
            fetchSpecificSegment(nextSeg.segment_order)
          }
          setCurrentSegmentIndex(nextIndex)
        }
      } else {
        toast.error(response.message || 'Failed to reject segment', { id: 'segment-action' })
      }
    } catch (error) {
      console.error('Error rejecting segment:', error)
      toast.error('Error rejecting segment', { id: 'segment-action' })
    } finally {
      setIsSubmittingAction(false)
    }
  }

  const handleEdit = () => {
    setIsEditMode(true)
  }

  const handleSubmit = async () => {
    if (!currentSegment?.segmentId || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      // Get the original API data to access the ID
      const currentApiData = reviewer2Results[currentSegmentIndex]
      if (!currentApiData) {
        toast.error('No data available for current segment', { id: 'segment-action' })
        return
      }

      if (!currentApiData.id || !currentApiData.segment_order) {
        toast.error('Missing required segment data (ID or segment_order)', { id: 'segment-action' })
        return
      }

      const payload: Reviewer2ActionPayload = {
        segment_id: currentApiData.segment_order,
        action: 'edit',
        reviewer2_edited_target: editedTarget,
        reviewer2_rationale: editedRationale,
        comment: comment,
        reviewer2_error_1_category: errors[0]?.category,
        reviewer2_error_1_severity: errors[0]?.severity,
        reviewer2_error_2_category: errors[1]?.category,
        reviewer2_error_2_severity: errors[1]?.severity,
        reviewer2_error_3_category: errors[2]?.category,
        reviewer2_error_3_severity: errors[2]?.severity
      }

      const response = await submitReviewer2Action(Number(jobId), payload)
      if (response.success) {
        const segmentOrder = currentApiData.segment_order

        setReviewer2Results(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'edit' }
            : s
        ))
        const segmentId = currentSegment.segmentId

        // Mark segment as edited and submitted
        setEditedSegments(prev => new Set(prev).add(segmentId))
        setSubmittedSegmentsWithComments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (comment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: comment
          }))
        }

        // Clear comment field for next segment
        setComment("")

        toast.success('Changes submitted successfully!', { id: 'segment-action' })
        setIsEditMode(false)
        setHasChanges(false)

        const totalSegments = reviewer2Results.length > 0 ? reviewer2Results.length : MOCK_SEGMENT_DATA.length
        if (currentSegmentIndex < totalSegments - 1) {
          const nextIndex = currentSegmentIndex + 1
          const nextSeg = reviewer2Results[nextIndex]
          if (nextSeg?.segment_order) {
            fetchSpecificSegment(nextSeg.segment_order)
          }
          setCurrentSegmentIndex(nextIndex)
        }
      } else {
        toast.error(response.message || 'Failed to submit changes', { id: 'segment-action' })
      }
    } catch (error) {
      console.error('Error submitting changes:', error)
      toast.error('Error submitting changes', { id: 'segment-action' })
    } finally {
      setIsSubmittingAction(false)
    }
  }

  const handleCancel = () => {
    setIsEditMode(false)
    setHasChanges(false)
    if (currentSegment) {
      setEditedTarget(currentSegment.editedTarget)
      setEditedRationale(currentSegment.rationale)
      setErrors([...currentSegment.errors])
    }
  }

  const handleCommentAdded = (newComment: string) => {
    setComment(newComment)

    // Save comment for current segment only if it's not in readonly state
    if (currentSegment) {
      const segmentId = currentSegment.segmentId
      const isReadonly = submittedSegmentsWithComments.has(segmentId) ||
        acceptedSegments.has(segmentId) ||
        rejectedSegments.has(segmentId) ||
        editedSegments.has(segmentId)

      if (!isReadonly) {
        setSegmentComments(prev => ({
          ...prev,
          [segmentId]: newComment
        }))
      }
    }
  }

  const resetCommentForNextSegment = () => {
    // Mark current segment as submitted with comment if comment exists
    if (currentSegment && comment.trim()) {
      setSubmittedSegmentsWithComments(prev => new Set(prev).add(currentSegment.segmentId))
    }
    // Comment field will be reset automatically when navigating to next segment
    // due to the useEffect that handles segment changes
  }

  const handleUndoComment = () => {
    // Remove from submitted segments to allow editing
    if (currentSegment) {
      setSubmittedSegmentsWithComments(prev => {
        const newSet = new Set(prev)
        newSet.delete(currentSegment.segmentId)
        return newSet
      })
    }
  }

  // Check if any segment is pending (for linguist role)
  const hasPendingSegments = reviewer2Results.some(segment =>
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
      const result = await submitReviewer2Stage(parseInt(jobId))
      if (result.success) {
        toast.success('Reviewer 2 stage submitted successfully')
        setSubmitModalOpen(false)

        // Reload parent window if opened from job detail page
        if (window.opener && !window.opener.closed) {
          window.opener.location.reload()
        }

        // Close the editor tab instead of redirecting
        window.close()
      } else {
        toast.error(result.message || 'Failed to submit reviewer 2 stage')
      }
    } catch (error: any) {
      console.error('Error submitting reviewer 2 stage:', error)
      toast.error(error?.message || 'Failed to submit reviewer 2 stage')
    } finally {
      setIsSubmittingStage(false)
    }
  }

  const handleUndo = () => {
    if (currentSegment) {
      const segmentId = currentSegment.segmentId
      const segmentOrder = parseInt(segmentId)

      setReviewer2Results(prev => prev.map(s =>
        s.segment_order === segmentOrder
          ? { ...s, action: '' }
          : s
      ))

      // Remove from all action sets
      setAcceptedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentId)
        return newSet
      })
      setRejectedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentId)
        return newSet
      })
      setEditedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentId)
        return newSet
      })

      // Remove from submitted segments to make comment editable again
      setSubmittedSegmentsWithComments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentId)
        return newSet
      })

      // Restore the saved comment or use the API comment as starting point
      const savedComment = segmentComments[segmentId] || currentSegment.comment || ""
      setComment(savedComment)

      // Show toast notification
      toast.success('Action undone', {
        id: 'segment-action',
        description: 'All actions have been reset for this segment.',
        duration: 2000,
      })
    }
  }

  const handleSegmentSelect = (segmentId: string) => {
    if (reviewer2Results.length > 0) {
      const segmentIndex = reviewer2Results.findIndex(seg =>
        seg.segment_order?.toString() === segmentId
      )
      if (segmentIndex !== -1) {
        setCurrentSegmentIndex(segmentIndex)
      }
    } else {
      const segmentIndex = MOCK_SEGMENT_DATA.findIndex(seg =>
        seg.segmentId === segmentId
      )
      if (segmentIndex !== -1) {
        setCurrentSegmentIndex(segmentIndex)
      }
    }
  }

  const handleAddError = () => {
    if (errors.length < 3) {
      const newError = { category: "Accuracy - Mistranslation", severity: "Minor" }
      setErrors([...errors, newError])
      setHasChanges(true)
    }
  }

  const handleRemoveError = (index: number) => {
    setErrors(errors.filter((_, i) => i !== index))
    setHasChanges(true)
  }

  const handleUpdateError = (index: number, field: 'category' | 'severity', value: string) => {
    const newErrors = [...errors]
    newErrors[index] = { ...newErrors[index], [field]: value }
    setErrors(newErrors)
    setHasChanges(true)
  }

  // Keyboard shortcuts
  useEffect(() => {
    if (!isMounted) return

    const totalSegments = reviewer2Results.length > 0 ? reviewer2Results.length : MOCK_SEGMENT_DATA.length
    const handleKeyDown = getKeyboardShortcuts(
      currentSegmentIndex,
      totalSegments,
      isEditMode,
      hasChanges,
      {
        onPrevious: () => setCurrentSegmentIndex(prev => Math.max(0, prev - 1)),
        onNext: () => setCurrentSegmentIndex(prev => Math.min(totalSegments - 1, prev + 1)),
        onAccept: handleAccept,
        onReject: handleReject,
        onEdit: handleEdit,
        onCancel: handleCancel,
        onSubmit: handleSubmit
      }
    )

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

  // Show loading state while fetching reviewer 2 results
  if (isLoading) {
    return (
      <div className="h-screen w-screen bg-gray-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-green-600"></div>
          <div className="flex items-center gap-2">
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-[#00ab7d]"></div>
            <span className="text-gray-600">Loading reviewer 2 results...</span>
          </div>
        </div>
      </div>
    )
  }

  if (!currentSegment) {
    return (
      <div className="flex items-center justify-center h-screen">
        <div className="flex items-center gap-2">
          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-[#00ab7d]"></div>
          <span className="text-gray-600">Initializing reviewer 2...</span>
        </div>
      </div>
    )
  }

  return (
    <TooltipProvider>
      <div className="h-screen w-screen bg-gray-50 flex overflow-hidden">
        {/* Side Drawers */}
        <FullContextDrawer
          isOpen={showContextDrawer}
          onClose={() => setShowContextDrawer(false)}
          filteredData={filteredContextData}
          sourceFilter={sourceFilter}
          targetFilter={targetFilter}
          onSourceFilterChange={setSourceFilter}
          onTargetFilterChange={setTargetFilter}
          onSegmentSelect={handleSegmentSelect}
          currentSegmentId={currentSegment.segmentId}
          isLoading={isLoadingContext}
          isLoadingMore={isLoadingMoreContext}
          hasMore={hasMoreContext}
          error={contextError}
          onRetry={() => fetchContextData(1, false)}
          onLoadMore={loadMoreContext}
        />

        <TbMatchesDrawer
          isOpen={showTbMatchesDrawer}
          onClose={() => setShowTbMatchesDrawer(false)}
          tbMatches={tbMatches.length > 0 ? tbMatches : MOCK_TB_MATCHES}
          isLoading={isLoadingTbMatches}
          error={null}
          onRetry={() => currentSegment && fetchTbMatches(currentSegment.segmentId)}
        />

        {/* Main Content */}
        <div className="flex-1 flex flex-col transition-all duration-300 ease-in-out">
          <Header
            fileName={fileName}
            currentSegment={currentSegment}
            currentSegmentIndex={currentSegmentIndex}
            totalSegments={reviewer2Results.length > 0 ? reviewer2Results.length : MOCK_SEGMENT_DATA.length}
            onSubmitStage={handleSubmitStage}
            isSubmitting={isSubmittingStage}
            isSubmitDisabled={isSubmitDisabled}
            onPrevious={() => {
              const prevIndex = Math.max(0, currentSegmentIndex - 1)
              setCurrentSegmentIndex(prevIndex)
            }}
            onNext={() => {
              const total = reviewer2Results.length > 0 ? reviewer2Results.length : MOCK_SEGMENT_DATA.length
              const nextIndex = Math.min(total - 1, currentSegmentIndex + 1)
              setCurrentSegmentIndex(nextIndex)
            }}
            onClose={() => window.close()}
          />

          <div className="flex-1 p-2 overflow-hidden">
            <div className="max-w-full mx-auto h-full flex flex-col space-y-3 px-2">
              <DrawerToggle
                showContextDrawer={showContextDrawer}
                showTbMatchesDrawer={showTbMatchesDrawer}
                onToggleContext={() => setShowContextDrawer(!showContextDrawer)}
                onToggleTbMatches={() => setShowTbMatchesDrawer(!showTbMatchesDrawer)}
              />

              <div className="flex-1 overflow-y-auto space-y-3">
                <div className="grid grid-cols-4 gap-3">
                  {/* Left Column - Source, Target, Edit Section */}
                  <div className="col-span-3 space-y-3">
                    <SegmentContent currentSegment={currentSegment} />
                    <EditSection
                      currentSegment={currentSegment}
                      editedTarget={editedTarget}
                      editedRationale={editedRationale}
                      trackChanges={trackChanges}
                      isEditMode={isEditMode}
                      onEditedTargetChange={(value) => {
                        setEditedTarget(value)
                        setHasChanges(true)
                      }}
                      onEditedRationaleChange={(value) => {
                        setEditedRationale(value)
                        setHasChanges(true)
                      }}
                      onTrackChangesToggle={() => setTrackChanges(!trackChanges)}
                    />

                    {/* Comment Section */}
                    <CommentSection
                      segmentId={currentSegment.segmentId}
                      currentSegment={currentSegment}
                      userRole="reviewer2"
                      onCommentAdded={handleCommentAdded}
                      isCommentReadonly={
                        submittedSegmentsWithComments.has(currentSegment.segmentId) ||
                        acceptedSegments.has(currentSegment.segmentId) ||
                        rejectedSegments.has(currentSegment.segmentId) ||
                        editedSegments.has(currentSegment.segmentId)
                      }
                      onUndoComment={handleUndo}
                      currentComment={comment}
                    />
                  </div>

                  {/* Right Column - Errors Section */}
                  <div className="col-span-1">
                    <ErrorsSection
                      errors={errors}
                      isEditMode={isEditMode}
                      onAddError={handleAddError}
                      onRemoveError={handleRemoveError}
                      onUpdateError={handleUpdateError}
                    />
                  </div>
                </div>
              </div>

              <ActionButtons
                jobId={jobId}
                currentResult={undefined}
                onAccept={handleAccept}
                onReject={handleReject}
                onEdit={handleEdit}
                onCancel={handleCancel}
                onSubmit={handleSubmit}
                onUndo={handleUndo}
                isEditMode={isEditMode}
                hasChanges={hasChanges}
                saveDisabledExtra={isEditMode && errors.some(e => !e.category || !e.severity)}
                useCallbacksOnly={true}
                acceptLabel="Agree"
                rejectLabel="Disagree"
                editLabel="Edit"
                rejectDisabled={!comment.trim()}
                isAccepted={acceptedSegments.has(currentSegment?.segmentId || '')}
                isRejected={rejectedSegments.has(currentSegment?.segmentId || '')}
                isEdited={editedSegments.has(currentSegment?.segmentId || '')}
              />
            </div>
          </div>
        </div>

        {/* Dialogs */}
        <ContextDialog
          isOpen={showContextDialog}
          onClose={() => setShowContextDialog(false)}
          contextData={filteredContextData}
          currentSegmentId={currentSegment.segmentId}
        />

        <TbMatchesDialog
          isOpen={showTbMatchesDialog}
          onClose={() => setShowTbMatchesDialog(false)}
          tbMatches={tbMatches.length > 0 ? tbMatches.map(match => ({
            src: match.source,
            trg: match.target,
            score: match.score || 0.95
          })) : MOCK_TB_MATCHES.map(match => ({
            src: match.source,
            trg: match.target,
            score: 0.95
          }))}
        />

        <SubmitStageConfirmationModal
          isOpen={submitModalOpen}
          onClose={() => setSubmitModalOpen(false)}
          onConfirm={handleSubmitStageConfirm}
          stageName="Reviewer 2"
          isSubmitting={isSubmittingStage}
        />
      </div>
    </TooltipProvider>
  )
} 