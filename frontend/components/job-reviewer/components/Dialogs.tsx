import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Database } from 'lucide-react'
import { ContextData, TbMatch } from '../types'

interface ContextDialogProps {
  isOpen: boolean
  onClose: () => void
  contextData: ContextData[]
  currentSegmentId: string
}

interface TbMatchesDialogProps {
  isOpen: boolean
  onClose: () => void
  tbMatches: Array<{ src: string; trg: string }>
}

export function ContextDialog({ isOpen, onClose, contextData, currentSegmentId }: ContextDialogProps) {
  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-4xl max-h-[80vh]">
        <DialogHeader>
          <DialogTitle>Full Context</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto max-h-[60vh]">
          <div className="space-y-3">
            {contextData.map((row, index) => (
              <Card key={index} className={`${row.id === currentSegmentId ? 'ring-2 ring-green-500' : ''}`}>
                <CardContent className="p-3">
                  <div className="text-xs font-mono text-gray-500 mb-2">ID: {row.id}</div>
                  <div className="text-sm font-medium mb-2">{row.source}</div>
                  <div className="text-sm text-gray-600">{row.target}</div>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export function TbMatchesDialog({ isOpen, onClose, tbMatches }: TbMatchesDialogProps) {
  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[80vh]">
        <DialogHeader>
          <DialogTitle>TB Matches</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto max-h-[60vh]">
          {tbMatches && tbMatches.length > 0 ? (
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
              <div className="flex flex-col items-center gap-2">
                <Database className="h-8 w-8 text-gray-300" />
                <span>No TB matches for this segment</span>
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
} 