"use client"

import { useState } from "react"
import { Check, Copy } from "lucide-react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { toast } from "@/lib/toast"
import { GeneratedAccessToken } from "@/components/access-token/types"

interface AccessTokenGeneratedModalProps {
  token: GeneratedAccessToken | null
  onClose: () => void
}

function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      toast.success(`${label} copied to clipboard`)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      toast.error(`Failed to copy ${label.toLowerCase()}`)
    }
  }

  return (
    <div>
      <Label className="text-sm font-medium text-[#081F40]">{label}</Label>
      <div className="mt-1 flex items-center gap-2 rounded-md border border-[rgba(8,31,64,0.12)] bg-[#F7F8F9] px-3 py-2">
        <code className="flex-1 truncate font-mono text-[13px] text-[#081F40]">{value}</code>
        <button
          type="button"
          onClick={handleCopy}
          aria-label={`Copy ${label.toLowerCase()}`}
          className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-[#344054] transition-colors hover:bg-white hover:text-[#081F40]"
        >
          {copied ? (
            <Check className="h-4 w-4 text-[#1FAA73]" strokeWidth={2} />
          ) : (
            <Copy className="h-4 w-4" strokeWidth={1.8} />
          )}
        </button>
      </div>
    </div>
  )
}

export function AccessTokenGeneratedModal({ token, onClose }: AccessTokenGeneratedModalProps) {
  return (
    <Dialog
      open={!!token}
      onOpenChange={(open) => {
        if (!open) {
          onClose()
        }
      }}
    >
      <DialogContent
        className="sm:max-w-md"
        hideClose
        onInteractOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={(e) => e.preventDefault()}
      >
        <DialogHeader>
          <DialogTitle>Access Token Generated</DialogTitle>
        </DialogHeader>

        <p className="text-[13px] leading-5 text-[#081F40]/70">
          Please save this key and secret somewhere safe. It won&apos;t be visible again.
        </p>

        {token ? (
          <div className="space-y-4 pt-1">
            <CopyField label="Key" value={token.key} />
            <CopyField label="Secret" value={token.secret} />
          </div>
        ) : null}

        <div className="flex justify-end pt-2">
          <Button
            type="button"
            onClick={onClose}
            className="h-8 rounded-md bg-[#35b083] hover:bg-[#2d9970]"
          >
            Done
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
