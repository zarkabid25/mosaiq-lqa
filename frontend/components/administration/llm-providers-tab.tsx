"use client"

import { useState, useEffect } from "react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Trash2 } from "lucide-react"
import { CreateLLMProviderModal } from "./modals/create-llm-provider-modal"
import { DeleteLLMProviderModal } from "./modals/delete-llm-provider-modal"
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { AiProvider } from "@/services/jobService"
import { useAiProviders } from "@/reactQuery/hooks/useAiProviders"
import { AdministrationProvidersSkeleton } from "@/components/pages/sidebar-page-skeletons"

// Types for LLM Provider (UI State)
export interface LLMProvider {
  id: string
  providerName: string // Display name (e.g., "OpenAI")
  providerValue: string // API value (e.g., "openai")
  modelNames: string[]
  apiKey?: string
}

interface LLMProvidersTabProps {
  createModalOpen?: boolean
  onCloseCreateModal?: () => void
}

const actionButtonClass =
  "flex h-7 w-7 items-center justify-center rounded-lg bg-transparent text-[#344054] transition-colors duration-150 hover:bg-white"

const tooltipClass =
  "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"

export function LLMProvidersTab({ createModalOpen: externalCreateModalOpen, onCloseCreateModal }: LLMProvidersTabProps = {}) {
  const [providers, setProviders] = useState<LLMProvider[]>([])
  const [internalCreateModalOpen, setInternalCreateModalOpen] = useState(false)
  const [deleteModalOpen, setDeleteModalOpen] = useState(false)
  const [selectedProvider, setSelectedProvider] = useState<LLMProvider | null>(null)
  
  // Use external modal state if provided, otherwise use internal state
  const createModalOpen = externalCreateModalOpen !== undefined ? externalCreateModalOpen : internalCreateModalOpen

  const { data: apiResponse, isLoading, error } = useAiProviders()

  useEffect(() => {
    if (apiResponse?.success && apiResponse.data) {
      const mappedProviders: LLMProvider[] = apiResponse.data.map((apiProvider: AiProvider) => ({
        id: String(apiProvider.id),
        providerName: apiProvider.provider_display || apiProvider.provider,
        providerValue: apiProvider.provider, // Store the API value
        modelNames: apiProvider.models || [],
        apiKey: "" // API key is not returned in list
      }))
      setProviders(mappedProviders)
    }
  }, [apiResponse])

  const handleCloseCreateModal = () => {
    if (externalCreateModalOpen !== undefined && onCloseCreateModal) {
      onCloseCreateModal()
    } else {
      setInternalCreateModalOpen(false)
    }
  }

  const handleDelete = (provider: LLMProvider) => {
    setSelectedProvider(provider)
    setDeleteModalOpen(true)
  }

  if (isLoading) {
    return <AdministrationProvidersSkeleton />
  }

  if (error) {
    return <div className="text-center py-8 text-red-500">An error occurred while fetching providers</div>
  }

  return (
    <TooltipProvider>
      <div className="space-y-4">
        <div
          className="overflow-hidden rounded-xl bg-white"
          style={{
            border: "1px solid rgba(28, 51, 84, 0.06)",
            boxShadow: "0 1px 2px rgba(8, 31, 64, 0.02)",
          }}
        >
          <div className="overflow-x-auto">
            <table className="w-full" style={{ borderCollapse: "collapse" }}>
              <thead>
                <tr
                  className="bg-[#F7F8F9]"
                  style={{ borderBottom: "1px solid rgba(28,51,84,0.06)", height: 44 }}
                >
                <th
                  className="px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                >
                  Provider Name
                </th>
                <th
                  className="px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                >
                  Model Name(s)
                </th>
                <th
                  className="w-20 px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                />
              </tr>
            </thead>
            <tbody>
              {providers.length === 0 ? (
                <tr>
                  <td colSpan={3} className="px-5 py-12 text-center text-sm text-[rgba(8,31,64,0.6)]">
                    No providers found. Click "Create Provider" to add one.
                  </td>
                </tr>
              ) : (
                providers.map((provider) => (
                  <tr
                    key={provider.id}
                    className="group transition-colors duration-150"
                    style={{ borderBottom: "1px solid rgba(8,31,64,0.06)" }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = "rgba(31, 170, 115, 0.04)"
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.backgroundColor = ""
                    }}
                  >
                    <td className="px-5 py-3">
                      <span className="text-[13px] font-medium text-[#081F40]">{provider.providerName}</span>
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex flex-wrap gap-2">
                        {provider.modelNames.map((model, index) => (
                          <Badge
                            key={index}
                            variant="outline"
                            className="rounded-full border border-[#E4E7EC] bg-[#F7F8F9] px-2.5 py-1 text-xs font-medium text-[#344054]"
                          >
                            {model}
                          </Badge>
                        ))}
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1 opacity-0 transition-opacity duration-150 group-hover:opacity-100">
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <button
                              onClick={() => handleDelete(provider)}
                              className={actionButtonClass}
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </TooltipTrigger>
                          <TooltipContent side="top" sideOffset={8} className={tooltipClass}>
                            Delete
                            <TooltipArrow className="fill-[#262626]" />
                          </TooltipContent>
                        </Tooltip>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          </div>
        </div>

        {/* Modals */}
        <CreateLLMProviderModal
          isOpen={createModalOpen}
          onClose={handleCloseCreateModal}
        />

        <DeleteLLMProviderModal
          isOpen={deleteModalOpen}
          onClose={() => {
            setDeleteModalOpen(false)
            setSelectedProvider(null)
          }}
          provider={selectedProvider}
        />
      </div>
    </TooltipProvider>
  )
}
