"use client"

import React, { useState } from 'react'
import { Button } from '@/components/ui/button'
import { X, XCircle } from 'lucide-react'
import { submitFirstReviewAction, AiResult, FirstReviewActionPayload } from '@/services/jobService'
import { toast } from '@/lib/toast'

interface RejectButtonProps {
  jobId: string
  result: AiResult | undefined
  isRejected?: boolean
  isAccepted?: boolean
  isEdited?: boolean
  onRejected: () => void
}

export function RejectButton({ jobId, result, isRejected = false, isAccepted = false, isEdited = false, onRejected }: RejectButtonProps) {
  const [isLoading, setIsLoading] = useState(false)

  const handleReject = async () => {
    if (isRejected || isAccepted || isEdited || !result) return // Don't allow rejecting already processed segments or if result is undefined

    setIsLoading(true)
    
    try {
      const payload: FirstReviewActionPayload = {
        ai_processing_result_id: (result as any).ai_processing_result_id ?? result.id,
        segment_id: result.segment_order,
        action: "reject"
      }

      const response = await submitFirstReviewAction(Number(jobId), payload)
      
      if (response.success) {
        onRejected()
      } else {
        toast.error(response.message || 'Failed to reject segment', { id: 'segment-action' })
      }
    } catch (error: any) {
      console.error('Error rejecting segment:', error)
      
      let errorMessage = 'Failed to reject segment'
      if (error?.message?.includes('404')) {
        errorMessage = 'Reject endpoint not found. The API might not be implemented yet.'
      } else if (error?.message?.includes('401') || error?.message?.includes('403')) {
        errorMessage = 'Authentication failed. Please check your login status.'
      } else if (error?.message?.includes('500')) {
        errorMessage = 'Server error. Please try again later.'
      } else if (error?.message) {
        errorMessage = error.message
      }
      
      toast.error(errorMessage, { id: 'segment-action' })
    } finally {
      setIsLoading(false)
    }
  }

  // Don't render if no result data
  if (!result) {
    return (
      <Button
        disabled
        variant="outline"
        className="flex items-center gap-3 bg-gray-100 text-gray-500 border border-gray-300 px-8 py-4 font-semibold cursor-not-allowed opacity-50"
        size="lg"
      >
        <X className="h-5 w-5" />
        Reject
      </Button>
    )
  }

  if (isRejected) {
    return (
      <Button
        disabled
        variant="outline"
        className="flex items-center gap-3 bg-red-100 text-red-800 border border-red-300 px-8 py-4 font-semibold cursor-not-allowed opacity-75"
        size="lg"
      >
        <XCircle className="h-5 w-5" />
        Rejected
      </Button>
    )
  }

  return (
    <Button
      variant="outline"
      onClick={handleReject}
      disabled={isLoading || isAccepted || isEdited}
      className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed ${
        isAccepted || isEdited
          ? 'bg-gray-100 text-gray-500 border border-gray-300'
          : 'text-red-700 bg-red-50 border-red-200 hover:bg-red-100 hover:border-red-300 hover:text-red-800'
      }`}
      size="lg"
      title={
        isAccepted 
          ? "Cannot reject accepted segment" 
          : isEdited 
            ? "Cannot reject edited segment" 
            : "Reject (R)"
      }
    >
      {isLoading ? (
        <>
          <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-red-700"></div>
          Rejecting...
        </>
      ) : (
        <>
          <X className="h-5 w-5" />
          Reject
        </>
      )}
    </Button>
  )
}
