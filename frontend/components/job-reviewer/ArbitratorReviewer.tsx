"use client"

import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { useRouter } from 'next/navigation'
import { toast } from '@/lib/toast'
import { apiRequest } from '@/services/api'

// Import components
import { Header } from './components/Header'
import { DrawerToggle } from './components/DrawerToggle'
import { FullContextDrawer } from './components/FullContextDrawer'
import { TbMatchesDrawer } from './components/TbMatchesDrawer'
import { SegmentContent } from './components/SegmentContent'
import { EditSection } from './components/EditSection'
import { ErrorsSection } from './components/ErrorsSection'
import { ActionButtons } from './components/ActionButtons'
import { ArbitratorCommentSection } from './components/ArbitratorCommentSection'
import { ContextDialog, TbMatchesDialog } from './components/Dialogs'
import { SubmitStageConfirmationModal } from './components/SubmitStageConfirmationModal'
import { useAppSelector } from '@/store/hooks'

// Import types and utilities
import { JobReviewerProps, Segment, ContextData } from './types'
import { MOCK_SEGMENT_DATA, MOCK_CORPUS_DATA, MOCK_TB_MATCHES } from './constants'
import { filterContextData, getKeyboardShortcuts } from './utils'

// Import API functions
import {
  getArbitratorResults,
  getFileData,
  submitArbitratorStage,
  getJobProjectInfo,
  getTbMatches,
  submitArbitratorAction,
  ArbitratorResult,
  ArbitratorResultsResponse,
  FileDataResponse,
  TbMatch,
  ArbitratorActionPayload,
  filterFileData
} from '@/services/jobService'

export function ArbitratorReviewer({ jobId, jobName, fileName, initialSegmentOrder }: JobReviewerProps & { initialSegmentOrder?: string }) {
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
  const [arbitratorComment, setArbitratorComment] = useState("")

  // Comment persistence per segment
  const [segmentComments, setSegmentComments] = useState<{ [key: string]: string }>({})
  // Track which segments have submitted actions (for readonly state)
  const [submittedSegments, setSubmittedSegments] = useState<Set<string>>(new Set())

  // API data state
  const [arbitratorResults, setArbitratorResults] = useState<ArbitratorResult[]>([])
  const [contextData, setContextData] = useState<ContextData[]>([])
  const [tbMatches, setTbMatches] = useState<TbMatch[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isLoadingContext, setIsLoadingContext] = useState(false)
  const [contextError, setContextError] = useState<string | null>(null)
  const [hasMoreContext, setHasMoreContext] = useState(true)
  const [contextPage, setContextPage] = useState(1)
  const [isLoadingMoreContext, setIsLoadingMoreContext] = useState(false)
  const [isLoadingTbMatches, setIsLoadingTbMatches] = useState(false)
  const [isMounted, setIsMounted] = useState(false)

  // Submit stage state
  const [isSubmittingStage, setIsSubmittingStage] = useState(false)
  const [submitModalOpen, setSubmitModalOpen] = useState(false)

  // Arbitrator action tracking
  const [acceptedSegments, setAcceptedSegments] = useState<Set<number>>(new Set())
  const [rejectedSegments, setRejectedSegments] = useState<Set<number>>(new Set())
  const [editedSegments, setEditedSegments] = useState<Set<number>>(new Set())
  const [isSubmittingAction, setIsSubmittingAction] = useState(false)

  const transformToSegment = useCallback((apiData: ArbitratorResult): Segment | null => {
    if (!apiData) return null

    const errorsList: Array<{ category: string; severity: string }> = []
    if (apiData.error_1_category && apiData.error_1_severity) {
      errorsList.push({ category: apiData.error_1_category, severity: apiData.error_1_severity })
    }
    if (apiData.error_2_category && apiData.error_2_severity) {
      errorsList.push({ category: apiData.error_2_category, severity: apiData.error_2_severity })
    }
    if (apiData.error_3_category && apiData.error_3_severity) {
      errorsList.push({ category: apiData.error_3_category, severity: apiData.error_3_severity })
    }

    return {
      segmentId: apiData.segment_order?.toString() || apiData.id?.toString() || '',
      source: apiData.source_text || '',
      target: apiData.target_text || '',
      editedTarget: apiData.edited_target || apiData.target_text || '',
      rationale: apiData.rationale || '',
      comment: apiData.comment || '',
      translator_comments: apiData.translator_comment || '',
      reviewer2_comments: apiData.reviewer2_comment || '',
      action: apiData.action || '',
      errors: errorsList,
      tb_matches: []
    }
  }, [])

  const currentSegment = useMemo(() => {
    return transformToSegment(arbitratorResults[currentSegmentIndex]) || MOCK_SEGMENT_DATA[currentSegmentIndex]
  }, [arbitratorResults, currentSegmentIndex, transformToSegment])

  const isUsingMockData = false // Always use real API data

  // Action button state
  const currentSegmentId = currentSegment?.segmentId ? parseInt(currentSegment.segmentId) : -1
  const isAccepted = acceptedSegments.has(currentSegmentId)
  const isRejected = rejectedSegments.has(currentSegmentId)
  const isEdited = editedSegments.has(currentSegmentId)


  // Use server-side filtering, so no client-side filtering needed
  const filteredContextData: ContextData[] = contextData || []

  // Fetch arbitrator results
  const fetchArbitratorResults = async () => {
    if (!jobId) return

    setIsLoading(true)
    try {
      console.log('Fetching arbitrator results for job:', jobId)
      const response = await getArbitratorResults(Number(jobId), { page: 1, page_size: 1000 })
      console.log('Raw arbitrator API response:', response)

      if (response.success && response.data.results) {
        console.log('Arbitrator results count:', response.data.results.length)
        console.log('First result sample:', response.data.results[0])
        setArbitratorResults(response.data.results)
        console.log('Arbitrator results loaded:', response.data.results)
      } else {
        console.warn('No arbitrator results found in response:', response)
        console.error('Failed to fetch arbitrator results:', response.message)
        toast.error('Failed to load arbitrator data')
      }
    } catch (error) {
      console.error('Error fetching arbitrator results:', error)
      toast.error('Error loading arbitrator data')
    } finally {
      setIsLoading(false)
    }
  }

  // Fetch full context data with pagination + source_search + target_search
  const fetchContextData = async (page: number = 1, append: boolean = false) => {
    if (!jobId) return

    try {
      if (append) {
        setIsLoadingMoreContext(true)
      } else {
        setIsLoadingContext(true)
        setContextError(null)
        setContextPage(1)
        if (page === 1) {
          setContextData([])
        }
      }

      const response = await getFileDataWithParams(Number(jobId), {
        page,
        page_size: FILE_DATA_PAGE_SIZE,
        source_search: sourceFilter?.trim() || undefined,
        target_search: targetFilter?.trim() || undefined
      })

      if (response?.success && response?.data?.file_data) {
        const incoming = response.data.file_data as any[]
        const pagination = (response.data as any)?.pagination
        const toItems: ContextData[] = incoming.map((segment: any, index: number) => {
          const sourceText = segment.source || segment.source_text || segment.sourceText || ''
          const targetText = segment.target || segment.target_text || segment.targetText || ''
          const segmentId = segment.segment_order?.toString() || segment.id?.toString() || `${page}-${index}`
          return { id: segmentId, source: sourceText, target: targetText }
        })

        if (append) {
          setContextData(prev => {
            const existingIds = new Set(prev.map(r => r.id))
            const unique = toItems.filter(r => !existingIds.has(r.id))
            return [...prev, ...unique]
          })
        } else {
          setContextData(toItems)
        }

        const hasMore = pagination?.has_next ?? incoming.length === FILE_DATA_PAGE_SIZE
        setHasMoreContext(hasMore)
        setContextPage(page)
        if (!hasMore) setIsLoadingMoreContext(false)
      } else {
        setContextError('Failed to load full context data')
        setHasMoreContext(false)
      }
    } catch (error: any) {
      console.error('Error fetching file data:', error)
      setContextError(error?.message || 'Error fetching full context data')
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

  // Fetch TB matches for current segment
  const fetchTbMatches = async () => {
    if (!jobId || !currentSegment?.segmentId) return

    try {
      setIsLoadingTbMatches(true)
      console.log('Fetching TB matches for segment:', currentSegment.segmentId)
      const response = await getTbMatches(Number(jobId), currentSegment.segmentId)
      if (response.success && response.data.matches) {
        setTbMatches(response.data.matches)
        console.log('TB matches loaded:', response.data.matches)
      }
    } catch (error) {
      console.error('Error fetching TB matches:', error)
      setTbMatches([])
    } finally {
      setIsLoadingTbMatches(false)
    }
  }

  // Initialize component
  useEffect(() => {
    setIsMounted(true)
  }, [])

  // Fetch data on mount
  useEffect(() => {
    if (isMounted && jobId) {
      fetchArbitratorResults()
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
    if (arbitratorResults.length === 0) return

    const targetOrder = Number(initialSegmentOrder)
    if (Number.isNaN(targetOrder)) {
      setHasNavigatedToInitialSegment(true)
      return
    }

    console.log('ArbitratorReviewer - Looking for segment order:', targetOrder)
    const index = arbitratorResults.findIndex(seg => seg.segment_order === targetOrder)

    if (index >= 0) {
      console.log('ArbitratorReviewer - Navigating to segment:', targetOrder, 'at index:', index)
      setCurrentSegmentIndex(index)
    }
    setHasNavigatedToInitialSegment(true)
  }, [initialSegmentOrder, arbitratorResults.length, isMounted, hasNavigatedToInitialSegment])

  // Effect for segment changes - fetches TB matches when segment changes
  useEffect(() => {
    if (arbitratorResults.length > 0 && currentSegmentIndex >= 0) {
      // If we have an initial segment to jump to, and we haven't jumped yet,
      // wait for the jump effect to handle it.
      if (initialSegmentOrder && !hasNavigatedToInitialSegment) {
        return
      }

      const currentSegmentData = arbitratorResults[currentSegmentIndex]
      if (currentSegmentData && currentSegmentData.segment_order !== undefined) {
        // Fetch TB matches for the current segment
        fetchTbMatches()
      }
    }
  }, [currentSegmentIndex, arbitratorResults.length, hasNavigatedToInitialSegment]) // Only depend on index and results length, not the full results array

  useEffect(() => {
    if (currentSegment) {
      console.log('ArbitratorReviewer - Synchronizing UI state with currentSegment:', currentSegment.segmentId)

      const newEditedTarget = currentSegment.editedTarget
      const newEditedRationale = currentSegment.rationale
      const newErrors = currentSegment.errors

      setEditedTarget(prev => prev !== newEditedTarget ? newEditedTarget : prev)
      setEditedRationale(prev => prev !== newEditedRationale ? newEditedRationale : prev)

      setErrors(prev => {
        const prevStr = JSON.stringify(prev)
        const nextStr = JSON.stringify(newErrors)
        return prevStr !== nextStr ? [...newErrors] : prev
      })

      setTrackChanges(true)

      const segmentId = currentSegment.segmentId

      // If segment has submitted action, use comment from API (readonly)
      if (submittedSegments.has(segmentId)) {
        // Use comment from API data if available
        const apiComment = currentSegment.comment || ""
        setArbitratorComment(prev => prev !== apiComment ? apiComment : prev)
      } else {
        // For non-submitted segments, use saved comment or empty
        const savedComment = segmentComments[segmentId] || ""
        setArbitratorComment(prev => prev !== savedComment ? savedComment : prev)
      }
    }
  }, [currentSegment, submittedSegments]) // Depend on currentSegment so it updates when segment data changes

  // Update action states based on API data
  useEffect(() => {
    if (arbitratorResults.length > 0) {
      const accepted = new Set<number>()
      const rejected = new Set<number>()
      const edited = new Set<number>()
      const submitted = new Set<string>()
      const newComments: { [key: string]: string } = {}

      arbitratorResults.forEach((result) => {
        const segmentId = result.segment_order?.toString() || result.id?.toString() || ''
        const segmentOrder = result.segment_order || 0

        if (result.action) {
          submitted.add(segmentId)

          switch (result.action.toLowerCase()) {
            case 'accept':
            case 'accept_translator':
            case 'accept_reviewer':
              accepted.add(segmentOrder)
              break
            case 'reject':
            case 'reject_error':
              rejected.add(segmentOrder)
              break
            case 'edit':
              edited.add(segmentOrder)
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
      setSubmittedSegments(submitted)

      if (Object.keys(newComments).length > 0) {
        setSegmentComments(prev => {
          const combined = { ...prev, ...newComments }
          return JSON.stringify(prev) !== JSON.stringify(combined) ? combined : prev
        })
      }
    }
  }, [arbitratorResults])

  // Handle filter changes with debounce (refetch with source_search/target_search)
  useEffect(() => {
    const handler = setTimeout(() => {
      if (jobId) {
        fetchContextData(1, false)
      }
    }, 2000) // 2 second debounce
    return () => clearTimeout(handler)
  }, [sourceFilter, targetFilter, jobId])

  // Event handlers
  const handleAcceptTranslator = async () => {
    if (!currentSegment || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      const payload: ArbitratorActionPayload = {
        segment_id: currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0,
        action: 'accept',
        comments: arbitratorComment || undefined
      }

      const response = await submitArbitratorAction(Number(jobId), payload)

      if (response.success) {
        const segmentId = currentSegment.segmentId
        const segmentOrder = currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0

        setArbitratorResults(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'accept' }
            : s
        ))
        // Mark segment as accepted and submitted
        setAcceptedSegments(prev => new Set(prev).add(segmentOrder))
        setSubmittedSegments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (arbitratorComment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: arbitratorComment
          }))
        }

        // Clear comment field for next segment
        setArbitratorComment("")

        toast.success('Translator version accepted!', { id: 'segment-action' })
        if (currentSegmentIndex < arbitratorResults.length - 1) {
          setCurrentSegmentIndex(prev => prev + 1)
        }
      } else {
        toast.error('Failed to accept translator version', {
          id: 'segment-action',
          description: response.message || 'An error occurred while accepting the translator version.'
        })
      }
    } catch (error: any) {
      toast.error('Failed to accept translator version', {
        id: 'segment-action',
        description: error.message || 'An unexpected error occurred.'
      })
    } finally {
      setIsSubmittingAction(false)
    }
  }

  const handleAcceptReviewer = async () => {
    if (!currentSegment || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      const payload: ArbitratorActionPayload = {
        segment_id: currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0,
        action: 'accept',
        comments: arbitratorComment || undefined
      }

      const response = await submitArbitratorAction(Number(jobId), payload)

      if (response.success) {
        const segmentId = currentSegment.segmentId
        const segmentOrder = currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0

        setArbitratorResults(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'accept' }
            : s
        ))
        // Mark segment as accepted and submitted
        setAcceptedSegments(prev => new Set(prev).add(segmentOrder))
        setSubmittedSegments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (arbitratorComment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: arbitratorComment
          }))
        }

        // Clear comment field for next segment
        setArbitratorComment("")

        toast.success('Reviewer version accepted!', { id: 'segment-action' })
        if (currentSegmentIndex < arbitratorResults.length - 1) {
          setCurrentSegmentIndex(prev => prev + 1)
        }
      } else {
        toast.error('Failed to accept reviewer version', {
          id: 'segment-action',
          description: response.message || 'An error occurred while accepting the reviewer version.'
        })
      }
    } catch (error: any) {
      toast.error('Failed to accept reviewer version', {
        id: 'segment-action',
        description: error.message || 'An unexpected error occurred.'
      })
    } finally {
      setIsSubmittingAction(false)
    }
  }

  const handleRejectError = async () => {
    if (!currentSegment || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      const payload: ArbitratorActionPayload = {
        segment_id: currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0,
        action: 'reject',
        comments: arbitratorComment || undefined,
        arbitrator_error_1_category: errors[0]?.category,
        arbitrator_error_1_severity: errors[0]?.severity,
        arbitrator_error_2_category: errors[1]?.category,
        arbitrator_error_2_severity: errors[1]?.severity,
        arbitrator_error_3_category: errors[2]?.category,
        arbitrator_error_3_severity: errors[2]?.severity
      }

      const response = await submitArbitratorAction(Number(jobId), payload)

      if (response.success) {
        const segmentId = currentSegment.segmentId
        const segmentOrder = currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0

        setArbitratorResults(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'reject' }
            : s
        ))
        // Mark segment as rejected and submitted
        setRejectedSegments(prev => new Set(prev).add(segmentOrder))
        setSubmittedSegments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (arbitratorComment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: arbitratorComment
          }))
        }

        // Clear comment field for next segment
        setArbitratorComment("")

        toast.success('Error rejected!', { id: 'segment-action' })
        if (currentSegmentIndex < arbitratorResults.length - 1) {
          setCurrentSegmentIndex(prev => prev + 1)
        }
      } else {
        toast.error('Failed to reject error', {
          id: 'segment-action',
          description: response.message || 'An error occurred while rejecting the error.'
        })
      }
    } catch (error: any) {
      toast.error('Failed to reject error', {
        id: 'segment-action',
        description: error.message || 'An unexpected error occurred.'
      })
    } finally {
      setIsSubmittingAction(false)
    }
  }

  const handleEdit = () => {
    setIsEditMode(true)
  }

  const handleSubmit = async () => {
    if (!currentSegment || isSubmittingAction) return

    setIsSubmittingAction(true)
    try {
      const payload: ArbitratorActionPayload = {
        segment_id: currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0,
        action: 'edit',
        arbitrator_edited_target: editedTarget,
        arbitrator_rationale: editedRationale,
        comments: arbitratorComment || undefined,
        arbitrator_error_1_category: errors[0]?.category,
        arbitrator_error_1_severity: errors[0]?.severity,
        arbitrator_error_2_category: errors[1]?.category,
        arbitrator_error_2_severity: errors[1]?.severity,
        arbitrator_error_3_category: errors[2]?.category,
        arbitrator_error_3_severity: errors[2]?.severity
      }

      const response = await submitArbitratorAction(Number(jobId), payload)

      if (response.success) {
        const segmentId = currentSegment.segmentId
        const segmentOrder = currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0

        setArbitratorResults(prev => prev.map(s =>
          s.segment_order === segmentOrder
            ? { ...s, action: 'edit' }
            : s
        ))
        // Mark segment as edited and submitted
        setEditedSegments(prev => new Set(prev).add(segmentOrder))
        setSubmittedSegments(prev => new Set(prev).add(segmentId))

        // Save current comment to segment comments
        if (arbitratorComment.trim()) {
          setSegmentComments(prev => ({
            ...prev,
            [segmentId]: arbitratorComment
          }))
        }

        // Clear comment field for next segment
        setArbitratorComment("")

        toast.success('Changes submitted successfully!', { id: 'segment-action' })
        setIsEditMode(false)
        setHasChanges(false)
        if (currentSegmentIndex < arbitratorResults.length - 1) {
          setCurrentSegmentIndex(prev => prev + 1)
        }
      } else {
        toast.error('Failed to submit changes', {
          id: 'segment-action',
          description: response.message || 'An error occurred while submitting your changes.'
        })
      }
    } catch (error: any) {
      toast.error('Failed to submit changes', {
        id: 'segment-action',
        description: error.message || 'An unexpected error occurred.'
      })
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

  // Check if any segment is pending (for linguist role)
  const hasPendingSegments = arbitratorResults.some(segment =>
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
      const result = await submitArbitratorStage(parseInt(jobId))
      if (result.success) {
        toast.success('Arbitrator stage submitted successfully')
        setSubmitModalOpen(false)

        // Reload parent window if opened from job detail page
        if (window.opener && !window.opener.closed) {
          window.opener.location.reload()
        }

        // Close the editor tab instead of redirecting
        window.close()
      } else {
        toast.error(result.message || 'Failed to submit arbitrator stage')
      }
    } catch (error: any) {
      console.error('Error submitting arbitrator stage:', error)
      toast.error(error?.message || 'Failed to submit arbitrator stage')
    } finally {
      setIsSubmittingStage(false)
    }
  }

  const handleUndo = () => {
    if (currentSegment) {
      const segmentOrder = currentSegment.segmentId ? parseInt(currentSegment.segmentId) : 0

      setArbitratorResults(prev => prev.map(s =>
        s.segment_order === segmentOrder
          ? { ...s, action: '' }
          : s
      ))
      // Remove segment from all action sets
      setAcceptedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentOrder)
        return newSet
      })
      setRejectedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentOrder)
        return newSet
      })
      setEditedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(segmentOrder)
        return newSet
      })

      // Remove from submitted segments to make comment editable again
      setSubmittedSegments(prev => {
        const newSet = new Set(prev)
        newSet.delete(currentSegment.segmentId)
        return newSet
      })

      // Restore the saved comment or use the API comment as starting point
      const savedComment = segmentComments[currentSegment.segmentId] || currentSegment.comment || ""
      setArbitratorComment(savedComment)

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

  const handleSegmentSelect = (segmentId: string) => {
    const segmentIndex = arbitratorResults.findIndex(seg => seg.segment_order?.toString() === segmentId)
    if (segmentIndex !== -1) {
      setCurrentSegmentIndex(segmentIndex)
    }
  }

  const handleAddError = (error: { category: string; severity: string }) => {
    setErrors(prev => [...prev, error])
  }

  const handleRemoveError = (index: number) => {
    setErrors(prev => prev.filter((_, i) => i !== index))
  }

  const handleUpdateError = (index: number, error: { category: string; severity: string }) => {
    setErrors(prev => prev.map((e, i) => (i === index ? error : e)))
  }

  // Keyboard shortcuts
  useEffect(() => {
    const totalSegments = arbitratorResults.length > 0 ? arbitratorResults.length : MOCK_SEGMENT_DATA.length
    const handleKeyDown = getKeyboardShortcuts(
      currentSegmentIndex,
      totalSegments,
      isEditMode,
      hasChanges,
      {
        onPrevious: () => setCurrentSegmentIndex(prev => Math.max(0, prev - 1)),
        onNext: () => setCurrentSegmentIndex(prev => Math.min(totalSegments - 1, prev + 1)),
        onAccept: handleAcceptTranslator,
        onReject: handleAcceptReviewer,
        onEdit: handleEdit,
        onCancel: handleCancel,
        onSubmit: handleSubmit
      }
    )

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [currentSegmentIndex, isEditMode, hasChanges, arbitratorResults.length])

  return (
    <TooltipProvider>
      <div className="flex h-screen w-full">
        <div className="flex flex-col w-full">
          <Header
            fileName={fileName}
            currentSegment={currentSegment}
            currentSegmentIndex={currentSegmentIndex}
            totalSegments={arbitratorResults.length > 0 ? arbitratorResults.length : MOCK_SEGMENT_DATA.length}
            onSubmitStage={handleSubmitStage}
            isSubmitting={isSubmittingStage}
            isSubmitDisabled={isSubmitDisabled}
            onPrevious={() => {
              const newIndex = Math.max(0, currentSegmentIndex - 1)
              setCurrentSegmentIndex(newIndex)
            }}
            onNext={() => {
              const totalSegments = arbitratorResults.length > 0 ? arbitratorResults.length : MOCK_SEGMENT_DATA.length
              const newIndex = Math.min(totalSegments - 1, currentSegmentIndex + 1)
              setCurrentSegmentIndex(newIndex)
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
                {/* Show "No Segments Available" when no segments from API */}
                {!isLoading && arbitratorResults.length === 0 && !isUsingMockData ? (
                  <div className="flex items-center justify-center h-full">
                    <div className="text-center">
                      <div className="text-gray-500 text-lg mb-2">No Segments Available</div>
                      <div className="text-gray-400 text-sm">
                        No segments were returned from the arbitrator API for this job.
                      </div>
                      <button
                        onClick={fetchArbitratorResults}
                        className="mt-4 bg-blue-500 text-white px-4 py-2 rounded text-sm hover:bg-blue-600"
                      >
                        Retry
                      </button>
                    </div>
                  </div>
                ) : (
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

                      {/* Arbitrator Comment Section */}
                      <ArbitratorCommentSection
                        segmentId={currentSegment.segmentId}
                        currentSegment={currentSegment}
                        currentComment={arbitratorComment}
                        onCommentChange={(comment) => {
                          setArbitratorComment(comment)
                          // Save comment for current segment only if it's not in readonly state
                          if (currentSegment && !submittedSegments.has(currentSegment.segmentId)) {
                            setSegmentComments(prev => ({
                              ...prev,
                              [currentSegment.segmentId]: comment
                            }))
                          }
                        }}
                        isReadonly={submittedSegments.has(currentSegment.segmentId)}
                        onUndo={handleUndo}
                      />
                    </div>

                    {/* Right Column - Errors Section */}
                    <div className="col-span-1">
                      <ErrorsSection
                        errors={errors}
                        isEditMode={isEditMode}
                        onAddError={() => handleAddError({ category: "Accuracy - Mistranslation", severity: "Minor" })}
                        onRemoveError={handleRemoveError}
                        onUpdateError={(index, field, value) => {
                          const updated = [...errors]
                          updated[index] = { ...updated[index], [field]: value }
                          setErrors(updated)
                        }}
                      />
                    </div>
                  </div>
                )}
              </div>

              {/* Only show action buttons when segments are available */}
              {(!isLoading && arbitratorResults.length > 0) || isUsingMockData ? (
                <ActionButtons
                  jobId={jobId}
                  currentResult={undefined}
                  onAccept={handleAcceptTranslator}
                  onReject={handleRejectError}
                  onEdit={handleEdit}
                  onCancel={handleCancel}
                  onSubmit={handleSubmit}
                  onUndo={handleUndo}
                  isEditMode={isEditMode}
                  hasChanges={hasChanges}
                  saveDisabledExtra={isEditMode && errors.some(e => !e.category || !e.severity)}
                  isSaving={isSubmittingAction}
                  useCallbacksOnly={true}
                  rejectLabel="Reject Error"
                  acceptReviewerLabel="Accept Reviewer"
                  onAcceptReviewer={handleAcceptReviewer}
                  isAccepted={isAccepted}
                  isRejected={isRejected}
                  isEdited={isEdited}
                />
              ) : null}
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
          tbMatches={tbMatches.map(m => ({ src: m.source, trg: m.target, score: m.score || 0 }))}
        />

        {/* Drawers */}
        <FullContextDrawer
          isOpen={showContextDrawer}
          onClose={() => setShowContextDrawer(false)}
          filteredData={filteredContextData}
          sourceFilter={sourceFilter}
          targetFilter={targetFilter}
          onSourceFilterChange={setSourceFilter}
          onTargetFilterChange={setTargetFilter}
          onSegmentSelect={(segmentId: string) => {
            // Find segment index and navigate to it
            const segmentIndex = filteredContextData.findIndex(item => item.id === segmentId)
            if (segmentIndex !== -1) {
              setCurrentSegmentIndex(segmentIndex)
            }
          }}
          currentSegmentId={currentSegment?.segmentId || ''}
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
          tbMatches={tbMatches}
          isLoading={isLoadingTbMatches}
        />

        <SubmitStageConfirmationModal
          isOpen={submitModalOpen}
          onClose={() => setSubmitModalOpen(false)}
          onConfirm={handleSubmitStageConfirm}
          stageName="Arbitrator"
          isSubmitting={isSubmittingStage}
        />

      </div>
    </TooltipProvider>
  )
} 