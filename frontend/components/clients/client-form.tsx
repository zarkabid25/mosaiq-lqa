"use client"

import type React from "react"

import { useEffect, useRef, useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"

interface Client {
  id?: string
  name: string
  industry: string
  email: string
}

interface ClientFormProps {
  isOpen: boolean
  onClose: () => void
  onSubmit: (client: Client) => void
  client?: Client | null
}

const industries = [
  "Technology",
  "Healthcare",
  "Finance",
  "Manufacturing",
  "Retail",
  "Education",
  "Government",
  "Non-profit",
  "Media & Entertainment",
  "Automotive",
  "Real Estate",
  "Legal",
  "Consulting",
  "Other",
]

export function ClientForm({ isOpen, onClose, onSubmit, client }: ClientFormProps) {
  const [formData, setFormData] = useState<Client>({
    name: client?.name || "",
    industry: client?.industry || "",
    email: client?.email || "",
  })
  const initialFormDataRef = useRef<Client>({
    name: client?.name || "",
    industry: client?.industry || "",
    email: client?.email || "",
  })

  useEffect(() => {
    const initialFormData = {
      name: client?.name || "",
      industry: client?.industry || "",
      email: client?.email || "",
    }

    initialFormDataRef.current = initialFormData
    setFormData(initialFormData)
  }, [client])

  const hasChanges =
    !client ||
    formData.name.trim() !== initialFormDataRef.current.name.trim() ||
    formData.industry !== initialFormDataRef.current.industry ||
    formData.email.trim() !== initialFormDataRef.current.email.trim()

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (formData.name && formData.industry && formData.email) {
      onSubmit({ ...formData, id: client?.id })
      handleClose()
    }
  }

  const handleClose = () => {
    setFormData({ name: "", industry: "", email: "" })
    onClose()
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{client ? "Edit Client" : "Add New Client"}</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <Label htmlFor="name" className="text-sm font-medium">
              Client Name *
            </Label>
            <Input
              id="name"
              value={formData.name}
              onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              placeholder="Enter client name"
              className="mt-1 h-8 rounded-md"
              required
            />
          </div>

          <div>
            <Label htmlFor="industry" className="text-sm font-medium">
              Industry *
            </Label>
            <Select value={formData.industry} onValueChange={(value) => setFormData({ ...formData, industry: value })}>
              <SelectTrigger className="mt-1 h-8 rounded-md">
                <SelectValue placeholder="Select industry" />
              </SelectTrigger>
              <SelectContent>
                {industries.map((industry) => (
                  <SelectItem key={industry} value={industry}>
                    {industry}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div>
            <Label htmlFor="email" className="text-sm font-medium">
              Email *
            </Label>
            <Input
              id="email"
              type="email"
              value={formData.email}
              onChange={(e) => setFormData({ ...formData, email: e.target.value })}
              placeholder="Enter email address"
              className="mt-1 h-8 rounded-md"
              required
            />
          </div>

          <div className="flex justify-end gap-2 pt-4">
            <Button type="button" variant="outline" onClick={handleClose} className="h-8 rounded-md bg-transparent">
              Cancel
            </Button>
            <Button
              type="submit"
              className="bg-[#35b083] hover:bg-[#2d9970] h-8 rounded-md"
              disabled={!formData.name.trim() || !formData.industry || !formData.email.trim() || (client ? !hasChanges : false)}
            >
              {client ? "Update Client" : "Add Client"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
