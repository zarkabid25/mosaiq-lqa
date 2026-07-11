"use client"

import type * as React from "react"
import { useState, useEffect, useRef, useCallback } from "react"
import { useRouter } from "next/navigation"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Loader2, ChevronDown, X, FileText, AudioLines } from "lucide-react"
import { cn } from "@/lib/utils"
import { MultiSelect } from "@/components/ui/multi-select"
import { getLanguages, Language } from "@/services/langService"
import { useCreateProject } from "@/reactQuery/hooks/useCreateProject"
import { getClients, Client } from "@/services/clientService"
import { projectToast } from "@/lib/project-toast"
import { PROJECT_TYPE } from "@/types/projects"

interface NewProjectDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  existingProjects?: Array<{ name: string }>
  presetClient?: { id: number; name: string } | null
}

const overlayShadow =
  "0px 3px 6px 0px rgba(0, 0, 0, 0.04), 0px 10px 10px 0px rgba(0, 0, 0, 0.04), 0px 23px 14px 0px rgba(0, 0, 0, 0.02), 0px 41px 16px 0px rgba(0, 0, 0, 0.01), 0px 64px 18px 0px rgba(0, 0, 0, 0)"

const dropdownShadow =
  "0px 4px 10px 0px rgba(0, 0, 0, 0.03), 0px 18px 18px 0px rgba(0, 0, 0, 0.03), 0px 40px 24px 0px rgba(0, 0, 0, 0.02), 0px 71px 28px 0px rgba(0, 0, 0, 0.01), 0px 111px 31px 0px rgba(0, 0, 0, 0)"

export function NewProjectDialog({ open, onOpenChange, existingProjects = [], presetClient = null }: NewProjectDialogProps) {
  const router = useRouter()

  const [languages, setLanguages] = useState<Language[]>([])
  const [targetLanguages, setTargetLanguages] = useState<Language[]>([])
  const [selectedTargetLanguageObjects, setSelectedTargetLanguageObjects] = useState<Language[]>([])
  const [clients, setClients] = useState<Client[]>([])
  const [selectedClient, setSelectedClient] = useState<Client | null>(null)
  const [sourceLanguageOpen, setSourceLanguageOpen] = useState(false)
  const [clientOpen, setClientOpen] = useState(false)
  const [sourceLanguageSearch, setSourceLanguageSearch] = useState("")
  const [targetLanguageSearch, setTargetLanguageSearch] = useState("")
  const [clientSearch, setClientSearch] = useState("")
  const [isSearching, setIsSearching] = useState(false)
  const [searchTimeout, setSearchTimeout] = useState<NodeJS.Timeout | null>(null)
  const [sourceLanguagePage, setSourceLanguagePage] = useState(1)
  const [targetLanguagePage, setTargetLanguagePage] = useState(1)
  const [clientPage, setClientPage] = useState(1)
  const [hasMoreSourceLanguages, setHasMoreSourceLanguages] = useState(true)
  const [hasMoreTargetLanguages, setHasMoreTargetLanguages] = useState(true)
  const [hasMoreClients, setHasMoreClients] = useState(true)
  const [isLoadingMore, setIsLoadingMore] = useState(false)
  const clientScrollRef = useRef<HTMLDivElement>(null)

  const [formData, setFormData] = useState({
    name: "",
    client: "",
    sourceLanguage: "",
    targetLanguages: [] as string[],
    workflow: "hidl" as "hidl" | "mqm",
  })
  const [isSubmitting, setIsSubmitting] = useState(false)

  const fetchLanguages = async (searchQuery = "", type: "source" | "target" = "source", page = 1, append = false) => {
    try {
      if (!append) {
        setIsSearching(true)
      } else {
        setIsLoadingMore(true)
      }

      const langData = await getLanguages(searchQuery, page, 20)

      if (type === "source") {
        if (append) {
          setLanguages((prev) => {
            const existingIds = new Set(prev.map((lang) => lang.id))
            const newLanguages = (langData?.data || []).filter((lang) => !existingIds.has(lang.id))
            return [...prev, ...newLanguages]
          })
        } else {
          const fetchedLanguages = langData?.data || []
          setLanguages((prev) => {
            const selectedId = formData.sourceLanguage ? parseInt(formData.sourceLanguage, 10) : null
            if (!selectedId) return fetchedLanguages

            const hasSelected = fetchedLanguages.some((lang) => lang.id === selectedId)
            if (hasSelected) return fetchedLanguages

            const existingSelected = prev.find((lang) => lang.id === selectedId)
            return existingSelected ? [...fetchedLanguages, existingSelected] : fetchedLanguages
          })
        }
        setHasMoreSourceLanguages(langData?.pagination?.has_next || false)
      } else {
        if (append) {
          setTargetLanguages((prev) => {
            const existingIds = new Set(prev.map((lang) => lang.id))
            const newLanguages = (langData?.data || []).filter((lang) => !existingIds.has(lang.id))
            return [...prev, ...newLanguages]
          })
        } else {
          const fetchedLanguages = langData?.data || []
          const fetchedIds = new Set(fetchedLanguages.map((lang) => lang.id))
          const selectedNotInFetched = selectedTargetLanguageObjects.filter((lang) => !fetchedIds.has(lang.id))
          setTargetLanguages([...fetchedLanguages, ...selectedNotInFetched])
        }
        setHasMoreTargetLanguages(langData?.pagination?.has_next || false)
      }
    } catch (error) {
      console.error("Error fetching languages:", error)
      if (!append) {
        if (type === "source") {
          setLanguages([])
        } else {
          setTargetLanguages([])
        }
      }
    } finally {
      setIsSearching(false)
      setIsLoadingMore(false)
    }
  }

  const fetchClients = async (searchQuery = "", page = 1, append = false) => {
    try {
      if (!append) {
        setIsSearching(true)
      } else {
        setIsLoadingMore(true)
      }

      const clientData = await getClients(searchQuery, page, 20)

      if (append) {
        setClients((prev) => {
          const existingIds = new Set(prev.map((client) => client.id))
          const newClients = (clientData?.data || []).filter((client) => !existingIds.has(client.id))
          return [...prev, ...newClients]
        })
      } else {
        setClients(clientData?.data || [])
      }

      setHasMoreClients(clientData?.pagination?.has_next || false)
    } catch (error) {
      console.error("Error fetching clients:", error)
      if (!append) setClients([])
    } finally {
      setIsSearching(false)
      setIsLoadingMore(false)
    }
  }

  const searchClients = (searchQuery: string) => {
    setClientSearch(searchQuery)
    setClientPage(1)

    if (searchTimeout) clearTimeout(searchTimeout)
    const timeout = setTimeout(() => {
      fetchClients(searchQuery, 1, false)
    }, 300)
    setSearchTimeout(timeout)
  }

  const searchLanguages = (searchQuery: string, type: "source" | "target") => {
    if (type === "source") {
      setSourceLanguageSearch(searchQuery)
      setSourceLanguagePage(1)
    } else {
      setTargetLanguageSearch(searchQuery)
      setTargetLanguagePage(1)
    }

    if (searchTimeout) clearTimeout(searchTimeout)
    const timeout = setTimeout(() => {
      fetchLanguages(searchQuery, type, 1, false)
    }, 300)
    setSearchTimeout(timeout)
  }

  const handleScroll = useCallback(
    (e: React.UIEvent<HTMLDivElement>, type: "source" | "target" | "client") => {
      const target = e.currentTarget
      const scrollPercentage = (target.scrollTop + target.clientHeight) / target.scrollHeight

      if (scrollPercentage <= 0.8 || isLoadingMore) return

      if (type === "source" && hasMoreSourceLanguages) {
        const nextPage = sourceLanguagePage + 1
        setSourceLanguagePage(nextPage)
        fetchLanguages(sourceLanguageSearch, "source", nextPage, true)
      } else if (type === "target" && hasMoreTargetLanguages) {
        const nextPage = targetLanguagePage + 1
        setTargetLanguagePage(nextPage)
        fetchLanguages(targetLanguageSearch, "target", nextPage, true)
      } else if (type === "client" && hasMoreClients) {
        const nextPage = clientPage + 1
        setClientPage(nextPage)
        fetchClients(clientSearch, nextPage, true)
      }
    },
    [
      clientPage,
      clientSearch,
      hasMoreClients,
      hasMoreSourceLanguages,
      hasMoreTargetLanguages,
      isLoadingMore,
      sourceLanguagePage,
      sourceLanguageSearch,
      targetLanguagePage,
      targetLanguageSearch,
    ]
  )

  useEffect(() => {
    if (!open) return
    if (languages.length === 0) fetchLanguages("", "source", 1, false)
    if (targetLanguages.length === 0) fetchLanguages("", "target", 1, false)
    if (presetClient) {
      const asClient = { id: presetClient.id, name: presetClient.name } as Client
      setSelectedClient(asClient)
      setFormData((prev) => ({ ...prev, client: String(presetClient.id) }))
    } else if (clients.length === 0) {
      fetchClients("", 1, false)
    }
  }, [open, presetClient])

  const { mutate: createProjectMutation, isPending: isCreating } = useCreateProject()

  const resetForm = () => {
    setFormData({
      name: "",
      client: "",
      sourceLanguage: "",
      targetLanguages: [],
      workflow: "hidl",
    })
    setSelectedTargetLanguageObjects([])
    setSelectedClient(null)
    setTargetLanguageSearch("")
    setSourceLanguageSearch("")
    setClientSearch("")
    setSourceLanguageOpen(false)
    setClientOpen(false)
  }

  const handleClose = () => {
    resetForm()
    onOpenChange(false)
  }

  const handleDialogOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) resetForm()
    onOpenChange(nextOpen)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    const isDuplicate = existingProjects.some(
      (project) => project?.name?.toLowerCase()?.trim() === formData.name?.toLowerCase()?.trim()
    )

    if (isDuplicate) {
      projectToast.error(`A project with the name "${formData.name}" already exists. Please choose a different name.`)
      return
    }

    setIsSubmitting(true)

    createProjectMutation(
      {
        project_name: formData.name,
        client: parseInt(formData.client, 10),
        source_languages: [parseInt(formData.sourceLanguage, 10)],
        target_languages: formData.targetLanguages.map((lang) => parseInt(lang, 10)),
        status: "active",
        project_type: formData.workflow === "mqm" ? PROJECT_TYPE.MQM_BOOKS : PROJECT_TYPE.NORMAL,
      },
      {
        onSuccess: (response) => {
          projectToast.created()
          resetForm()
          onOpenChange(false)
          if (response?.id) {
            router.push(`/projects/${response.id}`)
          }
        },
        onError: (error: any) => {
          const msg =
            error?.payload?.detail ||
            error?.payload?.message ||
            error?.message ||
            "Failed to create project. Please try again."
          projectToast.error(msg)
        },
        onSettled: () => {
          setIsSubmitting(false)
        },
      }
    )
  }

  const isFormValid = formData.name && formData.client && formData.sourceLanguage && formData.targetLanguages.length > 0

  return (
    <Dialog open={open} onOpenChange={handleDialogOpenChange}>
      <DialogContent
        hideClose
        className="flex max-h-[90vh] w-[400px] max-w-[400px] flex-col overflow-hidden rounded-[14px] p-0 gap-0"
        style={{ background: "#FFFFFF", border: "1px solid #ECECEE", boxShadow: overlayShadow }}
        onInteractOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={(e) => e.preventDefault()}
      >
        <DialogHeader className="flex h-[50px] shrink-0 flex-row items-center justify-between border-b border-[#F0F2F4] px-5 py-0">
          <DialogTitle className="text-[15px] font-semibold leading-none text-[#081F40]" style={{ fontFamily: "Inter, sans-serif" }}>
            Create project
          </DialogTitle>
          <button type="button" onClick={handleClose} className="flex h-5 w-5 items-center justify-center text-[#081F40]" aria-label="Close">
            <X className="h-5 w-5" strokeWidth={1.75} />
          </button>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-5 py-5">
            <div className="space-y-[6px]">
              <Label htmlFor="project-name" className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]" style={{ fontFamily: "Inter, sans-serif" }}>
                Project name*
              </Label>
              <Input
                id="project-name"
                value={formData.name}
                onChange={(e) => setFormData((prev) => ({ ...prev, name: e.target.value }))}
                placeholder="Enter project name"
                required
                className="h-9 rounded-[6px] border border-[#ECECEE] bg-white px-[10px] py-2 text-[13px] text-[#081F40] placeholder:text-[#818D9D] focus:border-[#ECECEE]"
                style={{ fontFamily: "Inter, sans-serif" }}
              />
            </div>

            <div className="space-y-[6px]">
              <Label htmlFor="client" className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]" style={{ fontFamily: "Inter, sans-serif" }}>
                Client*
              </Label>
              <Popover open={clientOpen} onOpenChange={presetClient ? () => {} : setClientOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={clientOpen}
                    disabled={!!presetClient}
                    className={cn(
                      "h-9 w-full justify-between rounded-[8px] border bg-[#FAFBFB] px-[10px] py-2 text-[13px] font-normal shadow-none hover:bg-[#FAFBFB]",
                      clientOpen ? "border-[#1FAA73]" : "border-[#ECECEE]",
                      presetClient && "cursor-not-allowed opacity-100 disabled:opacity-100"
                    )}
                    style={{ fontFamily: "Inter, sans-serif", color: formData.client ? "#081F40" : "#818D9D" }}
                  >
                    {formData.client ? selectedClient?.name ?? clients.find((client) => client.id.toString() === formData.client)?.name : "Select"}
                    {!presetClient && (
                      <ChevronDown className={cn("h-[14px] w-[14px] shrink-0 text-[#081F40] transition-transform", clientOpen && "rotate-180")} />
                    )}
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  align="start"
                  className="w-[var(--radix-popover-trigger-width)] rounded-[8px] border border-[#ECECEE] bg-white p-0"
                  style={{ zIndex: 9999, boxShadow: dropdownShadow }}
                  onWheel={(e) => e.stopPropagation()}
                >
                  <Command shouldFilter={false} className="rounded-[8px] bg-white">
                    <CommandInput
                      placeholder="Search client"
                      value={clientSearch}
                      onValueChange={searchClients}
                      className="h-9 border-b border-[#ECECEE] text-[13px]"
                    />
                    <CommandList ref={clientScrollRef} className="max-h-[144px] overflow-y-auto" onScroll={(e) => handleScroll(e, "client")}>
                      <CommandEmpty className="flex h-24 items-center justify-center py-0 text-[13px] text-[rgba(8,31,64,0.8)]">
                        {isSearching ? "Searching..." : "No client found."}
                      </CommandEmpty>
                      <CommandGroup className="p-1">
                        {clients.map((client) => (
                          <CommandItem
                            key={client.id}
                            value={client.name}
                            onSelect={() => {
                              setFormData((prev) => ({ ...prev, client: client.id.toString() }))
                              setSelectedClient(client)
                              setClientSearch("")
                              setClientPage(1)
                              fetchClients("", 1, false)
                              setClientOpen(false)
                            }}
                            className={cn(
                              "h-[34px] cursor-pointer rounded-none px-3 py-0 text-[13px] text-[rgba(8,31,64,0.8)] data-[selected=true]:bg-transparent",
                              formData.client === client.id.toString() && "bg-[rgba(31,170,115,0.06)]"
                            )}
                          >
                            {client.name}
                          </CommandItem>
                        ))}
                        {isLoadingMore && hasMoreClients ? (
                          <div className="flex items-center justify-center p-2">
                            <Loader2 className="h-4 w-4 animate-spin text-gray-500" />
                            <span className="ml-2 text-sm text-gray-500">Loading more...</span>
                          </div>
                        ) : null}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>

            <div className="space-y-[6px]">
              <Label htmlFor="source-language" className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]" style={{ fontFamily: "Inter, sans-serif" }}>
                Source language*
              </Label>
              <Popover open={sourceLanguageOpen} onOpenChange={setSourceLanguageOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={sourceLanguageOpen}
                    className={cn(
                      "h-9 w-full justify-between rounded-[8px] border bg-[#FAFBFB] px-[10px] py-2 text-[13px] font-normal shadow-none hover:bg-[#FAFBFB]",
                      sourceLanguageOpen ? "border-[#1FAA73]" : "border-[#ECECEE]"
                    )}
                    style={{ fontFamily: "Inter, sans-serif", color: formData.sourceLanguage ? "#081F40" : "#818D9D" }}
                  >
                    {formData.sourceLanguage
                      ? (() => {
                          const selected = languages.find((lang) => lang.id.toString() === formData.sourceLanguage)
                          return selected ? `${selected.code.toUpperCase()} – ${selected.name}` : "Select"
                        })()
                      : "Select"}
                    <ChevronDown className={cn("h-[14px] w-[14px] shrink-0 text-[#081F40] transition-transform", sourceLanguageOpen && "rotate-180")} />
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  align="start"
                  className="w-[360px] min-w-[var(--radix-popover-trigger-width)] rounded-[8px] border border-[#ECECEE] bg-white p-0"
                  style={{ zIndex: 9999, boxShadow: dropdownShadow }}
                  onWheel={(e) => e.stopPropagation()}
                >
                  <Command shouldFilter={false} className="rounded-[8px] bg-white">
                    <CommandInput
                      placeholder="Search source language..."
                      value={sourceLanguageSearch}
                      onValueChange={(value) => searchLanguages(value, "source")}
                      className="h-9 border-b border-[#ECECEE] text-[13px]"
                    />
                    <CommandList className="max-h-[144px] overflow-y-auto" onScroll={(e) => handleScroll(e, "source")}>
                      <CommandEmpty className="flex h-24 items-center justify-center py-0 text-[13px] text-[rgba(8,31,64,0.8)]">
                        {isSearching ? "Searching..." : "No language found."}
                      </CommandEmpty>
                      <CommandGroup className="p-1">
                        {languages.map((lang) => (
                          <CommandItem
                            key={lang.id}
                            value={lang.name}
                            onSelect={() => {
                              setFormData((prev) => ({ ...prev, sourceLanguage: lang.id.toString() }))
                              setSourceLanguageOpen(false)
                            }}
                            className={cn(
                              "flex h-[34px] cursor-pointer items-center gap-2 rounded-none px-3 py-0 text-[13px] data-[selected=true]:bg-transparent",
                              formData.sourceLanguage === lang.id.toString() && "bg-[rgba(31,170,115,0.06)]"
                            )}
                          >
                            <span
                              className="flex h-[21px] min-w-[32px] items-center justify-center rounded-[100px] border border-[rgba(28,51,84,0.02)] bg-[rgba(28,51,84,0.03)] px-2 text-[11px] font-medium uppercase text-[rgba(8,31,64,0.7)]"
                              style={{ fontFamily: "Inter, sans-serif" }}
                            >
                              {lang.code.toUpperCase()}
                            </span>
                            <span className="text-[13px] leading-[1.3] text-[rgba(8,31,64,0.8)]" style={{ fontFamily: "Roboto, sans-serif" }}>
                              {lang.name}
                            </span>
                          </CommandItem>
                        ))}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>

            <div className="space-y-[10px] rounded-[8px] border border-[#ECECEE] p-2">
              <Label htmlFor="target-languages" className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]" style={{ fontFamily: "Inter, sans-serif" }}>
                Target languages*
              </Label>
              <MultiSelect
                id="target-languages"
                badgeVariant="neutral"
                badgesBelow
                chevronDown
                className="min-w-0 w-full"
                options={targetLanguages.map((lang) => ({
                  value: lang.id.toString(),
                  badgeLabel: `${lang.code.toUpperCase()} – ${lang.name}`,
                  label: (
                    <div className="flex items-center gap-2">
                      <span
                        className="flex h-[21px] min-w-[32px] items-center justify-center rounded-[100px] border border-[rgba(28,51,84,0.02)] bg-[rgba(28,51,84,0.03)] px-2 text-[11px] font-medium uppercase text-[rgba(8,31,64,0.7)]"
                        style={{ fontFamily: "Inter, sans-serif" }}
                      >
                        {lang.code.toUpperCase()}
                      </span>
                      <span className="text-[13px] leading-[1.3] text-[rgba(8,31,64,0.8)]" style={{ fontFamily: "Roboto, sans-serif" }}>
                        {lang.name}
                      </span>
                    </div>
                  ),
                }))}
                value={formData.targetLanguages}
                onChange={(selected) => {
                  setFormData((prev) => ({ ...prev, targetLanguages: selected }))
                  const selectedIds = new Set(selected.map((id) => parseInt(id, 10)))
                  const currentSelectedIds = new Set(selectedTargetLanguageObjects.map((lang) => lang.id))
                  const newlySelected = targetLanguages.filter((lang) => selectedIds.has(lang.id) && !currentSelectedIds.has(lang.id))
                  const stillSelected = selectedTargetLanguageObjects.filter((lang) => selectedIds.has(lang.id))
                  setSelectedTargetLanguageObjects([...stillSelected, ...newlySelected])
                }}
                placeholder="Select"
                onSearch={(value) => searchLanguages(value, "target")}
                searchValue={targetLanguageSearch}
                onScroll={(e) => handleScroll(e, "target")}
                isLoading={isLoadingMore}
                hasMore={hasMoreTargetLanguages}
              />
            </div>

            <div className="space-y-[8px]">
              <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]" style={{ fontFamily: "Inter, sans-serif" }}>
                Workflow*
              </Label>
              <div className="flex flex-col gap-2">
                {[
                  {
                    id: "hidl" as const,
                    icon: FileText,
                    title: "Current HIDL process",
                    description: "Use current in-app workflow to review and resolve errors.",
                  },
                  {
                    id: "mqm" as const,
                    icon: AudioLines,
                    title: "MQM Audible AI",
                    description: "Use MQM Audible AI (external tool) to review and score errors.",
                  },
                ].map((option) => {
                  const selected = formData.workflow === option.id
                  const Icon = option.icon
                  return (
                    <button
                      key={option.id}
                      type="button"
                      onClick={() => setFormData((prev) => ({ ...prev, workflow: option.id }))}
                      className={cn(
                        "flex items-center gap-3 rounded-[8px] border bg-white p-2 text-left transition-colors",
                        selected
                          ? "border-[#1FAA73] bg-[rgba(31,170,115,0.04)]"
                          : "border-[#ECECEE] hover:border-[#D6D8DC]"
                      )}
                      style={{ fontFamily: "Inter, sans-serif" }}
                    >
                      <span
                        className={cn(
                          "flex h-9 w-9 shrink-0 items-center justify-center rounded-[6px] border",
                          selected
                            ? "border-[rgba(31,170,115,0.2)] bg-[rgba(31,170,115,0.08)] text-[#1FAA73]"
                            : "border-[#ECECEE] bg-[#FAFBFB] text-[#526279]"
                        )}
                      >
                        <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} />
                      </span>
                      <span className="flex min-w-0 flex-col gap-[2px]">
                        <span className="text-[13px] font-medium leading-[1.2] text-[#081F40]">
                          {option.title}
                        </span>
                        <span className="text-[12px] leading-[1.35] text-[#818D9D]">
                          {option.description}
                        </span>
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          <div className="flex h-[56px] shrink-0 items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
            <Button
              type="button"
              variant="outline"
              onClick={handleClose}
              disabled={isSubmitting}
              className="h-[34px] rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-[#384A65] shadow-none hover:bg-[#FAFBFB]"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={isSubmitting || isCreating || !isFormValid}
              className="h-[34px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-2 text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1FAA73] disabled:opacity-30"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              {isSubmitting || isCreating ? (
                <>
                  <div className="mr-2 h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  Creating...
                </>
              ) : (
                "Create"
              )}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
