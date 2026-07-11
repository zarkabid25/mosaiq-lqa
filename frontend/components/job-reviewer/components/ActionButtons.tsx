"use client"

import React from 'react'
import { Button } from '@/components/ui/button'
import { Save, RotateCcw, Undo2 } from 'lucide-react'
import { AcceptButton } from './AcceptButton'
import { RejectButton } from './RejectButton'
import { EditButton } from './EditButton'
import { AiResult } from '@/services/jobService'
import { Check, X, Edit3, CheckCircle, XCircle } from 'lucide-react'

interface ActionButtonsProps {
  isEditMode: boolean
  hasChanges: boolean
  isSaving?: boolean
  saveDisabledExtra?: boolean
  jobId: string
  currentResult: AiResult | undefined
  isAccepted?: boolean
  isRejected?: boolean
  isEdited?: boolean
  onAccept: () => void
  onReject: () => void
  onEdit: () => void
  onSubmit: () => void
  onCancel: () => void
  onUndo?: () => void
  useCallbacksOnly?: boolean // For Reviewer2 - only use callbacks, don't make API calls
  // Custom button labels
  acceptLabel?: string
  rejectLabel?: string
  editLabel?: string
  // Optional external disables
  rejectDisabled?: boolean
  acceptReviewerLabel?: string
  onAcceptReviewer?: () => void
  showBothAccepts?: boolean
}

export function ActionButtons({
  isEditMode,
  hasChanges,
  isSaving = false,
  saveDisabledExtra = false,
  jobId,
  currentResult,
  isAccepted = false,
  isRejected = false,
  isEdited = false,
  onAccept,
  onReject,
  onEdit,
  onSubmit,
  onCancel,
  onUndo,
  useCallbacksOnly = false,
  acceptLabel = "Accept",
  rejectLabel = "Reject",
  editLabel = "Edit",
  rejectDisabled = false,
  acceptReviewerLabel = "Accept Reviewer",
  onAcceptReviewer,
  showBothAccepts = false
}: ActionButtonsProps) {
  if (isEditMode) {
    return (
      <div className="flex items-center justify-center gap-4 py-4 flex-shrink-0">
        <Button
          variant="outline"
          size="lg"
          onClick={onCancel}
          className="flex items-center gap-3 px-8 py-4 text-gray-700 bg-gray-50 border-gray-200 hover:bg-gray-100 hover:border-gray-300 hover:text-gray-800 transition-all duration-200 shadow-sm hover:shadow-md font-semibold"
        >
          <RotateCcw className="h-5 w-5" />
          Cancel
        </Button>
        <Button
          onClick={onSubmit}
          disabled={!hasChanges || isSaving || saveDisabledExtra}
          className="flex items-center gap-3 bg-green-50 text-green-700 border border-green-200 hover:bg-green-100 hover:border-green-300 hover:text-green-800 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed"
          size="lg"
        >
          {isSaving ? (
            <>
              <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-green-700"></div>
              Saving...
            </>
          ) : (
            <>
              <Save className="h-5 w-5" />
              Save Changes
            </>
          )}
        </Button>
      </div>
    )
  }

  const hasAnyAction = isAccepted || isRejected || isEdited

  return (
    <div className="flex items-center justify-center gap-4 py-4 flex-shrink-0">
      {hasAnyAction && onUndo && (currentResult?.id !== undefined || useCallbacksOnly) ? (
        // Show undo button when any action has been taken
        <div className="flex items-center gap-4">
          <div className="text-sm text-gray-600 font-medium">
            {isAccepted && "✓ Accepted"}
            {isRejected && "✗ Rejected"}
            {isEdited && "✏ Edited"}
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
      ) : useCallbacksOnly ? (
        // Show callback-only buttons for Reviewer2 (no API calls)
        <>
          {/* Reject Button */}
          <Button
            onClick={onReject}
            disabled={isRejected || isAccepted || isEdited || rejectDisabled}
            className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed ${
              isRejected
                ? 'bg-red-100 text-red-800 border border-red-300'
                : isAccepted || isEdited
                  ? 'bg-gray-100 text-gray-500 border border-gray-300'
                  : 'bg-red-50 text-red-700 border border-red-200 hover:bg-red-100 hover:border-red-300 hover:text-red-800'
            }`}
            size="lg"
            title={
              isRejected 
                ? "Already rejected" 
              : isAccepted 
                ? "Cannot reject accepted segment" 
              : isEdited 
                ? "Cannot reject edited segment" 
                : (rejectDisabled ? "Add a comment to enable Disagree" : `${rejectLabel} (R)`) 
            }
          >
            {isRejected ? (
              <>
                <XCircle className="h-5 w-5" />
                {rejectLabel}ed
              </>
            ) : (
              <>
                <X className="h-5 w-5" />
                {rejectLabel}
              </>
            )}
          </Button>

          {/* Edit Button */}
          <EditButton
            isEdited={isEdited}
            isAccepted={isAccepted}
            isRejected={isRejected}
            onEdit={onEdit}
          />

          {/* Accept Button (for Reviewer2) */}
          {!onAcceptReviewer && (
            <Button
              onClick={onAccept}
              disabled={isAccepted || isRejected || isEdited}
              className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed ${
                isAccepted
                  ? 'bg-green-100 text-green-800 border border-green-300'
                  : isRejected || isEdited
                    ? 'bg-gray-100 text-gray-500 border border-gray-300'
                    : 'bg-green-50 text-green-700 border border-green-200 hover:bg-green-100 hover:border-green-300 hover:text-green-800'
              }`}
              size="lg"
              title={
                isAccepted 
                  ? `Already ${acceptLabel.toLowerCase()}ed` 
                  : isRejected 
                    ? `Cannot ${acceptLabel.toLowerCase()} rejected segment` 
                    : isEdited 
                      ? `Cannot ${acceptLabel.toLowerCase()} edited segment` 
                      : `${acceptLabel} (A)`
              }
            >
              {isAccepted ? (
                <>
                  <CheckCircle className="h-5 w-5" />
                  {acceptLabel}ed
                </>
              ) : (
                <>
                  <Check className="h-5 w-5" />
                  {acceptLabel}
                </>
              )}
            </Button>
          )}

          {/* Accept Reviewer Button (for arbitrator) */}
          {onAcceptReviewer && (
            <Button
              onClick={onAcceptReviewer}
              disabled={isAccepted || isRejected || isEdited}
              className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md disabled:opacity-50 disabled:cursor-not-allowed ${
                isAccepted
                  ? 'bg-green-100 text-green-800 border border-green-300'
                  : isRejected || isEdited
                    ? 'bg-gray-100 text-gray-500 border border-gray-300'
                    : 'bg-green-50 text-green-700 border border-green-200 hover:bg-green-100 hover:border-green-300 hover:text-green-800'
              }`}
              size="lg"
              title={
                isAccepted 
                  ? "Already accepted" 
                  : isRejected 
                    ? "Cannot accept rejected segment" 
                    : isEdited 
                      ? "Cannot accept edited segment" 
                      : "Accept Reviewer"
              }
            >
              {isAccepted ? (
                <>
                  <CheckCircle className="h-5 w-5" />
                  {acceptReviewerLabel}ed
                </>
              ) : (
                <>
                  <Check className="h-5 w-5" />
                  {acceptReviewerLabel}
                </>
              )}
            </Button>
          )}
        </>
      ) : (
        // Show normal action buttons with API calls for Reviewer1
        <>
          <RejectButton
            jobId={jobId}
            result={currentResult}
            isRejected={isRejected}
            isAccepted={isAccepted}
            isEdited={isEdited}
            onRejected={onReject}
          />
          <EditButton
            isEdited={isEdited}
            isAccepted={isAccepted}
            isRejected={isRejected}
            onEdit={onEdit}
          />
          <AcceptButton
            jobId={jobId}
            result={currentResult}
            isAccepted={isAccepted}
            isRejected={isRejected}
            isEdited={isEdited}
            onAccepted={onAccept}
          />
        </>
      )}
    </div>
  )
}