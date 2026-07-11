"use client"

import { useEffect, useRef, useState } from "react"
import { X } from "lucide-react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Client } from '@/services/clientService'

interface EditClientModalProps {
  isOpen: boolean
  onClose: () => void
  onSubmit: (data: { name: string }) => void
  client: Client | null
}

export function EditClientModal({ isOpen, onClose, onSubmit, client }: EditClientModalProps) {
  const [name, setName] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const initialNameRef = useRef("")

  useEffect(() => {
    const initialName = client?.name?.trim() || ""
    initialNameRef.current = initialName

    if (client) {
      setName(initialName)
    } else {
      setName("")
    }
  }, [client])

  const hasChanges = client ? name.trim() !== initialNameRef.current : true

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return

    setIsSubmitting(true)
    try {
      await onSubmit({ name: name.trim() })
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleClose = () => {
    if (!isSubmitting) {
      onClose()
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && handleClose()}>
      <DialogContent
        hideClose
        className="sm:max-w-md p-0 overflow-hidden"
        style={{
          background: '#FFFFFF',
          border: '1px solid rgba(8,31,64,0.08)',
          borderRadius: 14,
          boxShadow: '0 4px 24px rgba(8,31,64,0.12)',
        }}
        onInteractOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={(e) => e.preventDefault()}
      >
        <DialogHeader className="relative flex flex-row items-center px-6 pt-6 pb-4 border-b border-[#E5E7EB]">
          <DialogTitle
            className="flex-1 text-left text-[18px] font-semibold pr-8"
            style={{ color: '#2D3748', fontFamily: 'Inter, sans-serif' }}
          >
            Edit client
          </DialogTitle>
          <button
            type="button"
            onClick={handleClose}
            className="absolute right-4 top-1/2 -translate-y-1/2 p-1 rounded-sm text-[#6B7280] hover:text-[#374151] transition-colors flex items-center justify-center"
            aria-label="Close"
          >
            <X className="h-5 w-5" strokeWidth={2} />
          </button>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="px-6 py-4 space-y-4">
          <div className="space-y-2">
            <Label
              htmlFor="name"
              className="text-[13px] font-medium"
              style={{ color: 'rgba(8,31,64,0.7)', fontFamily: 'Inter, sans-serif' }}
            >
              Client name*
            </Label>
            <Input
              id="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Enter client name"
              required
              disabled={isSubmitting}
              className="h-10 rounded-[8px] border-[#E5E7EB] focus:border-[#1FAA73] focus:ring-[#1FAA73]/20"
              style={{
                fontFamily: 'Inter, sans-serif',
                fontSize: 13,
              }}
            />
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={handleClose}
              disabled={isSubmitting}
              className="h-10 px-4 rounded-[8px] border border-[#E2E8F0] bg-[#F7F8F9] text-[#4A5568] hover:bg-[#E5E7EB] hover:text-[#2D3748]"
              style={{ fontFamily: 'Inter, sans-serif', fontSize: 13, fontWeight: 500 }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={!name.trim() || isSubmitting || (client ? !hasChanges : false)}
              className="h-10 px-4 rounded-[8px] bg-[#1FAA73] hover:bg-[#1a9466] text-white border-0"
              style={{ fontFamily: 'Inter, sans-serif', fontSize: 13, fontWeight: 500 }}
            >
              {isSubmitting ? "Saving..." : "Update"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
