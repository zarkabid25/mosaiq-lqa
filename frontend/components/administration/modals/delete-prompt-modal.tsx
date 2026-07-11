"use client"

import { Prompt } from "../prompts-tab"
import { ConfirmationModal } from "@/components/users/enhanced-users-table/confirmation-modal"

interface DeletePromptModalProps {
  isOpen: boolean
  onClose: () => void
  onConfirm: () => void
  prompt: Prompt | null
}

export function DeletePromptModal({ isOpen, onClose, onConfirm, prompt }: DeletePromptModalProps) {
  return (
    <ConfirmationModal
      isOpen={isOpen}
      onClose={onClose}
      onConfirm={onConfirm}
      title="Delete Prompt"
      message={`Are you sure you want to delete "${prompt?.promptName || ""}"? This action cannot be undone.`}
      confirmText="Delete"
      variant="danger"
    />
  )
}

