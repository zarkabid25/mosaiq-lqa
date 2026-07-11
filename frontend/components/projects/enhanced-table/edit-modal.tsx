"use client"

import type * as React from "react"
import { useState, useEffect, useRef, useCallback, useMemo } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { MultiSelect } from "@/components/ui/multi-select"
import { Skeleton } from "@/components/ui/skeleton"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Command, CommandEmpty, CommandGroup, CommandItem, CommandList } from "@/components/ui/command"
import { ChevronDown, Loader2, X } from "lucide-react"
import { cn } from "@/lib/utils"
import { getLanguages, Language } from "@/services/langService"
import { updateProject, UpdateProjectPayload } from "@/services/projectService"
import { projectToast } from "@/lib/project-toast"

interface EditModalProps {
  isOpen: boolean
  onClose: () => void
  onSave: (data: any) => void
  data: any
}

const overlayShadow =
  "0px 3px 6px 0px rgba(0, 0, 0, 0.04), 0px 10px 10px 0px rgba(0, 0, 0, 0.04), 0px 23px 14px 0px rgba(0, 0, 0, 0.02), 0px 41px 16px 0px rgba(0, 0, 0, 0.01), 0px 64px 18px 0px rgba(0, 0, 0, 0)"

const dropdownShadow =
  "0px 4px 10px 0px rgba(0, 0, 0, 0.03), 0px 18px 18px 0px rgba(0, 0, 0, 0.03), 0px 40px 24px 0px rgba(0, 0, 0, 0.02), 0px 71px 28px 0px rgba(0, 0, 0, 0.01), 0px 111px 31px 0px rgba(0, 0, 0, 0)"

export function EditModal({ isOpen, onClose, onSave, data }: EditModalProps) {
  const [languages, setLanguages] = useState<Language[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [sourceLanguageOpen, setSourceLanguageOpen] = useState(false)
  const [sourceLanguageSearch, setSourceLanguageSearch] = useState("")
  const [targetLanguageSearch, setTargetLanguageSearch] = useState("")
  const [isSearching, setIsSearching] = useState(false)
  const [searchTimeout, setSearchTimeout] = useState<NodeJS.Timeout | null>(null)
  const [sourceLanguagePage, setSourceLanguagePage] = useState(1)
  const [hasMoreSourceLanguages, setHasMoreSourceLanguages] = useState(true)
  const [isLoadingMore, setIsLoadingMore] = useState(false)
  const sourceLanguageScrollRef = useRef<HTMLDivElement>(null)
  const initialFormDataRef = useRef({
    name: "",
    sourceLanguage: "",
    targetLanguages: [] as string[],
  })
  const [formData, setFormData] = useState({
    name: "",
    sourceLanguage: "",
    targetLanguages: [] as string[],
  })

  useEffect(() => {
    if (isOpen && data) {
      const project = data as any
      const sourceLangId = project?.source_languages?.[0]?.id?.toString() ?? ""
      const targetLanguageIds = (project?.target_languages ?? []).map((lang: any) => lang.id.toString())

      const nextFormData = {
        name: project?.project_name ?? "",
        sourceLanguage: sourceLangId,
        targetLanguages: targetLanguageIds,
      }

      initialFormDataRef.current = nextFormData
      setFormData(nextFormData)
    }
  }, [isOpen, data?.id])

  const fetchLanguages = async (searchQuery = "", page = 1, append = false) => {
    try {
      if (!append) {
        setIsSearching(true)
      } else {
        setIsLoadingMore(true)
      }

      const langData = await getLanguages(searchQuery, page, 20)
      let fetchedLanguages = langData?.data || []

      if (data) {
        const projectSourceLanguages = ((data as any).source_languages || []) as Language[]
        const projectTargetLanguages = ((data as any).target_languages || []) as Language[]

        if (append) {
          setLanguages((prev) => {
            const existingIds = new Set(prev.map((lang) => lang.id))
            const mergedFetched = fetchedLanguages.filter((lang) => !existingIds.has(lang.id))
            const projectExtras = [...projectSourceLanguages, ...projectTargetLanguages].filter(
              (lang: Language) => lang && !existingIds.has(lang.id) && !mergedFetched.some((item) => item.id === lang.id)
            )
            return [...prev, ...mergedFetched, ...projectExtras]
          })
        } else {
          const existingIds = new Set(fetchedLanguages.map((lang) => lang.id))
          const extraLanguages = [...projectSourceLanguages, ...projectTargetLanguages].filter(
            (lang: Language) => lang && !existingIds.has(lang.id)
          )
          fetchedLanguages = [...fetchedLanguages, ...extraLanguages]
          setLanguages(fetchedLanguages)
        }
      } else if (append) {
        setLanguages((prev) => {
          const existingIds = new Set(prev.map((lang) => lang.id))
          const mergedFetched = fetchedLanguages.filter((lang) => !existingIds.has(lang.id))
          return [...prev, ...mergedFetched]
        })
      } else {
        setLanguages(fetchedLanguages)
      }

      setHasMoreSourceLanguages(langData?.pagination?.has_next || false)
    } catch (error) {
      console.error("Error fetching languages:", error)
    } finally {
      setIsSearching(false)
      setIsLoadingMore(false)
    }
  }

  const searchLanguages = async (searchQuery: string) => {
    setSourceLanguageSearch(searchQuery)
    setSourceLanguagePage(1)
    if (searchTimeout) clearTimeout(searchTimeout)
    const timeout = setTimeout(() => {
      fetchLanguages(searchQuery, 1, false)
    }, 300)
    setSearchTimeout(timeout)
  }

  const handleSourceLanguageScroll = useCallback(
    (e: React.UIEvent<HTMLDivElement>) => {
      const target = e.currentTarget
      const scrollPercentage = (target.scrollTop + target.clientHeight) / target.scrollHeight
      if (scrollPercentage <= 0.8 || isLoadingMore || !hasMoreSourceLanguages) return

      const nextPage = sourceLanguagePage + 1
      setSourceLanguagePage(nextPage)
      fetchLanguages(sourceLanguageSearch, nextPage, true)
    },
    [hasMoreSourceLanguages, isLoadingMore, sourceLanguagePage, sourceLanguageSearch]
  )

  useEffect(() => {
    if (!isOpen) return

    const loadData = async () => {
      setIsLoading(true)
      setSourceLanguagePage(1)
      await fetchLanguages("", 1, false)
      setIsLoading(false)
    }

    loadData()
  }, [isOpen, data?.id])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!data?.id) return

    setIsSubmitting(true)
    try {
      const payload: UpdateProjectPayload = {
        project_name: formData.name,
        source_languages: formData.sourceLanguage ? [parseInt(formData.sourceLanguage, 10)] : undefined,
        target_languages: formData.targetLanguages.map((lang: string) => parseInt(lang, 10)),
      }

      const response = await updateProject(Number(data.id), payload)
      if (response.success) {
        onSave(response.data)
        projectToast.updated()
        onClose()
      } else {
        projectToast.error(response.message || "Failed to update project")
      }
    } catch (error: any) {
      projectToast.error(error?.message || "Failed to update project")
    } finally {
      setIsSubmitting(false)
    }
  }

  const isFormValid = formData.name && formData.sourceLanguage && formData.targetLanguages.length > 0
  const hasChanges = useMemo(() => {
    const normalize = (values: string[]) =>
      [...values].map(String).sort((a, b) => Number(a) - Number(b)).join(",")

    const current = {
      name: formData.name.trim(),
      sourceLanguage: formData.sourceLanguage,
      targetLanguages: normalize(formData.targetLanguages),
    }

    const initial = {
      name: initialFormDataRef.current.name.trim(),
      sourceLanguage: initialFormDataRef.current.sourceLanguage,
      targetLanguages: normalize(initialFormDataRef.current.targetLanguages),
    }

    return (
      current.name !== initial.name ||
      current.sourceLanguage !== initial.sourceLanguage ||
      current.targetLanguages !== initial.targetLanguages
    )
  }, [formData])
  const clientLabel =
    data?.client_name ||
    data?.client?.name ||
    data?.client?.user_info?.display_name ||
    (data?.client?.user_info?.first_name && data?.client?.user_info?.last_name
      ? `${data.client.user_info.first_name} ${data.client.user_info.last_name}`
      : "N/A")

  return (
    <Dialog open={isOpen} onOpenChange={onClose}>
      <DialogContent
        hideClose
        className="w-[400px] max-w-[400px] overflow-hidden rounded-[14px] p-0 gap-0"
        style={{ background: "#FFFFFF", border: "1px solid #ECECEE", boxShadow: overlayShadow }}
        onInteractOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={(e) => e.preventDefault()}
      >
        <DialogHeader className="flex h-[50px] flex-row items-center justify-between border-b border-[#F0F2F4] px-5 py-0">
          <DialogTitle className="text-[15px] font-semibold leading-none text-[#081F40]" style={{ fontFamily: "Inter, sans-serif" }}>
            Edit project
          </DialogTitle>
          <button type="button" onClick={onClose} className="flex h-5 w-5 items-center justify-center text-[#081F40]" aria-label="Close">
            <X className="h-5 w-5" strokeWidth={1.75} />
          </button>
        </DialogHeader>

        <div className="max-h-[calc(90vh-50px)] overflow-y-auto">
          {isLoading ? (
            <div className="space-y-6 px-5 py-5">
              <div className="space-y-4">
                <div className="space-y-2">
                  <Skeleton className="h-4 w-24" />
                  <Skeleton className="h-9 w-full" />
                </div>
                <div className="space-y-2">
                  <Skeleton className="h-4 w-16" />
                  <Skeleton className="h-9 w-full" />
                </div>
                <div className="space-y-2">
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="h-9 w-full" />
                </div>
                <div className="space-y-2">
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="h-20 w-full" />
                </div>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="flex flex-col">
              <div className="flex flex-col gap-6 px-5 py-5">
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
                  <Input
                    id="client"
                    value={clientLabel}
                    disabled
                    readOnly
                    className="h-9 rounded-[8px] border border-[#ECECEE] bg-[#FAFBFB] px-[10px] py-2 text-[13px] text-[rgba(8,31,64,0.5)]"
                    style={{ fontFamily: "Inter, sans-serif" }}
                  />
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
                              const selectedLang = languages.find((lang) => lang.id.toString() === formData.sourceLanguage)
                              return selectedLang ? `${selectedLang.code.toUpperCase()} – ${selectedLang.name}` : "Select"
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
                        <CommandList
                          ref={sourceLanguageScrollRef}
                          className="max-h-[144px] overflow-y-auto"
                          onScroll={handleSourceLanguageScroll}
                        >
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
                            {isLoadingMore ? (
                              <div className="flex items-center justify-center p-2">
                                <span className="mr-2">
                                  <Loader2 className="h-4 w-4 animate-spin text-gray-500" />
                                </span>
                                <span className="text-sm text-gray-500">Loading more...</span>
                              </div>
                            ) : null}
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
                    searchable={false}
                    className="min-w-0 w-full"
                    options={languages.map((lang) => ({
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
                      setTargetLanguageSearch("")
                    }}
                    placeholder="Select"
                  />
                </div>
              </div>

              <div className="flex h-[56px] items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
                <Button
                  type="button"
                  variant="outline"
                  onClick={onClose}
                  disabled={isSubmitting}
                  className="h-[34px] rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-[#384A65] shadow-none hover:bg-[#FAFBFB]"
                  style={{ fontFamily: "Inter, sans-serif" }}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={isSubmitting || !isFormValid || !hasChanges}
                  className="h-[34px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-2 text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1FAA73]"
                  style={{ fontFamily: "Inter, sans-serif" }}
                >
                  {isSubmitting ? (
                    <>
                      <div className="mr-2 h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                      Updating...
                    </>
                  ) : (
                    "Update project"
                  )}
                </Button>
              </div>
            </form>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
