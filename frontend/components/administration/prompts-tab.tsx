"use client"

import { useState } from "react"
import { Button } from "@/components/ui/button"
import { CreatePromptModal } from "./modals/create-prompt-modal"
import { EditPromptModal } from "./modals/edit-prompt-modal"
import { DeletePromptModal } from "./modals/delete-prompt-modal"
import { Tooltip, TooltipArrow, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

// Types for Prompt
export interface Prompt {
  id: string
  promptName: string
  modelNames: string[]
  promptContent: string
  lastUpdated: string
}

// Mock data - will be replaced with API calls later
const mockPrompts: Prompt[] = [
  {
    id: "1",
    promptName: "Translation Quality Check",
    modelNames: ["gpt-4"],
    promptContent: "Check the translation quality...",
    lastUpdated: "2025-11-20",
  },
  {
    id: "2",
    promptName: "Localization QA",
    modelNames: ["claude-3-opus"],
    promptContent: "Perform localization QA...",
    lastUpdated: "2025-11-18",
  },
]

const EditIcon = (props: any) => {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      focusable="false"
      height="1em"
      role="presentation"
      viewBox="0 0 20 20"
      width="1em"
      {...props}
    >
      <path
        d="M11.05 3.00002L4.20835 10.2417C3.95002 10.5167 3.70002 11.0584 3.65002 11.4334L3.34169 14.1334C3.23335 15.1084 3.93335 15.775 4.90002 15.6084L7.58335 15.15C7.95835 15.0834 8.48335 14.8084 8.74168 14.525L15.5834 7.28335C16.7667 6.03335 17.3 4.60835 15.4583 2.86668C13.625 1.14168 12.2334 1.75002 11.05 3.00002Z"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M9.90833 4.20831C10.2667 6.50831 12.1333 8.26665 14.45 8.49998"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
      <path
        d="M2.5 18.3333H17.5"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeMiterlimit={10}
        strokeWidth={1.5}
      />
    </svg>
  )
}

const formatDate = (dateString: string) => {
  const date = new Date(dateString)
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })
}

const actionButtonClass =
  "flex h-7 w-7 items-center justify-center rounded-lg bg-transparent text-[#344054] transition-colors duration-150 hover:bg-white"

const tooltipClass =
  "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"

export function PromptsTab() {
  const [prompts, setPrompts] = useState<Prompt[]>(mockPrompts)
  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [editModalOpen, setEditModalOpen] = useState(false)
  const [deleteModalOpen, setDeleteModalOpen] = useState(false)
  const [selectedPrompt, setSelectedPrompt] = useState<Prompt | null>(null)

  const handleCreate = (data: { promptName: string; modelNames: string[]; promptContent: string }) => {
    const newPrompt: Prompt = {
      id: Date.now().toString(),
      promptName: data.promptName,
      modelNames: data.modelNames,
      promptContent: data.promptContent,
      lastUpdated: new Date().toISOString().split("T")[0],
    }
    setPrompts([...prompts, newPrompt])
    setCreateModalOpen(false)
  }

  const handleEdit = (prompt: Prompt) => {
    setSelectedPrompt(prompt)
    setEditModalOpen(true)
  }

  const handleUpdate = (data: { promptName: string; modelNames: string[]; promptContent: string }) => {
    if (!selectedPrompt) return
    setPrompts(
      prompts.map((p) =>
        p.id === selectedPrompt.id
          ? {
              ...p,
              promptName: data.promptName,
              modelNames: data.modelNames,
              promptContent: data.promptContent,
              lastUpdated: new Date().toISOString().split("T")[0],
            }
          : p
      )
    )
    setEditModalOpen(false)
    setSelectedPrompt(null)
  }

  const handleDelete = (prompt: Prompt) => {
    setSelectedPrompt(prompt)
    setDeleteModalOpen(true)
  }

  const handleConfirmDelete = () => {
    if (!selectedPrompt) return
    setPrompts(prompts.filter((p) => p.id !== selectedPrompt.id))
    setDeleteModalOpen(false)
    setSelectedPrompt(null)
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
              <tr className="bg-[#F7F8F9]" style={{ borderBottom: "1px solid rgba(28,51,84,0.06)", height: 44 }}>
                <th
                  className="px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                >
                  Prompt Name
                </th>
                <th
                  className="px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                >
                  Prompts
                </th>
                <th
                  className="px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                >
                  Last Updated
                </th>
                <th
                  className="w-20 px-5 text-left"
                  style={{ paddingTop: 12, paddingBottom: 12, fontFamily: "Inter, sans-serif", fontWeight: 500, fontSize: 12, lineHeight: 1.21, letterSpacing: "0.04em", textTransform: "uppercase", color: "rgba(8, 31, 64, 0.7)" }}
                />
              </tr>
            </thead>
            <tbody>
              {prompts.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-12 text-center text-sm text-[rgba(8,31,64,0.6)]">
                    No prompts found.
                  </td>
                </tr>
              ) : (
                prompts.map((prompt) => (
                  <tr
                    key={prompt.id}
                    className="group transition-colors duration-150"
                    style={{ borderBottom: "1px solid rgba(8,31,64,0.06)" }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = "rgba(31, 170, 115, 0.04)"
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.backgroundColor = ""
                    }}
                  >
                    <td className="px-5 py-3 whitespace-nowrap">
                      <span className="text-[13px] font-medium text-[#081F40]">{prompt.promptName}</span>
                    </td>
                    <td className="px-5 py-3">
                      <div className="max-w-md">
                        <span className="block truncate text-[13px] text-[#081F40]" title={prompt.promptContent}>
                          {prompt.promptContent}
                        </span>
                      </div>
                    </td>
                    <td className="px-5 py-3 whitespace-nowrap">
                      <span className="text-[13px] text-[#081F40]">{formatDate(prompt.lastUpdated)}</span>
                    </td>
                    <td className="px-5 py-3 whitespace-nowrap">
                      <div className="flex items-center justify-end gap-1 opacity-0 transition-opacity duration-150 group-hover:opacity-100">
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <button
                              onClick={() => handleEdit(prompt)}
                              className={actionButtonClass}
                            >
                              <EditIcon className="h-4 w-4" />
                            </button>
                          </TooltipTrigger>
                          <TooltipContent side="top" sideOffset={8} className={tooltipClass}>
                            Edit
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
        <CreatePromptModal
          isOpen={createModalOpen}
          onClose={() => setCreateModalOpen(false)}
          onSubmit={handleCreate}
        />

        <EditPromptModal
          isOpen={editModalOpen}
          onClose={() => {
            setEditModalOpen(false)
            setSelectedPrompt(null)
          }}
          onSubmit={handleUpdate}
          prompt={selectedPrompt}
        />

        <DeletePromptModal
          isOpen={deleteModalOpen}
          onClose={() => {
            setDeleteModalOpen(false)
            setSelectedPrompt(null)
          }}
          onConfirm={handleConfirmDelete}
          prompt={selectedPrompt}
        />
      </div>
    </TooltipProvider>
  )
}

