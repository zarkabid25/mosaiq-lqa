"use client"

import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"

interface ReassignDialogProps {
  isOpen: boolean
  onClose: () => void
  onAssign: (userId: string) => void
  reassignRole: string | null
  reassignUserId: string
  setReassignUserId: (userId: string) => void
}

export function ReassignDialog({ 
  isOpen, 
  onClose, 
  onAssign, 
  reassignRole, 
  reassignUserId, 
  setReassignUserId 
}: ReassignDialogProps) {
  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="text-sm">Reassign {reassignRole || ''}</DialogTitle>
        </DialogHeader>
        <div className="space-y-3">
          <div className="text-xs text-gray-600">Enter User ID to assign:</div>
          <input
            value={reassignUserId}
            onChange={(e) => setReassignUserId(e.target.value)}
            placeholder="User ID"
            className="w-full border rounded px-2 py-1 text-sm"
            type="number"
            min={1}
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" className="h-7 text-xs" onClick={onClose}>
              Cancel
            </Button>
            <Button
              size="sm"
              className="h-7 text-xs"
              disabled={!reassignRole || !reassignUserId}
              onClick={() => onAssign(reassignUserId)}
            >
              Assign
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
