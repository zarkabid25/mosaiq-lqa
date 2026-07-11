"use client"

import React from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

interface TbMatch {
  src: string
  trg: string
}

interface TbMatchesDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  tbMatches: TbMatch[]
  isLoading?: boolean
  error?: string | null
  onRetry?: () => void
}

export function TbMatchesDialog({ open, onOpenChange, tbMatches, isLoading, error, onRetry }: TbMatchesDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[80vh]">
        <DialogHeader>
          <DialogTitle>TB Matches</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto max-h-[60vh]">
          {isLoading ? (
            <div className="flex items-center justify-center py-8">
              <div className="flex flex-col items-center gap-3">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-green-600"></div>
                <span className="text-sm text-gray-500">Loading TB matches...</span>
              </div>
            </div>
          ) : error ? (
            <div className="flex items-center justify-center py-8">
              <div className="flex flex-col items-center gap-3">
                <div className="text-red-600 text-center">
                  <p className="text-sm font-medium">Error Loading TB Matches</p>
                  <p className="text-xs text-gray-500 mt-1">{error}</p>
                </div>
                {onRetry && (
                  <Button onClick={onRetry} variant="outline" size="sm">
                    Retry
                  </Button>
                )}
              </div>
            </div>
          ) : tbMatches.length > 0 ? (
            <div className="space-y-3">
              {tbMatches.map((match, index) => (
                <Card key={index}>
                  <CardContent className="p-3">
                    <div className="text-sm font-medium mb-1">{match.src}</div>
                    <div className="text-sm text-gray-600 mb-2">{match.trg}</div>
                  </CardContent>
                </Card>
              ))}
            </div>
          ) : (
            <div className="text-center text-gray-500 py-8">
              No TB matches for this segment
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
