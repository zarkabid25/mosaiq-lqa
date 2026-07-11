"use client"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

interface SaveTemplateDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  templateName: string
  onTemplateNameChange: (value: string) => void
  onSave: () => void
  onCancel: () => void
  saving: boolean
  error?: string
  success?: boolean
  fileName?: string
  sourceHeader?: string
  targetHeader?: string
}

const glossarySaveSuccessMessage = "Glossary saved successfully during job creation term base step!"

export function SaveTemplateDialog({
  open,
  onOpenChange,
  templateName,
  onTemplateNameChange,
  onSave,
  onCancel,
  saving,
  error,
  success,
  fileName,
  sourceHeader,
  targetHeader
}: SaveTemplateDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Save Glossary</DialogTitle>
        </DialogHeader>
        {success ? (
          <div className="rounded-md border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700">
            {glossarySaveSuccessMessage}
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <Label className="text-sm font-medium">Glossary Name</Label>
              <Input
                value={templateName}
                onChange={(e) => onTemplateNameChange(e.target.value)}
                placeholder="Enter glossary name"
                className="mt-1 h-10 rounded-md"
              />
            </div>
            <div>
              <Label className="text-sm font-medium">Configuration Preview</Label>
              <div className="mt-1 rounded-md bg-gray-50 p-2 text-xs text-gray-600">
                <div>
                  <strong>File:</strong> {fileName}
                </div>
                <div>
                  <strong>Source:</strong> {sourceHeader}
                </div>
                <div>
                  <strong>Target:</strong> {targetHeader}
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={onCancel} className="h-8 rounded-md">
                Cancel
              </Button>
              <Button
                onClick={onSave}
                disabled={!templateName.trim() || saving}
                className="h-8 rounded-md bg-[#35b083] hover:bg-[#2d9970]"
              >
                {saving ? "Saving..." : "Save Glossary"}
              </Button>
            </div>
            {error && (
              <div className="mt-2 rounded border border-red-400 bg-red-50 px-4 py-2 text-xs text-red-700">
                {error}
              </div>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
