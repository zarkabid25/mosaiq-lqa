"use client"

import { LLMProvider } from "../llm-providers-tab"
import { useDeleteAiProvider } from "@/reactQuery/hooks/useDeleteAiProvider"
import { successNotify, errorNotify } from "@/components/CustomToaster"
import { ConfirmationModal } from "@/components/users/enhanced-users-table/confirmation-modal"

function normalizeAiLabel(message: string) {
  return message.replace(/\bai\b/g, "AI")
}

interface DeleteLLMProviderModalProps {
  isOpen: boolean
  onClose: () => void
  provider: LLMProvider | null
}

export function DeleteLLMProviderModal({
  isOpen,
  onClose,
  provider,
}: DeleteLLMProviderModalProps) {
  const deleteProviderMutation = useDeleteAiProvider()

  const handleConfirm = async () => {
    if (!provider) return

    try {
      await deleteProviderMutation.mutateAsync(Number(provider.id))
      
      successNotify("AI Provider deleted successfully")

      onClose()
    } catch (error: any) {
      console.error("Error deleting provider:", error)
      errorNotify(normalizeAiLabel(error?.message || "Failed to delete AI provider"))
    }
  }

  return (
    <ConfirmationModal
      isOpen={isOpen}
      onClose={() => {
        if (!deleteProviderMutation.isPending) {
          onClose()
        }
      }}
      onConfirm={handleConfirm}
      title="Delete Provider"
      message={`Are you sure you want to delete "${provider?.providerName || ""}"? This action cannot be undone.`}
      confirmText={deleteProviderMutation.isPending ? "Deleting..." : "Delete"}
      variant="danger"
    />
  )
}

