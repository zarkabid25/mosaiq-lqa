"use client"

import { useState, useEffect } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { Prompt } from "../prompts-tab"

const formatDate = (dateString: string) => {
  const date = new Date(dateString)
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })
}

interface EditPromptModalProps {
  isOpen: boolean
  onClose: () => void
  onSubmit: (data: { promptName: string; modelNames: string[]; promptContent: string }) => void
  prompt: Prompt | null
}

export function EditPromptModal({ isOpen, onClose, onSubmit, prompt }: EditPromptModalProps) {
  const [promptName, setPromptName] = useState("")
  const [promptContent, setPromptContent] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    if (prompt) {
      setPromptName(prompt.promptName || "")
      setPromptContent(prompt.promptContent || "")
    } else {
      setPromptName("")
      setPromptContent("")
    }
  }, [prompt])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!promptName.trim() || !promptContent.trim()) return

    setIsSubmitting(true)
    try {
      await onSubmit({
        promptName: promptName.trim(),
        modelNames: [],
        promptContent: promptContent.trim(),
      })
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
    <Dialog open={isOpen} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Edit Prompt</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="promptName" className="text-sm font-medium">
              Prompt Name *
            </Label>
            <Input
              id="promptName"
              value={promptName}
              onChange={(e) => setPromptName(e.target.value)}
              placeholder="e.g., Translation Quality Check"
              className="border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]"
              required
              disabled={isSubmitting}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="promptContent" className="text-sm font-medium">
              Prompt Content *
            </Label>
            <Textarea
              id="promptContent"
              value={promptContent}
              onChange={(e) => setPromptContent(e.target.value)}
              placeholder="Enter your prompt content here..."
              rows={6}
              className="border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083] resize-none"
              required
              disabled={isSubmitting}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="jsonOutput" className="text-sm font-medium">
              JSON Output
            </Label>
            <Textarea
              id="jsonOutput"
              value={JSON.stringify({
                name: promptName || "",
                content: promptContent || "",
                modelName: prompt?.modelNames?.[0] || "",
                id: prompt?.id || "",
                createdAt: prompt?.lastUpdated ? formatDate(prompt.lastUpdated) : "",
                updatedAt: new Date().toISOString(),
              }, null, 2)}
              readOnly
              rows={8}
              className="border-gray-200 bg-gray-50 text-gray-700 font-mono text-xs resize-none cursor-not-allowed"
            />
          </div>

          <div className="flex justify-end gap-2 pt-4">
            <Button type="button" variant="outline" onClick={handleClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={!promptName.trim() || !promptContent.trim() || isSubmitting}
              className="bg-[#35b083] hover:bg-[#2d9970]"
            >
              {isSubmitting ? "Saving..." : "Save Changes"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

