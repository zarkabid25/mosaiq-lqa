"use client"

import React from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'

interface FileDataItem {
  segment_order: number
  source_text: string
  target_text: string
}

interface ContextDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  fileData: FileDataItem[] | null
  currentSegmentId: string
  isLoading?: boolean
  error?: string | null
  onRetry?: () => void
}

export function ContextDialog({ open, onOpenChange, fileData, currentSegmentId, isLoading = false, error = null, onRetry }: ContextDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-4xl max-h-[80vh]">
        <DialogHeader>
          <DialogTitle>Full Context</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto max-h-[60vh]">
          {isLoading ? (
            <div className="text-center text-gray-500 py-8">
              <div className="flex items-center justify-center gap-2">
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-green-600"></div>
                Loading context data...
              </div>
            </div>
          ) : error ? (
            <div className="text-center text-gray-500 py-8">
              <div className="flex flex-col items-center gap-2">
                <p className="text-red-600">{error}</p>
                {onRetry && (
                  <Button onClick={onRetry} size="sm" variant="outline">
                    Retry
                  </Button>
                )}
              </div>
            </div>
          ) : !fileData || fileData.length === 0 ? (
            <div className="text-center text-gray-500 py-8">
              No context data available
            </div>
          ) : (
            <div className="space-y-3">
              {fileData.map((item, index) => (
                <Card key={index} className={`${item.segment_order.toString() === currentSegmentId ? 'ring-2 ring-green-500' : ''}`}>
                  <CardContent className="p-3">
                    <div className="text-xs font-mono text-gray-500 mb-2">ID: {item.segment_order}</div>
                    <div className="text-sm font-medium mb-2">{item.source_text}</div>
                    <div className="text-sm text-gray-600">{item.target_text}</div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
