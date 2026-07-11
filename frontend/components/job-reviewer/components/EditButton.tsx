"use client"

import React from 'react'
import { Button } from '@/components/ui/button'
import { Pencil, CheckCircle } from 'lucide-react'

interface EditButtonProps {
  isEdited?: boolean
  isAccepted?: boolean
  isRejected?: boolean
  onEdit: () => void
}

export function EditButton({ 
  isEdited = false, 
  isAccepted = false, 
  isRejected = false, 
  onEdit 
}: EditButtonProps) {
  
  // Show "Edited" state when segment has been edited
  if (isEdited) {
    return (
      <Button
        disabled
        variant="outline"
        className="flex items-center gap-3 bg-amber-100 text-amber-800 border border-amber-300 px-8 py-4 font-semibold cursor-not-allowed opacity-75"
        size="lg"
      >
        <CheckCircle className="h-5 w-5" />
        Edited
      </Button>
    )
  }

  // Disable when accepted or rejected
  const isDisabled = isAccepted || isRejected

  return (
    <Button
      variant="outline"
      size="lg"
      onClick={onEdit}
      disabled={isDisabled}
      className={`flex items-center gap-3 px-8 py-4 font-semibold transition-all duration-200 shadow-sm hover:shadow-md ${
        isDisabled
          ? 'text-gray-400 bg-gray-50 border-gray-200 cursor-not-allowed opacity-50' 
          : 'text-amber-700 bg-amber-50 border-amber-200 hover:bg-amber-100 hover:border-amber-300 hover:text-amber-800'
      }`}
      title={
        isAccepted 
          ? "Cannot edit accepted segment" 
          : isRejected 
            ? "Cannot edit rejected segment" 
            : "Edit (E)"
      }
    >
      <Pencil className="h-5 w-5" />
      Edit
    </Button>
  )
}
