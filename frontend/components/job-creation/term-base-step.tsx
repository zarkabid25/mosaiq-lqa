"use client"
import { useEffect, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { uploadTermBase, TermBaseUploadPayload, getTermBases, TermBase, updateTermBase } from "@/services/jobService"
import { useToast } from "@/hooks/use-toast"
import { createUploadProgressController } from "@/lib/upload-progress";
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import * as SelectPrimitive from "@radix-ui/react-select"
import { Check } from "lucide-react"
import { Switch } from "@/components/ui/switch"
import { readHeaders } from "./term-base"
import { FileText, Upload, X } from "lucide-react"
import { getUniqueStrings, shouldShowColumnMappingFields } from "@/lib/tabular-file"
import { cn } from "@/lib/utils"

interface TermBaseStepProps {
  data: {
    isActive: boolean
    file: File | null
    sourceHeader: string
    targetHeader: string
    headers: string[]
    selectedTemplate: string
    selectedTermBase?: string
    cutoffLength: number
    fuzzyLength: number
    uploadedFileId?: string | number
    customName?: string
    termBaseId?: number
    jobSourceLanguageId?: string | number
    jobTargetLanguageId?: string | number
  }
  onChange: (data: any) => void
  jobId: number
  projectId?: number
  project: {
    id: number
    project_name: string
    client: {
      id: number
      user_info: {
        id: number
        email: string
        first_name: string
        last_name: string
      }
      industry: string
    }
    source_languages: Array<{ id: number; name: string; code: string }>
    target_languages: Array<{ id: number; name: string; code: string }>
  }
}

// Mock saved term base templates
const mockTermBaseTemplates = [
  {
    id: "1",
    name: "Medical Terminology",
    description: "Comprehensive medical and pharmaceutical terms",
    createdAt: "2024-01-15",
  },
  {
    id: "2",
    name: "Legal Terms",
    description: "Legal and contract terminology database",
    createdAt: "2024-01-10",
  },
  {
    id: "3",
    name: "Technical IT",
    description: "Software and IT technical terminology",
    createdAt: "2024-01-05",
  },
]

const glossarySaveSuccessMessage = "Glossary saved successfully."
const duplicateGlossaryNameMessage =
  "A glossary with this name already exists for this language pair. Choose a different name."

export function TermBaseStep({ data, onChange, jobId, projectId, project }: TermBaseStepProps) {
  console.log('TermBaseStep rendered with project:', project);
  console.log('TermBaseStep data state:', {
    hasFile: !!data.file,
    fileName: data.file?.name,
    headersLength: data.headers?.length,
    isActive: data.isActive
  });

  const [templateName, setTemplateName] = useState("")
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const uploadProgressController = createUploadProgressController({
    setUploading,
    setUploadProgress,
    setUploadError,
  })
  const [uploadedFileId, setUploadedFileId] = useState<string | number | undefined>(undefined)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saveSuccess, setSaveSuccess] = useState(false)
  const [templateSaving, setTemplateSaving] = useState(false)
  const [templateSaveError, setTemplateSaveError] = useState<string | null>(null)
  const [templateSaveSuccess, setTemplateSaveSuccess] = useState(false)
  const [mode, setMode] = useState<"existing" | "upload">(
    data.file || data.uploadedFileId || data.sourceHeader || data.targetHeader ? "upload" : "existing",
  )
  const uniqueHeaders = getUniqueStrings(data.headers).filter(
    (h) => h.trim().toLowerCase() !== "id",
  )
  const requiresColumnMapping = shouldShowColumnMappingFields(data.file?.name)
  const queryClient = useQueryClient()
  const { toast } = useToast()

  // Get the source and target language for this job from the project
  const sourceLanguage = project?.source_languages?.find(
    lang => String(lang.id) === String(data.jobSourceLanguageId)
  ) || project?.source_languages?.[0]
  const targetLanguage = project?.target_languages?.find(
    lang => String(lang.id) === String(data.jobTargetLanguageId)
  ) || project?.target_languages?.[0]

  const termBasesQueryKey = [
    "job-term-bases",
    project?.id,
    sourceLanguage?.id,
    targetLanguage?.id,
  ] as const

  const { data: availableTermBases = [], isLoading: loadingTermBases } = useQuery({
    queryKey: termBasesQueryKey,
    // Only hit GET /api/term-base/list/ once the user has toggled term
    // base on; it's not part of the wizard-bootstrap payload (the
    // language pair drives the result), so we defer the call until the
    // user actually wants to pick an existing term base.
    enabled: Boolean(
      data.isActive && project && sourceLanguage && targetLanguage,
    ),
    queryFn: async () => {
      if (!project || !sourceLanguage || !targetLanguage) return []

      console.log("Fetching term bases with params:", {
        clientId: typeof project.client === "object" ? project.client.id : project.client,
        sourceLanguageId: sourceLanguage.id,
        targetLanguageId: targetLanguage.id,
      })

      const clientId = typeof project.client === "object" ? project.client.id : project.client
      const response = await getTermBases({
        client_id: clientId,
        source_language_id: sourceLanguage.id,
        target_language_id: targetLanguage.id,
        include_data: false,
      })

      console.log("Term bases API response:", response)
      return response.available_term_bases || []
    },
  })

  useEffect(() => {
    if (!templateSaveSuccess) return
    const timer = setTimeout(() => setTemplateSaveSuccess(false), 4000)
    return () => clearTimeout(timer)
  }, [templateSaveSuccess])

  useEffect(() => {
    if (data.file || data.uploadedFileId || data.sourceHeader || data.targetHeader) {
      setMode("upload")
      return
    }

    if (data.selectedTermBase) {
      setMode("existing")
    }
  }, [data.file, data.uploadedFileId, data.sourceHeader, data.targetHeader, data.selectedTermBase])

  useEffect(() => {
    if (!data.isActive) return
    if (mode !== "existing") return
    if (data.selectedTermBase) return
    if (!availableTermBases.length) return

    const defaultTermBase = availableTermBases.find((termBase) => termBase.is_default)
    if (!defaultTermBase) return

    onChange({
      ...data,
      selectedTermBase: String(defaultTermBase.id),
      file: null,
      headers: [],
      sourceHeader: "",
      targetHeader: "",
      uploadedFileId: undefined,
      customName: "",
      termBaseId: undefined,
    })
  }, [availableTermBases, data, mode, onChange])

  const normalizeGlossaryName = (value: string) => value.trim().toLowerCase()

  const glossaryNameExists = (name: string) =>
    availableTermBases.some(
      (termBase) => normalizeGlossaryName(termBase.name) === normalizeGlossaryName(name),
    )

  const handleFileSelect = async (file: File) => {
    console.log('handleFileSelect called with file:', file.name, file.size);

    if (!/\.(xlsx|csv)$/i.test(file.name)) {
      toast({
        title: "Unsupported file format",
        description: "Please upload an .xlsx or .csv file.",
        variant: "destructive",
      })
      return
    }

    uploadProgressController.start()
    console.log('Termbase upload started, progress:', 0)

    try {
      // Validate required parameters
      if (!project || !project.client) {
        throw new Error("Project or client information is not available")
      }
      
      if (!sourceLanguage || !sourceLanguage.id) {
        throw new Error("Source language information is not available")
      }
      
      if (!targetLanguage || !targetLanguage.id) {
        throw new Error("Target language information is not available")
      }

      // Read headers for column mapping
      let headers: string[] = []
      if (/\.(csv|tsv|xlsx)$/i.test(file.name)) {
        headers = await readHeaders(file)
      }

      // Upload file to server using the proper API
      const uploadPayload: TermBaseUploadPayload = {
        file,
        client_id: typeof project.client === 'object' ? project.client.id : project.client,
        source_language_id: sourceLanguage.id,
        target_language_id: targetLanguage.id,
        // custom_name will be set later when user saves the template
      }
      
      const uploadRes = await uploadTermBase(uploadPayload, {
        onUploadProgress: (progress) => {
          console.log("Termbase upload progress:", progress.percent)
          uploadProgressController.onProgress(progress)
        },
      })
      console.log('uploadTermBase API response:', uploadRes);
      
      uploadProgressController.complete();
      console.log('Termbase upload completed, progress:', 100);
      setTemplateSaveSuccess(false)
      setTemplateSaveError(null)

      // Try different possible response structures for the file ID
      const uploadedFileId =
        uploadRes?.data?.id ||
        uploadRes?.id ||
        uploadRes?.term_base_id ||
        uploadRes?.file_id ||
        null

      toast({
        title: "Success",
        description: "Term base uploaded successfully",
      })

      await queryClient.invalidateQueries({ queryKey: termBasesQueryKey })

      // Update form data with uploaded file info and clear any selected existing termbase
      onChange({
        ...data,
        file,
        headers: headers || [],
        sourceHeader: "",
        targetHeader: "",
        uploadedFileId: uploadedFileId,
        selectedTermBase: "", // Clear existing termbase selection when uploading new file
        customName: "",
        termBaseId: undefined,
      })
    } catch (err: any) {
      console.error('File upload error:', err)
      const errorMessage = err?.message || "Failed to upload file. Please try again."
      uploadProgressController.fail(errorMessage)
      toast({
        title: "Error",
        description: errorMessage,
        variant: "destructive"
      })
    } finally {
      uploadProgressController.finish()
    }
  }

  const removeFile = () => {
    // Reset all upload-related state
    setUploadedFileId(undefined)
    setUploading(false)
    setUploadProgress(0)
    setUploadError(null)
    setSaveSuccess(false)
    setSaveError(null)
    setTemplateSaveSuccess(false)
    setTemplateSaveError(null)
    
    // Reset all form data related to the file
    onChange({
      ...data,
      file: null,
      headers: [],
      sourceHeader: "",
      targetHeader: "",
      uploadedFileId: undefined,
      selectedTermBase: "",
      customName: "",
      termBaseId: undefined,
    })
  }

  const handleSelectTermBase = (value: string) => {
    console.log('Selected term base:', value);
    
    // Handle clear selection
    if (value === "clear") {
      onChange({ ...data, selectedTermBase: "" });
      return;
    }
    
    // If a term base is selected, extract language information and update parent form
    if (value) {
      const selectedTermBase = availableTermBases.find(tb => tb.id.toString() === value);
      if (selectedTermBase) {
        console.log('Selected term base details:', selectedTermBase);
        
        // Find language IDs from the project's language arrays
        const sourceLang = project.source_languages.find(lang => 
          lang.name === selectedTermBase.source_language || 
          lang.code === selectedTermBase.source_language
        );
        const targetLang = project.target_languages.find(lang => 
          lang.name === selectedTermBase.target_language || 
          lang.code === selectedTermBase.target_language
        );
        
        // Update termbase data and also trigger parent form update with language info
        onChange({
          ...data,
          selectedTermBase: value,
          file: null,
          headers: [],
          sourceHeader: "",
          targetHeader: "",
          uploadedFileId: undefined,
          customName: "",
          termBaseId: undefined,
        });
        
        // If we found matching languages, update the parent form with source and target language IDs
        if (sourceLang && targetLang) {
          console.log('Found matching languages:', { sourceLang, targetLang });
          
          // Show success toast to inform user that languages were auto-set
          toast({
            title: "Languages Auto-Selected",
            description: `Source: ${sourceLang.name} → Target: ${targetLang.name}`,
          });
          
          // Update the parent form with language information
          onChange({
            ...data,
            selectedTermBase: value,
            file: null,
            headers: [],
            sourceHeader: "",
            targetHeader: "",
            uploadedFileId: undefined,
            customName: "",
            termBaseId: undefined,
            // Add language information that the parent can use
            _autoSetLanguages: {
              sourceLanguageId: sourceLang.id,
              targetLanguageId: targetLang.id,
              sourceLanguageName: sourceLang.name,
              targetLanguageName: targetLang.name
            }
          });
        } else {
          console.warn('Could not find matching languages for termbase:', {
            termbaseSource: selectedTermBase.source_language,
            termbaseTarget: selectedTermBase.target_language,
            availableSource: project.source_languages.map(l => l.name),
            availableTarget: project.target_languages.map(l => l.name)
          });
          
          // Show warning toast if languages couldn't be matched
          toast({
            title: "Language Mismatch",
            description: "Could not automatically set languages from termbase. Please set them manually.",
            variant: "destructive"
          });
        }
      }
    } else {
      onChange({ ...data, selectedTermBase: value });
    }
  }

  const handleSaveTemplate = async () => {
    if (
      !templateName.trim() ||
      !data.file ||
      (requiresColumnMapping && (!data.sourceHeader || !data.targetHeader))
    ) return
    
    if (uploading) {
      toast({
        title: "Please Wait",
        description: "Please wait for the upload to complete before saving template.",
        variant: "destructive"
      })
      return
    }
    
    if (!data.uploadedFileId) {
      toast({
        title: "Upload Required",
        description: "Please wait for the file upload to complete before saving template.",
        variant: "destructive"
      })
      return
    }

    const trimmedTemplateName = templateName.trim()
    if (glossaryNameExists(trimmedTemplateName)) {
      setTemplateSaveError(duplicateGlossaryNameMessage)
      toast({
        title: "Duplicate glossary name",
        description: duplicateGlossaryNameMessage,
        variant: "destructive"
      })
      return
    }
    
    setTemplateSaving(true)
    setTemplateSaveError(null)
    setTemplateSaveSuccess(false)
    try {
      const payload = {
        term_base_id: Number(data.uploadedFileId),
        name: trimmedTemplateName,
        is_saved: true
      } as {
        term_base_id: number
        name: string
        is_saved: boolean
        src_header?: string
        trg_header?: string
      }

      if (requiresColumnMapping) {
        payload.src_header = data.sourceHeader
        payload.trg_header = data.targetHeader
      }
      
      const response = await updateTermBase(payload)
      const savedTermBaseId =
        response?.data?.term_base_id ||
        response?.term_base_id ||
        response?.data?.id ||
        response?.id ||
        data.termBaseId ||
        Number(data.uploadedFileId)
      
      setTemplateSaveSuccess(true)
      await queryClient.invalidateQueries({ queryKey: termBasesQueryKey })
      setMode("existing")
      onChange({
        ...data,
        customName: trimmedTemplateName,
        termBaseId: Number(savedTermBaseId),
        selectedTermBase: String(savedTermBaseId),
        file: null,
        headers: [],
        sourceHeader: "",
        targetHeader: "",
        uploadedFileId: undefined,
      })
      toast({
        title: "Success",
        description: glossarySaveSuccessMessage,
      })

      setTemplateName("")
    } catch (err: any) {
      console.error('Failed to save template:', err)
      const errorMessage = String(err?.message || "")
      const duplicateNameError =
        errorMessage.toLowerCase().includes("already exists") ||
        errorMessage.toLowerCase().includes("duplicate") ||
        errorMessage.toLowerCase().includes("unique")

      setTemplateSaveError(
        duplicateNameError
          ? duplicateGlossaryNameMessage
          : "Failed to save template. Please try again."
      )
      toast({
        title: "Error",
        description: duplicateNameError
          ? duplicateGlossaryNameMessage
          : "Failed to save glossary. Please try again.",
        variant: "destructive"
      })
    } finally {
      setTemplateSaving(false)
    }
  }

  const handleSaveTermBase = async () => {
    setSaving(true)
    setSaveError(null)
    setSaveSuccess(false)
    try {
      // Validate required fields
      if (
        !data.uploadedFileId ||
        (requiresColumnMapping && (!data.sourceHeader || !data.targetHeader))
      ) {
        setSaveError(
          requiresColumnMapping
            ? "Please upload a file and select both source and target headers."
            : "Please upload a file before saving the glossary."
        )
        setSaving(false)
        return
      }
      // No API call here - will be handled in final submission
      setSaveSuccess(true)
      toast({
        title: "Success",
        description: "Glossary configuration saved successfully!"
      })
    } catch (err) {
      setSaveError("Failed to save term base config. Please try again.")
      toast({
        title: "Error",
        description: "Failed to save glossary configuration. Please try again.",
        variant: "destructive"
      })
    } finally {
      setSaving(false)
    }
  }

  const handleTargetHeaderChange = async (value: string) => {
    // Update the target header in the form data
    onChange({ ...data, targetHeader: value, customName: "" })
    
    // Call updateTermBase API with is_saved: false when target column is selected
    if (value && data.uploadedFileId && data.sourceHeader) {
      try {
        const payload = {
          term_base_id: Number(data.uploadedFileId),
          src_header: data.sourceHeader,
          trg_header: value,
          is_saved: false
        }
        
        console.log('Calling updateTermBase with is_saved: false, payload:', payload)
        const response = await updateTermBase(payload)
        console.log('updateTermBase API response:', response)
        
        // Extract term_base_id from response and store it in form data
        const termBaseId = response?.data?.term_base_id || 
                          response?.term_base_id || 
                          response?.data?.id || 
                          response?.id
        
        if (termBaseId) {
          console.log('Captured term_base_id:', termBaseId)
          onChange({
            ...data,
            targetHeader: value,
            termBaseId: Number(termBaseId),
            customName: "",
          })
        }
        
        toast({
          title: "Success",
          description: "Term base configuration updated successfully",
        })
      } catch (err: any) {
        console.error('Error calling updateTermBase API:', err)
        const errorMessage = err?.message || "Failed to update term base configuration"
        toast({
          title: "Error",
          description: errorMessage,
          variant: "destructive"
        })
      }
    }
  }

  const hasUploadedFile = Boolean(data.file)
  const showUploadFooter =
    mode === "upload" &&
    hasUploadedFile &&
    (!requiresColumnMapping || (data.sourceHeader && data.targetHeader)) &&
    !templateSaveSuccess

  const handleModeChange = (nextMode: "existing" | "upload") => {
    setMode(nextMode)

    if (nextMode === "existing") {
      removeFile()
      return
    }

    onChange({
      ...data,
      selectedTermBase: "",
      customName: "",
      termBaseId: undefined,
    })
  }

  return (
    <div className="overflow-hidden rounded-[16px] border border-[rgba(8,31,64,0.05)] bg-white shadow-none">
      <div
        className={cn(
          "flex items-start justify-between bg-white p-[16px]",
          data.isActive && "border-b border-[rgba(8,31,64,0.05)]",
        )}
      >
        <div className="flex flex-col items-start justify-center gap-[10px]">
          <p className="text-[13px] font-semibold leading-normal text-[#081f40]">Enable term base</p>
          <p className="text-[12px] leading-normal text-[#526279]">
            Use terminology database for enhanced translation accuracy
          </p>
        </div>
        <Switch
          checked={data.isActive}
          onCheckedChange={(checked) => onChange({ ...data, isActive: checked })}
          className="h-5 w-[37px] border-0 bg-[#e5e5e5] data-[state=checked]:bg-[#1faa73] data-[state=unchecked]:bg-[#e5e5e5] [&>span]:h-4 [&>span]:w-4 [&>span]:bg-white [&>span]:shadow-none [&>span[data-state=checked]]:translate-x-[19px] [&>span[data-state=unchecked]]:translate-x-[2px]"
        />
      </div>

      {data.isActive ? (
        <>
          <div className="flex flex-col gap-5 px-4 py-6">
            <div className="flex items-center gap-8">
              <button
                type="button"
                onClick={() => handleModeChange("existing")}
                className="flex items-center gap-2"
              >
                <span className="relative block h-4 w-4 rounded-full border border-[#e5e5e5] bg-white shadow-[0px_1px_2px_0px_rgba(0,0,0,0.1)]">
                  {mode === "existing" ? (
                    <span className="absolute left-[3px] top-[3px] h-2 w-2 rounded-full bg-[#1faa73]" />
                  ) : null}
                </span>
                <span className="text-[13px] font-medium leading-normal text-[#081f40]">Existing glossary</span>
              </button>

              <button
                type="button"
                onClick={() => handleModeChange("upload")}
                className="flex items-center gap-2"
              >
                <span className="relative block h-4 w-4 rounded-full border border-[#e5e5e5] bg-white shadow-[0px_1px_2px_0px_rgba(0,0,0,0.1)]">
                  {mode === "upload" ? (
                    <span className="absolute left-[3px] top-[3px] h-2 w-2 rounded-full bg-[#1faa73]" />
                  ) : null}
                </span>
                <span className="text-[13px] font-medium leading-normal text-[#081f40]">Upload glossary</span>
              </button>
            </div>

            {mode === "existing" ? (
              <div className="flex w-full max-w-[319px] flex-col gap-2">
                {loadingTermBases ? (
                  <div className="flex h-9 items-center rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-[10px]">
                    <div className="mr-2 h-4 w-4 animate-spin rounded-full border-b-2 border-[#1faa73]" />
                    <span className="text-[13px] text-[#526279]">Loading term bases...</span>
                  </div>
                ) : availableTermBases.length > 0 ? (
                  (() => {
                    const selectedTermBaseDetails = availableTermBases.find(
                      (tb) => tb.id.toString() === (data.selectedTermBase || "")
                    );
                    return (
                  <Select value={selectedTermBaseDetails ? data.selectedTermBase : ""} onValueChange={handleSelectTermBase}>
                    <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                      {selectedTermBaseDetails ? (
                        <span className="min-w-0 flex-1 truncate text-left font-medium text-[#081f40]">
                          {selectedTermBaseDetails.name}
                        </span>
                      ) : (
                        <SelectValue placeholder="Select" />
                      )}
                    </SelectTrigger>
                    <SelectContent>
                      {availableTermBases.map((termBase) => {
                        const src = termBase.src_header || termBase.source_language;
                        const trg = termBase.trg_header || termBase.target_language;
                        const MAX_NAME_CHARS = 24;
                        const displayName =
                          termBase.name.length > MAX_NAME_CHARS
                            ? `${termBase.name.slice(0, MAX_NAME_CHARS)}…`
                            : termBase.name;
                        return (
                          <SelectPrimitive.Item
                            key={termBase.id}
                            value={termBase.id.toString()}
                            className="relative flex w-full cursor-default select-none items-center gap-3 rounded-sm py-1.5 pl-8 pr-2 text-sm outline-none focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
                          >
                            <span className="absolute left-2 flex h-3.5 w-3.5 items-center justify-center">
                              <SelectPrimitive.ItemIndicator>
                                <Check className="h-4 w-4" />
                              </SelectPrimitive.ItemIndicator>
                            </span>
                            <SelectPrimitive.ItemText
                              className="min-w-0 flex-1"
                              title={termBase.name}
                            >
                              {displayName}
                            </SelectPrimitive.ItemText>
                            {src && trg ? (
                              <span className="ml-auto shrink-0 rounded-full border border-[#e5e7eb] bg-[#f1f5f9] px-2 py-[2px] text-[10px] font-medium text-[#526279]">
                                {src} → {trg}
                              </span>
                            ) : null}
                          </SelectPrimitive.Item>
                        );
                      })}
                    </SelectContent>
                  </Select>
                    );
                  })()
                ) : (
                  <div className="rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-[10px] py-2 text-[13px] text-[#526279]">
                    No glossaries available for this language pair
                  </div>
                )}
                <p className="px-[2px] text-[12px] leading-normal text-[#526279]">
                  This will auto set source and target languages.
                </p>
              </div>
            ) : !hasUploadedFile ? (
              <div className="w-full">
                <label className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-[10px] border border-dashed border-[rgba(8,31,64,0.08)] bg-[#fafbfb] px-[10px] py-4 text-center">
                  <Upload className="h-5 w-5 text-[#98a2b3]" />
                  <p className="text-[13px] font-medium leading-normal text-[#526279]">
                    Drop your file here, or <span className="underline">browse</span>
                  </p>
                  <p className="text-[12px] leading-normal tracking-[0.14px] text-[rgba(8,31,64,0.6)]">
                    Supported formats: .xlsx, .csv
                  </p>
                  <input
                    type="file"
                    className="hidden"
                    accept=".xlsx,.csv"
                    onChange={(e) => {
                      const selectedFile = e.target.files?.[0]
                      if (selectedFile) {
                        handleFileSelect(selectedFile)
                      }
                    }}
                    disabled={uploading}
                  />
                </label>
                {uploading ? (
                  <div className="mt-4 space-y-2">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-[#526279]">Uploading glossary...</span>
                      <span className="font-medium text-[#1faa73]">{uploadProgress}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-[rgba(8,31,64,0.08)]">
                      <div
                        className="h-full rounded-full bg-[#1faa73] transition-all duration-300 ease-out"
                        style={{ width: `${uploadProgress}%` }}
                      />
                    </div>
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="flex w-full flex-col gap-6">
                <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-4">
                  <div className="flex items-start gap-2">
                    <FileText className="mt-[2px] h-7 w-7 text-[#1faa73]" strokeWidth={1.8} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-start justify-between gap-3">
                        <p className="truncate text-[13px] font-medium leading-normal text-[#081f40]">
                          {data.file?.name.replace(/\.[^/.]+$/, "") || data.file?.name}
                        </p>
                        <button
                          type="button"
                          onClick={removeFile}
                          className="flex h-[14px] w-[14px] items-center justify-center text-[#526279]"
                          disabled={uploading}
                        >
                          <X className="h-[14px] w-[14px]" strokeWidth={1.8} />
                        </button>
                      </div>
                      <p className="mt-[6px] text-[11px] leading-normal tracking-[0.14px] text-[#526279]">
                        {data.file ? `${(data.file.size / 1024 / 1024).toFixed(1)} MB` : ""}
                      </p>
                      {uploading ? (
                        <div className="mt-3 space-y-2">
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="text-[#526279]">Uploading glossary...</span>
                            <span className="font-medium text-[#1faa73]">{uploadProgress}%</span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-[rgba(8,31,64,0.08)]">
                            <div
                              className="h-full rounded-full bg-[#1faa73] transition-all duration-300 ease-out"
                              style={{ width: `${uploadProgress}%` }}
                            />
                          </div>
                        </div>
                      ) : null}
                    </div>
                  </div>
                </div>

                {requiresColumnMapping && (
                  <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                    <div className="flex flex-col gap-[6px]">
                      <label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                        Source column*
                      </label>
                      <div className="relative">
                        <Select
                          value={data.sourceHeader}
                          onValueChange={(value) => {
                            setTemplateSaveSuccess(false)
                            setTemplateSaveError(null)
                            onChange({
                              ...data,
                              sourceHeader: value,
                              customName: "",
                            })
                          }}
                        >
                          <SelectTrigger
                            className={cn(
                              "h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]",
                              data.sourceHeader && "pr-12",
                            )}
                          >
                            <SelectValue placeholder="Select source column" />
                          </SelectTrigger>
                          <SelectContent>
                            {uniqueHeaders
                              .filter((header) => header !== data.targetHeader)
                              .map((header) => (
                                <SelectItem key={header} value={header}>
                                  {header}
                                </SelectItem>
                              ))}
                          </SelectContent>
                        </Select>
                        {data.sourceHeader && (
                          <button
                            type="button"
                            onClick={() => {
                              setTemplateSaveSuccess(false)
                              setTemplateSaveError(null)
                              onChange({
                                ...data,
                                sourceHeader: "",
                                customName: "",
                              })
                            }}
                            aria-label="Clear source column"
                            className="absolute right-7 top-1/2 -translate-y-1/2 rounded p-0.5 text-[#526279] transition-colors hover:bg-[#eef2f6] hover:text-[#081f40]"
                          >
                            <X className="h-[14px] w-[14px]" />
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-col gap-[6px]">
                      <label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                        Target column*
                      </label>
                      <div className="relative">
                        <Select
                          value={data.targetHeader}
                          onValueChange={(value) => {
                            setTemplateSaveSuccess(false)
                            setTemplateSaveError(null)
                            onChange({
                              ...data,
                              targetHeader: value,
                              customName: "",
                            })
                            handleTargetHeaderChange(value)
                          }}
                        >
                          <SelectTrigger
                            className={cn(
                              "h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]",
                              data.targetHeader && "pr-12",
                            )}
                          >
                            <SelectValue placeholder="Select target column" />
                          </SelectTrigger>
                          <SelectContent>
                            {uniqueHeaders
                              .filter((header) => header !== data.sourceHeader)
                              .map((header) => (
                                <SelectItem key={header} value={header}>
                                  {header}
                                </SelectItem>
                              ))}
                          </SelectContent>
                        </Select>
                        {data.targetHeader && (
                          <button
                            type="button"
                            onClick={() => {
                              setTemplateSaveSuccess(false)
                              setTemplateSaveError(null)
                              onChange({
                                ...data,
                                targetHeader: "",
                                customName: "",
                              })
                            }}
                            aria-label="Clear target column"
                            className="absolute right-7 top-1/2 -translate-y-1/2 rounded p-0.5 text-[#526279] transition-colors hover:bg-[#eef2f6] hover:text-[#081f40]"
                          >
                            <X className="h-[14px] w-[14px]" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {showUploadFooter ? (
            <div className="flex items-center justify-end gap-4 border border-[rgba(8,31,64,0.05)] px-4 py-3">
              <div className="w-full max-w-[248px]">
                <Input
                  value={templateName}
                  onChange={(e) => {
                    setTemplateName(e.target.value)
                    if (templateSaveError) {
                      setTemplateSaveError(null)
                    }
                  }}
                  placeholder="Enter glossary name"
                  className="h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
                />
              </div>
              <Button
                type="button"
                onClick={handleSaveTemplate}
                disabled={!templateName.trim() || templateSaving}
                className="h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764]"
              >
                {templateSaving ? "Saving..." : "Save"}
              </Button>
            </div>
          ) : null}

          {templateSaveError ? (
            <div className="mx-4 mb-4 rounded-[8px] border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
              {templateSaveError}
            </div>
          ) : null}

          {templateSaveSuccess ? (
            <div className="mx-4 mb-4 rounded-[8px] border border-green-200 bg-green-50 px-4 py-2 text-xs text-green-700">
              {glossarySaveSuccessMessage}
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  )
}
