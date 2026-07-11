"use client"

import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useRouter } from 'next/navigation'
import { toast } from '@/lib/toast'
import { apiRequest } from '@/services/api'
import { getTbMatches, TbMatch, TbMatchesResponse, getTranslatorResults, TranslatorResult, TranslatorResultsResponse, getTranslatorSegment, TranslatorSegmentResponse, submitTranslatorStage, getJobProjectInfo } from '@/services/jobService'

// Import components
import { Header } from './components/Header'
import { DrawerToggle } from './components/DrawerToggle'
import { FullContextDrawer } from './components/FullContextDrawer'
import { TbMatchesDrawer } from './components/TbMatchesDrawer'
import { SegmentContent } from './components/SegmentContent'
import { EditSection } from './components/EditSection'
import { ErrorsSection } from './components/ErrorsSection'
import { ActionButtons } from './components/ActionButtons'
import { TranslatorActionButtons } from './components/TranslatorActionButtons'
import { ContextDialog, TbMatchesDialog } from './components/Dialogs'
import { filterFileData } from '@/services/jobService'
import { SubmitStageConfirmationModal } from './components/SubmitStageConfirmationModal'
import { useAppSelector } from '@/store/hooks'

// Import types and utilities
import { JobReviewerProps, Segment, ContextData } from './types'
import { filterContextData, getKeyboardShortcuts } from './utils'

// FileDataResponse for context API
interface FileDataResponse {
  success: boolean
  data: {
    file_data: Array<{
      id: string
      source_text: string
      target_text: string
    }>
  }
}

export function TranslatorReviewer({ jobId, jobName, fileName, initialSegmentOrder }: JobReviewerProps & { initialSegmentOrder?: string }) {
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
  const [comment, setComment] = useState("")
  const [errors, setErrors] = useState<Array<{ category: string; severity: string }>>([])
  const [sourceFilter, setSourceFilter] = useState("")
  const [targetFilter, setTargetFilter] = useState("")

  // API data state
  const [translatorResults, setTranslatorResults] = useState<TranslatorResult[]>([])
  const [contextData, setContextData] = useState<Array<{ id: string; source_text: string; target_text: string; segment_order?: number }>>([])
  const [tbMatches, setTbMatches] = useState<TbMatch[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isMounted, setIsMounted] = useState(false)
  const [isLoadingSegment, setIsLoadingSegment] = useState(false)
  // Full Context pagination/loading state (match Reviewer1)
  const [isLoadingContext, setIsLoadingContext] = useState(false)
  const [contextError, setContextError] = useState<string | null>(null)
  const [hasMoreContext, setHasMoreContext] = useState(true)
  const [contextPage, setContextPage] = useState(1)
  const [isLoadingMoreContext, setIsLoadingMoreContext] = useState(false)

  // Translator action states
  const [acceptedSegments, setAcceptedSegments] = useState<Set<number>>(new Set())
  const [rejectedSegments, setRejectedSegments] = useState<Set<number>>(new Set())
  const [rejectComment, setRejectComment] = useState("")

  // Comment persistence per segment
  const [segmentComments, setSegmentComments] = useState<{ [key: string]: string }>({})
  // Track which segments have submitted actions (for readonly state)
  const [submittedSegments, setSubmittedSegments] = useState<Set<string>>(new Set())

  // Submit stage state
  const [isSubmittingStage, setIsSubmittingStage] = useState(false)
  const [submitModalOpen, setSubmitModalOpen] = useState(false)

  const transformToSegment = useCallback((apiData: TranslatorResult): Segment | null => {
    if (!apiData) return null

    console.log('Transforming API data:', apiData)

    // Build errors array from the new structure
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
      errors: errors,
      tb_matches: []
    }
  }, [])

  const rawSegment = translatorResults.length > 0 ? translatorResults[currentSegmentIndex] : undefined
  const currentSegment = useMemo(() => {
    return rawSegment ? transformToSegment(rawSegment) : null
  }, [rawSegment, transformToSegment])

  // Debug logging
  console.log('TranslatorReviewer Debug:', {
    translatorResults: translatorResults,
    currentSegmentIndex,
    currentSegment,
    rawApiData: translatorResults[currentSegmentIndex],
    translatorResultsLength: translatorResults.length
  })

  // Map context data (server-filtered when filters applied)
  const filteredContextData: ContextData[] = contextData.length > 0
    ? contextData.map((item, index) => ({
      id: ((item as any).segment_order?.toString()) || (item as any).id || `api-${index}`,
      source: item.source_text,
      target: item.target_text
    }))
    : []

  // API fetch functions
  const fetchTranslatorResults = async () => {
    try {
      console.log('Fetching translator results for jobId:', jobId)
      const response = await getTranslatorResults(Number(jobId), { page: 1, page_size: 1000 })
      console.log('Translator results response:', response)
      if (response.success && response.data.results) {
        console.log('Setting translator results:', response.data.results)
        const results = response.data.results
        setTranslatorResults(results)
      } else {
        console.log('No translator results found or API failed')
      }
    } catch (error) {
      console.error('Error fetching translator results:', error)
    }
  }


  // Fetch Full Context data with pagination + source_search + target_search
  const fetchFullContext = async (page: number = 1, append: boolean = false) => {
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
            const existingKeys = new Set(prev.map(item => (item.segment_order ?? item.id)))
            const uniqueNew = (newData as any[]).filter((item: any) => {
              const key = item.segment_order ?? item.id
              return !existingKeys.has(key)
            })
            return [...prev, ...uniqueNew]
          })
        } else {
          setContextData(newData as any)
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

  const loadMoreContext = async () => {
    if (!isLoadingMoreContext && hasMoreContext && !isLoadingContext) {
      await fetchFullContext(contextPage + 1, true)
    }
  }

  // Refetch context when filters change (with 2s debounce)
  useEffect(() => {
    const timeoutId = setTimeout(() => {
      if (jobId) {
        fetchFullContext(1, false)
      }
    }, 2000)
    return () => clearTimeout(timeoutId)
  }, [sourceFilter, targetFilter])

  const fetchTbMatches = async (segmentId: string) => {
    try {
      const response = await getTbMatches(Number(jobId), segmentId)
      if (response.success && response.data) {
        setTbMatches(response.data.matches)
      } else {
        setTbMatches([])
      }
    } catch (error) {
      console.error('Error fetching TB matches:', error)
      setTbMatches([])
    }
  }

  // Fetch individual translator segment
  const fetchTranslatorSegment = async (segmentOrder: number) => {
    if (!jobId || segmentOrder === undefined || segmentOrder === null || isNaN(segmentOrder)) {
      console.warn('Invalid parameters for fetchTranslatorSegment:', { jobId, segmentOrder })
      toast.error('Invalid parameters for fetching segment')
      return
    }

    setIsLoadingSegment(true)
    try {
      console.log('Fetching translator segment:', { jobId, segmentOrder })
      const response = await getTranslatorSegment(Number(jobId), segmentOrder)
      if (response.success && response.data) {
        console.log('Successfully fetched translator segment:', response.data)
        // Update the specific segment in the results array
        setTranslatorResults(prev => {
          const newResults = [...prev]
          const segmentIndex = newResults.findIndex(segment => segment.segment_order === segmentOrder)
          if (segmentIndex !== -1) {
            newResults[segmentIndex] = response.data!
          }
          return newResults
        })
      } else {
        console.error('Failed to fetch translator segment:', response.message)
        toast.error(`Failed to fetch segment: ${response.message || 'Unknown error'}`)
      }
    } catch (error: any) {
      console.error('Error in fetchTranslatorSegment component:', error)

      let errorMessage = 'Unknown error'
      if (error && typeof error === 'object') {
        if (error.message) {
          errorMessage = error.message
        } else if (error.status) {
          errorMessage = `API Error ${error.status}: ${error.payload?.detail || 'API request failed'}`
        }
      } else if (error instanceof Error) {
        errorMessage = error.message
      } else if (typeof error === 'string') {
        errorMessage = error
      }

      toast.error(`Error fetching segment: ${errorMessage}`)
    } finally {
      setIsLoadingSegment(false)
    }
  }

  // Initialize component
  useEffect(() => {
    setIsMounted(true)
  }, [])

  // Fetch initial data
  useEffect(() => {
    if (isMounted && jobId) {
      const initializeData = async () => {
        setIsLoading(true)
        await Promise.all([
          fetchTranslatorResults(),
          fetchFullContext()
        ])
        setIsLoading(false)
      }
      initializeData()
    }
  }, [isMounted, jobId])

  // Update action states based on translator results
  useEffect(() => {
    if (translatorResults.length > 0) {
      // Initialize submitted/accepted/rejected state from API actions so Undo is visible on reopen
      const newSubmitted = new Set<string>()
      const newAccepted = new Set<number>()
      const newRejected = new Set<number>()

      for (const r of translatorResults) {
        const action = String((r as any)?.action || '').toLowerCase()
        const segmentOrder = (r as any)?.segment_order
        const segmentId = (segmentOrder?.toString?.() || (r as any)?.id?.toString?.() || '') as string
        if (!segmentId) continue
        if (action && action !== 'pending') {
          newSubmitted.add(segmentId)
          if (action === 'accept') newAccepted.add(Number(segmentOrder))
          if (action === 'reject') newRejected.add(Number(segmentOrder))
        }
      }

      if (newSubmitted.size > 0) setSubmittedSegments(newSubmitted)
      if (newAccepted.size > 0) setAcceptedSegments(newAccepted)
      if (newRejected.size > 0) setRejectedSegments(newRejected)
    }
  }, [translatorResults])
  useEffect(() => {
    if (!initialSegmentOrder) {
      setHasNavigatedToInitialSegment(true)
      return
    }
    if (hasNavigatedToInitialSegment) return
    if (translatorResults.length === 0) return

    const targetOrder = Number(initialSegmentOrder)
    if (Number.isNaN(targetOrder)) {
      setHasNavigatedToInitialSegment(true)
      return
    }

    console.log('Available segments:', translatorResults.map(s => s.segment_order))
    console.log('Looking for segment order:', targetOrder)
    const index = translatorResults.findIndex(seg => seg.segment_order === targetOrder)
    console.log('Navigating to segment:', targetOrder, 'found at index:', index)

    if (index >= 0) {
      setCurrentSegmentIndex(index)
    } else {
      console.log('Segment not found, available orders:', translatorResults.map(s => s.segment_order))
    }
    setHasNavigatedToInitialSegment(true)
  }, [initialSegmentOrder, translatorResults.length, hasNavigatedToInitialSegment])

  // Refetch current segment data when component mounts or segment index changes
  // This ensures we always have the latest data when returning to the editor
  useEffect(() => {
    if (translatorResults.length > 0 && currentSegmentIndex >= 0) {
      // If we have an initial segment to jump to, and we haven't jumped yet,
      // wait for the jump effect to handle it.
      if (initialSegmentOrder && !hasNavigatedToInitialSegment) {
        return
      }

      const currentSegmentData = translatorResults[currentSegmentIndex]
      if (currentSegmentData && currentSegmentData.segment_order !== undefined) {
        console.log('Refetching current segment data:', currentSegmentData.segment_order)
        fetchTranslatorSegment(currentSegmentData.segment_order)
      }
    }
  }, [currentSegmentIndex, translatorResults.length, hasNavigatedToInitialSegment])

  // Synchronize UI state with current segment data
  useEffect(() => {
    if (currentSegment) {
      console.log('TranslatorReviewer - Synchronizing UI state with currentSegment:', currentSegment.segmentId)

      const newEditedTarget = currentSegment.editedTarget
      const newEditedRationale = currentSegment.rationale
      const newErrors = currentSegment.errors

      setEditedTarget(prev => prev !== newEditedTarget ? newEditedTarget : prev)
      setEditedRationale(prev => prev !== newEditedRationale ? newEditedRationale : prev)

      const segmentId = currentSegment.segmentId

      if (submittedSegments.has(segmentId)) {
        const apiComment = currentSegment.comment || ""
        setComment(prev => prev !== apiComment ? apiComment : prev)
      } else {
        const savedComment = segmentComments[segmentId] || ""
        setComment(prev => prev !== savedComment ? savedComment : prev)
      }

      setErrors(prev => {
        const prevStr = JSON.stringify(prev)
        const nextStr = JSON.stringify(newErrors)
        return prevStr !== nextStr ? [...newErrors] : prev
      })

      setTrackChanges(true)
    }
  }, [currentSegment, submittedSegments]) // Depend on currentSegment so it updates when fetchTranslatorSegment finishes

  // Event handlers
  const handleAccept = () => {
    if (currentSegment) {
      const segmentOrder = Number(currentSegment.segmentId)
      const segmentId = currentSegment.segmentId

      setTranslatorResults(prev => prev.map(s =>
        s.segment_order === segmentOrder
          ? { ...s, action: 'accept' }
          : s
      ))
      setAcceptedSegments(prev => new Set(prev).add(segmentOrder))
      setSubmittedSegments(prev => new Set(prev).add(segmentId))

      // Save current comment to API (simulate API call)
      // In real implementation, you would call the API here
      console.log('Submitting accept action with comment:', comment)

      // Clear comment field for next segment
      setComment("")

      // Move to next segment
      const totalSegments = translatorResults.length
      if (currentSegmentIndex < totalSegments - 1) {
        setCurrentSegmentIndex(prev => prev + 1)
      }
    }
  }

  const handleReject = () => {
    if (currentSegment) {
      const segmentOrder = Number(currentSegment.segmentId)
      const segmentId = currentSegment.segmentId

      setTranslatorResults(prev => prev.map(s =>
        s.segment_order === segmentOrder
          ? { ...s, action: 'reject' }
          : s
      ))
      setRejectedSegments(prev => new Set(prev).add(segmentOrder))
      setSubmittedSegments(prev => new Set(prev).add(segmentId))

      // Save current comment to API (simulate API call)
      // In real implementation, you would call the API here
      console.log('Submitting reject action with comment:', comment)

      // Clear comment field for next segment
      setComment("")

      // Move to next segment
      const totalSegments = translatorResults.length
      if (currentSegmentIndex < totalSegments - 1) {
        setCurrentSegmentIndex(prev => prev + 1)
      }
    }
  }

  // Check if any segment is pending (for linguist role)
  const hasPendingSegments = translatorResults.some(segment =>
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
      const result = await submitTranslatorStage(parseInt(jobId))
      if (result.success) {
        toast.success('Translator stage submitted successfully')
        setSubmitModalOpen(false)

        // Reload parent window if opened from job detail page
        if (window.opener && !window.opener.closed) {
          window.opener.location.reload()
        }

        // Close the editor tab instead of redirecting
        window.close()
      } else {
        toast.error(result.message || 'Failed to submit translator stage')
      }
    } catch (error: any) {
      console.error('Error submitting translator stage:', error)
      toast.error(error?.message || 'Failed to submit translator stage')
    } finally {
      setIsSubmittingStage(false)
    }
  }

  const handleUndo = () => {
    if (currentSegment) {
      const segmentOrder = Number(currentSegment.segmentId)
      const segmentId = currentSegment.segmentId

      setTranslatorResults(prev => prev.map(s =>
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

      // Remove from submitted segments to make comment editable again
      setSubmittedSegments(prev => {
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

  const handleSubmit = () => {
    if (currentSegment) {
      const segmentId = currentSegment.segmentId

      // Mark segment as submitted
      setSubmittedSegments(prev => new Set(prev).add(segmentId))

      // Save current comment to API (simulate API call)
      console.log('Submitted changes for segment with comment:', segmentId, comment)

      // Clear comment field for next segment
      setComment("")

      setIsEditMode(false)
      setHasChanges(false)

      const totalSegments = translatorResults.length
      if (currentSegmentIndex < totalSegments - 1) {
        setCurrentSegmentIndex(prev => prev + 1)
      }
    }
  }

  const handleCancel = () => {
    setIsEditMode(false)
    setHasChanges(false)
    if (currentSegment) {
      setEditedTarget(currentSegment.editedTarget)
      setEditedRationale(currentSegment.rationale)
      setErrors([...currentSegment.errors])
      // Don't clear comment - preserve user's input
    }
  }

  const handleAddError = () => {
    if (errors.length < 3) {
      setErrors([...errors, { category: "Accuracy - Mistranslation", severity: "Minor" }])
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

  const handleSegmentSelect = (segmentId: string) => {
    const segments = translatorResults
    const segmentIndex = segments.findIndex(seg => (seg.segment_order?.toString() || '') === segmentId)
    if (segmentIndex !== -1) {
      setCurrentSegmentIndex(segmentIndex)
    }
  }

  const handleCommentChange = (value: string) => {
    setComment(value)

    // Save comment for current segment only if it's not in readonly state
    if (currentSegment && !submittedSegments.has(currentSegment.segmentId)) {
      setSegmentComments(prev => ({
        ...prev,
        [currentSegment.segmentId]: value
      }))
    }
  }

  // Keyboard shortcuts
  useEffect(() => {
    const totalSegments = translatorResults.length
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
        onEdit: () => { }, // No edit functionality for translator
        onCancel: handleCancel,
        onSubmit: handleSubmit
      }
    )

    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [currentSegmentIndex, isEditMode, hasChanges])

  if (isLoading || !isMounted) {
    return (
      <div className="flex items-center justify-center h-screen">
        <div className="flex items-center gap-2">
          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-[#00ab7d]"></div>
          <span className="text-gray-600">Initializing translator...</span>
        </div>
      </div>
    )
  }

  if (!currentSegment) {
    return <div className="flex items-center justify-center h-screen">No segments available</div>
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
          onRetry={() => fetchFullContext(1, false)}
          onLoadMore={loadMoreContext}
        />

        <TbMatchesDrawer
          isOpen={showTbMatchesDrawer}
          onClose={() => setShowTbMatchesDrawer(false)}
          tbMatches={tbMatches}
        />

        {/* Main Content */}
        <div className="flex-1 flex flex-col transition-all duration-300 ease-in-out">
          <Header
            fileName={fileName}
            currentSegment={currentSegment}
            currentSegmentIndex={currentSegmentIndex}
            totalSegments={translatorResults.length}
            onSubmitStage={handleSubmitStage}
            isSubmitting={isSubmittingStage}
            isSubmitDisabled={isSubmitDisabled}
            onPrevious={() => {
              const newIndex = Math.max(0, currentSegmentIndex - 1)
              setCurrentSegmentIndex(newIndex)
            }}
            onNext={() => {
              const totalSegments = translatorResults.length
              const newIndex = Math.min(totalSegments - 1, currentSegmentIndex + 1)
              setCurrentSegmentIndex(newIndex)
            }}
            onClose={() => window.close()}
          />

          <div className="flex-1 p-2 overflow-hidden">
            <div className="max-w-full mx-auto h-full flex flex-col space-y-3 px-2">
              {/* No segments available message */}
              {translatorResults.length === 0 && !isLoading && (
                <div className="flex-1 flex items-center justify-center">
                  <div className="text-center py-12">
                    <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                      <svg className="w-8 h-8 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                    </div>
                    <h3 className="text-lg font-medium text-gray-900 mb-2">No Segments Available</h3>
                    <p className="text-sm text-gray-500 mb-4">
                      There are no segments available for translation in this job.
                    </p>
                    <button
                      onClick={fetchTranslatorResults}
                      className="px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors"
                    >
                      Retry Loading
                    </button>
                  </div>
                </div>
              )}

              {/* Show main content only when segments are available */}
              {translatorResults.length > 0 && (
                <>
                  <DrawerToggle
                    showContextDrawer={showContextDrawer}
                    showTbMatchesDrawer={showTbMatchesDrawer}
                    onToggleContext={() => setShowContextDrawer(!showContextDrawer)}
                    onToggleTbMatches={() => setShowTbMatchesDrawer(!showTbMatchesDrawer)}
                  />

                  <div className="flex-1 overflow-y-auto space-y-3 relative">
                    {/* Loading overlay for individual segment */}
                    {isLoadingSegment && (
                      <div className="absolute inset-0 bg-white bg-opacity-75 flex items-center justify-center z-10 rounded-lg">
                        <div className="flex items-center gap-3">
                          <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-blue-600"></div>
                          <span className="text-gray-600">Loading segment...</span>
                        </div>
                      </div>
                    )}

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
                          showTrackChanges={true}
                        />

                        {/* Always visible comment textbox */}
                        <Card className="flex flex-col">
                          <CardHeader className="pb-3 flex-shrink-0">
                            <CardTitle className="text-lg">Comments</CardTitle>
                          </CardHeader>
                          <CardContent className="flex-1 overflow-hidden">
                            <Textarea
                              value={comment}
                              onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => handleCommentChange(e.target.value)}
                              placeholder={submittedSegments.has(currentSegment?.segmentId || '')
                                ? "" // No placeholder for submitted segments, show actual comment
                                : "Add your comments here..."}
                              readOnly={submittedSegments.has(currentSegment?.segmentId || '')}
                              className={`w-full h-24 text-sm leading-relaxed resize-none border-0 rounded-lg p-3 outline-none focus:outline-none focus:ring-0 focus:border-0 shadow-none ${submittedSegments.has(currentSegment?.segmentId || '')
                                  ? 'bg-gray-100 text-gray-600 cursor-not-allowed'
                                  : 'bg-gray-50 focus:bg-white'
                                }`}
                            />
                            {submittedSegments.has(currentSegment?.segmentId || '') && (
                              <div className="mt-2 text-xs text-gray-500 italic">
                                This comment was submitted with your action. Click "Undo" to edit it again.
                              </div>
                            )}
                          </CardContent>
                        </Card>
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

                  <TranslatorActionButtons
                    jobId={jobId}
                    currentSegment={translatorResults[currentSegmentIndex]}
                    isAccepted={acceptedSegments.has(Number(currentSegment?.segmentId || 0))}
                    isRejected={rejectedSegments.has(Number(currentSegment?.segmentId || 0))}
                    rejectComment={rejectComment}
                    comment={comment}
                    onAccepted={handleAccept}
                    onRejected={handleReject}
                    onUndo={handleUndo}
                  />
                </>
              )}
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
          tbMatches={tbMatches.map(match => ({
            src: match.source,
            trg: match.target,
            score: match.score || 0.95
          }))}
        />

        <SubmitStageConfirmationModal
          isOpen={submitModalOpen}
          onClose={() => setSubmitModalOpen(false)}
          onConfirm={handleSubmitStageConfirm}
          stageName="Translator"
          isSubmitting={isSubmittingStage}
        />
      </div>
    </TooltipProvider>
  )
} 