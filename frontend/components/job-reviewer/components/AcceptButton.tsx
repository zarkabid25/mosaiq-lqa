"use client"

import React, { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Check, CheckCircle } from 'lucide-react'
import { submitFirstReviewAction, AiResult, FirstReviewActionPayload } from '@/services/jobService'
import { toast } from '@/lib/toast'

interface AcceptButtonProps {
  jobId: string
  result: AiResult | undefined
  isAccepted?: boolean
  isRejected?: boolean
  isEdited?: boolean
  onAccepted: () => void
}

export function AcceptButton({ jobId, result, isAccepted = false, isRejected = false, isEdited = false, onAccepted }: AcceptButtonProps) {
  const [isLoading, setIsLoading] = useState(false)

  const handleAccept = async () => {
    if (isAccepted || isRejected || isEdited || !result) return // Don't allow accepting already processed segments or if result is undefined

    setIsLoading(true)
    
    try {
      const payload: FirstReviewActionPayload = {
        ai_processing_result_id: result.ai_processing_result_id,
        segment_id: result.segment_order,
        action: "accept"
      }

      const response = await submitFirstReviewAction(Number(jobId), payload)
      
      if (response.success) {
        onAccepted()
      } else {
        toast.error(response.message || 'Failed to accept segment', { id: 'segment-action' })
      }
    } catch (error: any) {
      console.error('Error accepting segment:', error)
      
      let errorMessage = 'Failed to accept segment'
      if (error?.message?.includes('404')) {
        errorMessage = 'Accept endpoint not found. The API might not be implemented yet.'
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
        className="flex items-center gap-3 bg-gray-100 text-gray-500 border border-gray-300 px-8 py-4 font-semibold cursor-not-allowed opacity-50"
        size="lg"
      >
        <Check className="h-5 w-5" />
        Accept
      </Button>
    )
  }

  if (isAccepted) {
    return (
      <Button
        disabled
        className="flex items-center gap-3 bg-green-100 text-green-800 border border-green-300 px-8 py-4 font-semibold cursor-not-allowed opacity-75"
        size="lg"
      >
        <CheckCircle className="h-5 w-5" />
        Accepted
      </Button>
    )
  }

  return (
    <Button
      onClick={handleAccept}
      disabled={isLoading || isRejected || isEdited}
      className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed ${
        isRejected || isEdited
          ? 'bg-gray-100 text-gray-500 border border-gray-300'
          : 'bg-green-50 text-green-700 border border-green-200 hover:bg-green-100 hover:border-green-300 hover:text-green-800'
      }`}
      size="lg"
      title={
        isRejected 
          ? "Cannot accept rejected segment" 
          : isEdited 
            ? "Cannot accept edited segment" 
            : "Accept (A)"
      }
    >
      {isLoading ? (
        <>
          <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-green-700"></div>
          Accepting...
        </>
      ) : (
        <>
          <Check className="h-5 w-5" />
          Accept
        </>
      )}
    </Button>
  )
}
