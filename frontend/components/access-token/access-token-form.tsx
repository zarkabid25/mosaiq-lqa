"use client"

import type React from "react"

import { useEffect, useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { AccessToken } from "@/components/access-token/types"

export interface AccessTokenFormValues {
  name: string
  description: string
}

interface AccessTokenFormProps {
  isOpen: boolean
  onClose: () => void
  onSubmit: (values: AccessTokenFormValues) => void
  token?: AccessToken | null
}

const inputClassName =
  "mt-1 h-9 rounded-md border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]"

export function AccessTokenForm({ isOpen, onClose, onSubmit, token }: AccessTokenFormProps) {
  const isEditing = !!token
  const [name, setName] = useState("")
  const [description, setDescription] = useState("")

  useEffect(() => {
    if (isOpen) {
      setName(token?.name ?? "")
      setDescription(token?.description ?? "")
    }
  }, [isOpen, token])

  const handleClose = () => {
    setName("")
    setDescription("")
    onClose()
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      return
    }

    onSubmit({ name: name.trim(), description: description.trim() })
    setName("")
    setDescription("")
  }

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) {
          handleClose()
        }
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{isEditing ? "Edit access token" : "Create access token"}</DialogTitle>
        </DialogHeader>

        <form id="access-token-form" onSubmit={handleSubmit} className="space-y-4 pt-1">
          <div>
            <Label htmlFor="access-token-name" className="text-sm font-medium">
              Name *
            </Label>
            <Input
              id="access-token-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Enter name"
              className={inputClassName}
              autoFocus
              required
            />
          </div>

          <div>
            <Label htmlFor="access-token-description" className="text-sm font-medium">
              Description
            </Label>
            <Textarea
              id="access-token-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Enter description"
              className="mt-1 min-h-[88px] rounded-md border-[#35b083]/30 focus:border-[#35b083] focus-visible:ring-2 focus-visible:ring-[#35b083]"
            />
          </div>
        </form>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={handleClose} className="h-8 rounded-md bg-transparent">
            Cancel
          </Button>
          <Button
            type="submit"
            form="access-token-form"
            className="h-8 rounded-md bg-[#35b083] hover:bg-[#2d9970]"
            disabled={!name.trim()}
          >
            {isEditing ? "Save" : "Create"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
