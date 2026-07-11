"use client"

import React, { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Check, X, Undo2 } from 'lucide-react'
import { TranslatorResult, submitTranslatorAction } from '@/services/jobService'
import { toast } from '@/lib/toast'

interface TranslatorActionButtonsProps {
  jobId: string
  currentSegment: TranslatorResult | undefined
  isAccepted?: boolean
  isRejected?: boolean
  rejectComment: string
  comment?: string
  onAccepted: () => void
  onRejected: () => void
  onUndo?: () => void
}

export function TranslatorActionButtons({
  jobId,
  currentSegment,
  isAccepted = false,
  isRejected = false,
  rejectComment,
  comment = "",
  onAccepted,
  onRejected,
  onUndo
}: TranslatorActionButtonsProps) {
  const [isLoading, setIsLoading] = useState(false)
  const [currentAction, setCurrentAction] = useState<'accept' | 'reject' | null>(null)

  const handleAccept = async () => {
    if (!currentSegment || isLoading) return

    console.log('Accept action - currentSegment:', currentSegment)
    console.log('Accept action - segment_order:', currentSegment.segment_order)

    if (!currentSegment.segment_order) {
      toast.error('Error', {
        id: 'segment-action',
        description: 'Invalid segment data. Please refresh and try again.',
        duration: 3000,
      })
      return
    }

    setIsLoading(true)
    setCurrentAction('accept')
    try {
      const response = await submitTranslatorAction(Number(jobId), {
        segment_id: currentSegment.segment_order,
        action: 'accept',
        comment: comment || null
      })

      if (response.success) {
        onAccepted()
        toast.success('Segment accepted', {
          id: 'segment-action',
          description: 'Translation has been accepted successfully.',
          duration: 3000,
        })
      } else {
        toast.error('Failed to accept segment', {
          id: 'segment-action',
          description: response.message || 'An error occurred while accepting the segment.',
          duration: 4000,
        })
      }
    } catch (error: any) {
      toast.error('Failed to accept segment', {
        id: 'segment-action',
        description: error.message || 'An unexpected error occurred.',
        duration: 4000,
      })
    } finally {
      setIsLoading(false)
      setCurrentAction(null)
    }
  }

  const handleReject = async () => {
    if (!currentSegment || isLoading) return

    if (!comment.trim()) {
      toast.error('Comment required', {
        id: 'segment-action',
        description: 'Please provide a comment when rejecting a translation.',
        duration: 3000,
      })
      return
    }

    console.log('Reject action - currentSegment:', currentSegment)
    console.log('Reject action - segment_order:', currentSegment.segment_order)

    if (!currentSegment.segment_order) {
      toast.error('Error', {
        id: 'segment-action',
        description: 'Invalid segment data. Please refresh and try again.',
        duration: 3000,
      })
      return
    }

    setIsLoading(true)
    setCurrentAction('reject')
    try {
      const combinedComment = [comment, rejectComment.trim()].filter(Boolean).join(' | ')
      const response = await submitTranslatorAction(Number(jobId), {
        segment_id: currentSegment.segment_order,
        action: 'reject',
        comment: combinedComment || null
      })

      if (response.success) {
        onRejected()
        toast.success('Segment rejected', {
          id: 'segment-action',
          description: 'Translation has been rejected with your feedback.',
          duration: 3000,
        })
      } else {
        toast.error('Failed to reject segment', {
          id: 'segment-action',
          description: response.message || 'An error occurred while rejecting the segment.',
          duration: 4000,
        })
      }
    } catch (error: any) {
      toast.error('Failed to reject segment', {
        id: 'segment-action',
        description: error.message || 'An unexpected error occurred.',
        duration: 4000,
      })
    } finally {
      setIsLoading(false)
      setCurrentAction(null)
    }
  }

  const hasAnyAction = isAccepted || isRejected

  return (
    <div className="flex items-center justify-center gap-4 py-4 flex-shrink-0">
      {hasAnyAction && onUndo ? (
        <div className="flex items-center gap-4">
          <div className="text-sm text-gray-600 font-medium">
            {isAccepted && "✓ Accepted"}
            {isRejected && "✗ Rejected"}
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={onUndo}
            className="flex items-center gap-2 px-4 py-2 text-blue-700 bg-blue-50 border-blue-200 hover:bg-blue-100 hover:border-blue-300 hover:text-blue-800 transition-all duration-200 shadow-sm hover:shadow-md"
            title="Undo and re-enable all actions"
          >
            <Undo2 className="h-4 w-4" />
            Undo
          </Button>
        </div>
      ) : (
        <div className="flex items-center gap-4">
          <Button 
            onClick={handleReject} 
            disabled={isLoading || !comment.trim()} 
            variant="outline"
            size="lg"
            className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed ${
              !comment.trim() 
                ? 'bg-gray-100 text-gray-500 border border-gray-300'
                : 'text-red-700 bg-red-50 border-red-200 hover:bg-red-100 hover:border-red-300 hover:text-red-800'
            }`}
          >
            {isLoading && currentAction === 'reject' ? (
              <>
                <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-red-700"></div>
                {currentAction === 'reject' ? 'Rejecting...' : 'Processing...'}
              </>
            ) : (
              <>
                <X className="h-5 w-5" />
                Reject
              </>
            )}
          </Button>
          <Button 
            onClick={handleAccept} 
            disabled={isLoading} 
            size="lg"
            className="flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed bg-green-50 text-green-700 border border-green-200 hover:bg-green-100 hover:border-green-300 hover:text-green-800"
          >
            {isLoading && currentAction === 'accept' ? (
              <>
                <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-green-700"></div>
                {currentAction === 'accept' ? 'Accepting...' : 'Processing...'}
              </>
            ) : (
              <>
                <Check className="h-5 w-5" />
                Accept
              </>
            )}
          </Button>
        </div>
      )}
    </div>
  )
}