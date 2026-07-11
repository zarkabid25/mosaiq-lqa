"use client"

import { useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useAiProviderChoices } from "@/reactQuery/hooks/useAiProviderChoices"
import { useCreateAiProvider } from "@/reactQuery/hooks/useCreateAiProvider"
import { toast } from "@/lib/toast"

function normalizeAiLabel(message: string) {
  return message.replace(/\bai\b/g, "AI")
}

function getProviderErrorMessage(error: any) {
  const providerErrors = error?.payload?.errors?.provider ?? error?.errors?.provider
  if (Array.isArray(providerErrors) && providerErrors[0]) {
    return normalizeAiLabel(providerErrors[0])
  }

  if (typeof error?.payload?.message === "string") {
    return normalizeAiLabel(error.payload.message)
  }

  if (typeof error?.message === "string") {
    return normalizeAiLabel(error.message)
  }

  return "Failed to create AI provider"
}

interface CreateLLMProviderModalProps {
  isOpen: boolean
  onClose: () => void
}

export function CreateLLMProviderModal({ isOpen, onClose }: CreateLLMProviderModalProps) {
  const [providerName, setProviderName] = useState("")
  const [apiKey, setApiKey] = useState("")
  const [apiBaseUrl, setApiBaseUrl] = useState("")

  // Fetch provider choices
  const { data: providerChoicesData, isLoading: isProvidersLoading } = useAiProviderChoices()

  // Create provider mutation
  const createProviderMutation = useCreateAiProvider()

  const providerOptions = providerChoicesData?.data || []

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!providerName.trim() || !apiKey.trim()) return

    try {
      // Construct payload according to new API specification
      const payload: {
        provider: string;
        api_key: string;
        api_base_url?: string;
      } = {
        provider: providerName.trim(),
        api_key: apiKey.trim(),
      }

      // Only include api_base_url if provided
      if (apiBaseUrl.trim()) {
        payload.api_base_url = apiBaseUrl.trim()
      }

      const response = await createProviderMutation.mutateAsync(payload)

      if (response && typeof response === "object" && response.success === false) {
        toast.success(getProviderErrorMessage(response))
        return
      }

      toast.success("AI Provider created successfully")

      // Reset form and close modal
      setProviderName("")
      setApiKey("")
      setApiBaseUrl("")
      onClose()
    } catch (error: any) {
      console.error("Error creating provider:", error)
      toast.success(getProviderErrorMessage(error))
    }
  }

  const handleClose = () => {
    if (!createProviderMutation.isPending) {
      setProviderName("")
      setApiKey("")
      setApiBaseUrl("")
      onClose()
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Add New Provider</DialogTitle>
          <DialogDescription>Fill in all the details to create a new provider.</DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="providerName" className="text-sm font-medium">
              Provider *
            </Label>
            <Select 
              value={providerName} 
              onValueChange={(value) => {
                setProviderName(value)
              }} 
              required
              disabled={isProvidersLoading || createProviderMutation.isPending}
            >
              <SelectTrigger className="border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]">
                <SelectValue placeholder={isProvidersLoading ? "Loading providers..." : "Select a provider"} />
              </SelectTrigger>
              <SelectContent>
                {providerOptions.map((provider) => (
                  <SelectItem key={provider.value} value={provider.value}>
                    {provider.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="apiKey" className="text-sm font-medium">
              API Key *
            </Label>
            <Input
              id="apiKey"
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Enter your API key"
              className="border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]"
              required
              disabled={createProviderMutation.isPending}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="apiBaseUrl" className="text-sm font-medium">
              API Base URL <span className="text-gray-400 text-xs">(Optional)</span>
            </Label>
            <Input
              id="apiBaseUrl"
              type="text"
              value={apiBaseUrl}
              onChange={(e) => setApiBaseUrl(e.target.value)}
              placeholder="https://api.openai.com/v1"
              className="border-[#35b083]/30 focus:border-[#35b083] focus:outline-none focus:ring-2 focus:ring-[#35b083]"
              disabled={createProviderMutation.isPending}
            />
          </div>

          <div className="flex justify-end gap-2 pt-4">
            <Button type="button" variant="outline" onClick={handleClose} disabled={createProviderMutation.isPending}>
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={!providerName.trim() || !apiKey.trim() || createProviderMutation.isPending}
              className="bg-[#35b083] hover:bg-[#2d9970]"
            >
              {createProviderMutation.isPending ? "Saving..." : "Save"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
