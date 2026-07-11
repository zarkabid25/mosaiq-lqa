"use client"

import type React from "react"

import { useState, useEffect, useRef, useMemo } from "react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Input } from "@/components/ui/input"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Upload, FileText, X, Sparkles, Copy, Check } from "lucide-react"
import dynamic from "next/dynamic"
import "easymde/dist/easymde.min.css"
import "@/styles/editor-preview.css"
import { uploadStyleGuide, updateStyleGuide, getStyleGuideStatus, getStyleGuide, getStyleGuideText, processStyleGuideWithAI, StyleGuideUploadPayload, getStyleGuideList } from "@/services/jobService"
import { useQuery } from "@tanstack/react-query"
import { useToast } from "@/hooks/use-toast"
import { getProjectStyleGuideTemplates } from "@/services/projectService"
import { formatDisplayDate, previewMarkdownRenderer, cn } from "@/lib/utils"
import { createUploadProgressController } from "@/lib/upload-progress";

type MarkdownEditorProps = {
  value: string
  onChange: (value: string) => void
  options?: any
}

function FallbackMarkdownEditor({ value, onChange }: MarkdownEditorProps) {
  return (
    <Textarea
      value={value}
      onChange={(event) => onChange(event.target.value)}
      placeholder="Type your markdown content here..."
      className="min-h-[300px] resize-y rounded-none border-0 px-4 py-3 text-[13px] text-[#081f40] shadow-none focus-visible:ring-0"
    />
  )
}

const SimpleMDE = dynamic<MarkdownEditorProps>(
  () =>
    import("react-simplemde-editor")
      .then((module) => module.default)
      .catch((error) => {
        console.error("[StyleGuide] Failed to load markdown editor chunk, using textarea fallback.", error)
        return FallbackMarkdownEditor
      }),
  {
    ssr: false,
    loading: () => <div className="min-h-[300px] bg-white" />,
  }
)

interface StyleGuideStepProps {
  data: {
    // When `isActive` is undefined, the toggle header is not rendered
    // (preserves the classic 6-step wizard's existing behavior). When
    // it's a boolean, an "Enable Style Guide" toggle is shown and the
    // body collapses while disabled — matching the term-base UX.
    isActive?: boolean
    files: File[]
    styleGuidePrompt: string
    selectedTemplate: string
    selectedTemplateName?: string
    isGenerating: boolean
    uploadedFileIds?: number[]
    uploadedStyleGuideId?: number
    jobSourceLanguageId?: string | number
    jobTargetLanguageId?: string | number
  }
  onChange: (data: any) => void
  jobId: number
  project?: {
    id: number
    client: {
      id: number
    }
    source_languages: Array<{ id: number }>
    target_languages: Array<{ id: number }>
  }
  savedTemplates?: SavedTemplate[]
}
interface SavedTemplate {
  id: string
  name: string
  prompt: string
  createdAt: string
  createdBy: string
  isDefault?: boolean
}

// Mock saved templates
const mockTemplates = [
  {
    id: "1",
    name: "Corporate Formal",
    prompt:
      "Use formal, professional tone. Avoid contractions. Use third person perspective. Maintain consistent terminology for technical terms. Follow AP style guide for punctuation and capitalization.",
    createdAt: "2024-01-15",
    createdBy: "admin@gmail.com",
  },
  {
    id: "2",
    name: "Marketing Casual",
    prompt:
      "Use conversational, friendly tone. Include contractions where natural. Use active voice. Keep sentences concise and engaging. Use brand-specific terminology consistently.",
    createdAt: "2024-01-10",
    createdBy: "admin@gmail.com",
  },
  {
    id: "3",
    name: "Technical Documentation",
    prompt:
      "Use clear, precise language. Define technical terms on first use. Use numbered lists for procedures. Maintain consistent formatting. Use imperative mood for instructions.",
    createdAt: "2024-01-05",
    createdBy: "admin@gmail.com",
  },
]

export function StyleGuideStep({
  jobId,
  data,
  onChange,
  project,
  savedTemplates: providedSavedTemplates,
}: StyleGuideStepProps) {
  const { toast } = useToast()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [dragActive, setDragActive] = useState(false)
  const [showSaveDialog, setShowSaveDialog] = useState(false)
  const [templateName, setTemplateName] = useState("")
  const [savedTemplates, setSavedTemplates] = useState<SavedTemplate[]>(
    providedSavedTemplates ?? mockTemplates
  )
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const uploadProgressController = createUploadProgressController({
    setUploading,
    setUploadProgress,
    setUploadError,
  })
  const [savingUploaded, setSavingUploaded] = useState(false)
  const [saveUploadedError, setSaveUploadedError] = useState<string | null>(null)
  const [saveUploadedSuccess, setSaveUploadedSuccess] = useState(false)
  const [aiProcessing, setAiProcessing] = useState(false)
  const [aiProcessed, setAiProcessed] = useState(false)
  const [extractedText, setExtractedText] = useState<string | null>(null)
  const [copiedText, setCopiedText] = useState(false)
  const [showAiSummary, setShowAiSummary] = useState(
    data.files.length > 0 && Boolean(data.styleGuidePrompt.trim())
  )
  const copyResetTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [activeMode, setActiveMode] = useState<"saved" | "upload" | "content">(
    data.selectedTemplate ? "saved" : data.files.length > 0 ? "upload" : "saved"
  )
  const userSelectedTemplateRef = useRef(false)

  const editorOptions = useMemo(() => {
    return {
      spellChecker: false,
      placeholder: "Type your markdown content here...",
      status: false,
      toolbar: [
        "bold",
        "italic",
        "heading",
        "|",
        "quote",
        "unordered-list",
        "ordered-list",
        "|",
        "link",
        "image",
        "code",
        "|",
        "preview",
        "side-by-side",
        "fullscreen",
        "|",
        "guide",
      ] as any,
      sideBySideFullscreen: false,
      minHeight: "300px",
      maxHeight: "400px",
      renderingConfig: {
        singleLineBreaks: false,
        codeSyntaxHighlighting: false,
      },
      // Explicitly configure preview renderer to ensure markdown is parsed
      previewRender: previewMarkdownRenderer,
    };
  }, []);

  // Language-filtered list query (mirrors term base + translation memory).
  // Fires whenever the consumer (one-pager StyleGuideSection) provides the
  // job's source/target language IDs and the project has a resolvable client.
  // The 6-step wizard doesn't pass these, so the query stays disabled there
  // and the existing project-wide fetchTemplates path takes over.
  const clientId =
    typeof (project as any)?.client === "object"
      ? (project as any)?.client?.id
      : (project as any)?.client
  const sgListSrcId = data.jobSourceLanguageId != null ? Number(data.jobSourceLanguageId) : undefined
  const sgListTrgId = data.jobTargetLanguageId != null ? Number(data.jobTargetLanguageId) : undefined
  const { data: styleGuideListResponse } = useQuery({
    queryKey: ["style-guide-list", clientId, sgListSrcId, sgListTrgId],
    queryFn: () =>
      getStyleGuideList({
        client_id: Number(clientId),
        source_language_id: sgListSrcId,
        target_language_id: sgListTrgId,
      }),
    enabled: Boolean(clientId && sgListSrcId && sgListTrgId),
    staleTime: 5 * 60 * 1000,
  })

  useEffect(() => {
    // Prefer the language-filtered list when it has loaded — it's the source
    // of truth in the one-pager. Otherwise fall back to the externally
    // provided list (for backward compatibility).
    const rows = styleGuideListResponse?.data
    if (rows) {
      setSavedTemplates(
        rows.map((item) => ({
          id: String(item.id),
          name: item.name,
          prompt: "",
          createdAt: item.created_at,
          createdBy: item.created_by,
          isDefault: item.is_default,
        })),
      )
      return
    }
    if (providedSavedTemplates) {
      setSavedTemplates(providedSavedTemplates)
    }
  }, [providedSavedTemplates, styleGuideListResponse])

  useEffect(() => {
    if (providedSavedTemplates) return
    if (styleGuideListResponse?.data) return

    async function fetchTemplates() {
      if (!project?.id) return
      try {
        const res = await getProjectStyleGuideTemplates(project.id.toString())
        // Map API response to template format
        const mapGlossary = (t: any) => ({
          id: String(t.id),
          name: t.name,
          prompt: t.prompt || t.text || "",
          createdAt: formatDisplayDate(t.createdAt || t.created_at || new Date()),
          createdBy: t.createdBy || t.created_by || t.created_by_name || 'Unknown',
          isDefault: Boolean(t.is_default ?? t.isDefault),
        })
        if (Array.isArray(res)) {
          //set the template to empty array  
          setSavedTemplates(res.map(mapGlossary))
        } else if (Array.isArray(res?.data)) {
          setSavedTemplates(res.data.map(mapGlossary))
        }
      } catch (err) {
        setSavedTemplates(mockTemplates)
      }
    }
    fetchTemplates()
  }, [project?.id, providedSavedTemplates, styleGuideListResponse])

  useEffect(() => {
    if (data.selectedTemplate) {
      setActiveMode("saved")
      return
    }

    if (data.files.length > 0) {
      setActiveMode("upload")
      return
    }

    setActiveMode("saved")
  }, [data.selectedTemplate, data.files.length])

  const loadSelectedGlossary = async (glossary: SavedTemplate) => {
    try {
      const response = await getStyleGuideText(Number(glossary.id))
      const contentBackup = response?.data?.content_backup || response?.content_backup || ''

      onChange({
        ...data,
        selectedTemplate: glossary.id,
        selectedTemplateName: glossary.name,
        styleGuidePrompt: contentBackup || glossary.prompt,
      })

      toast({
        title: "Style guide loaded",
        description: `"${glossary.name}" content has been loaded. You can edit the instructions below.`,
      })
    } catch (error: any) {
      console.error('Error fetching style guide content:', error)

      onChange({
        ...data,
        selectedTemplate: glossary.id,
        selectedTemplateName: glossary.name,
        styleGuidePrompt: glossary.prompt,
      })

      toast({
        title: "Style guide loaded",
        description: `"${glossary.name}" template has been applied. You can edit the instructions below.`,
      })
    }
  }

  // Auto-enable + auto-select the language-filtered default, mirroring the
  // term-base auto-enable in multi-file-context. Only acts when the user
  // hasn't done anything (no template picked, no file uploaded, no prompt).
  // When a default exists for the current pair: flip the toggle on and pick
  // it. When the new pair has no default: clear any non-user-picked value so
  // the dropdown falls back to the placeholder.
  useEffect(() => {
    if (activeMode !== "saved") return
    if (data.files.length > 0) return
    if (data.styleGuidePrompt.trim()) return

    const defaultTemplate = savedTemplates.find((t) => t.isDefault)
    if (!defaultTemplate) {
      if (
        styleGuideListResponse?.data &&
        data.selectedTemplate &&
        !userSelectedTemplateRef.current
      ) {
        onChange({
          ...data,
          selectedTemplate: "",
          selectedTemplateName: "",
        })
      }

      return
    }

    if (data.selectedTemplate) return
    if (userSelectedTemplateRef.current) return

    onChange({
      ...data,
      isActive: true,
      selectedTemplate: defaultTemplate.id,
      selectedTemplateName: defaultTemplate.name,
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeMode, savedTemplates, styleGuideListResponse?.data])

  useEffect(() => {
    if (data.files.length === 0) {
      setShowAiSummary(false)
      return
    }

    if (data.styleGuidePrompt.trim()) {
      setShowAiSummary(true)
    }
  }, [data.files.length, data.styleGuidePrompt])

  useEffect(() => {
    return () => {
      if (copyResetTimerRef.current) {
        clearTimeout(copyResetTimerRef.current)
      }
    }
  }, [])

  const resolvedTemplates = useMemo(() => {
    if (!data.selectedTemplate) {
      return savedTemplates
    }

    const selectedExists = savedTemplates.some(
      (template) => template.id === data.selectedTemplate
    )

    if (selectedExists) {
      return savedTemplates
    }

    return [
      {
        id: data.selectedTemplate,
        name: data.selectedTemplateName || "Selected style guide",
        prompt: data.styleGuidePrompt || "",
        createdAt: "",
        createdBy: "",
      },
      ...savedTemplates,
    ]
  }, [
    data.selectedTemplate,
    data.selectedTemplateName,
    data.styleGuidePrompt,
    savedTemplates,
  ])

  const selectedTemplateDetails = useMemo(
    () =>
      resolvedTemplates.find(
        (template) => template.id === data.selectedTemplate
      ),
    [data.selectedTemplate, resolvedTemplates]
  )

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true)
    } else if (e.type === "dragleave") {
      setDragActive(false)
    }
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setDragActive(false)

    const files = Array.from(e.dataTransfer.files)
    if (files.length > 0) {
      handleFileSelect(files)
    }
  }

  const handleFileSelect = async (files: File[]) => {
    if (!project) {
      setUploadError("Project data is required for upload");
      return;
    }

    setActiveMode("upload")

    // Prevent duplicate uploads by name during job creation session
    const incomingNames = new Set(files.map(f => f.name.trim().toLowerCase()))
    const existingNames = new Set((data.files || []).map(f => f.name.trim().toLowerCase()))
    const duplicates = Array.from(incomingNames).filter(n => existingNames.has(n))
    if (duplicates.length > 0) {
      setUploadError(`Duplicate file${duplicates.length > 1 ? 's' : ''} not allowed: ${duplicates.join(', ')}`)
      return
    }

    uploadProgressController.start();

    try {
      // Upload files using the new style guide API
      const uploadRes = await uploadStyleGuide(
        {
          files: files,
          client_id: typeof project.client === 'object' ? project.client.id : project.client,
          source_language_id: Number(data.jobSourceLanguageId) || project.source_languages[0]?.id || 0,
          target_language_id: Number(data.jobTargetLanguageId) || project.target_languages[0]?.id || 0,
        },
        {
          onUploadProgress: uploadProgressController.onProgress,
        },
      );

      uploadProgressController.complete();

      if (!uploadRes.success) {
        throw new Error(uploadRes.message || "Failed to upload style guide files");
      }

      // Update form data with uploaded files and remember style guide id for saving
      const newStyleGuideId = uploadRes.style_guide_id || uploadRes.data?.id
      onChange({
        ...data,
        selectedTemplate: "",
        selectedTemplateName: "",
        files: [...data.files, ...files],
        uploadedFileIds: [...(data.uploadedFileIds || []), ...(uploadRes.data?.files?.map(f => f.id) || [])],
        uploadedStyleGuideId: newStyleGuideId
      });

      // Upload completed - no automatic processing
      if (newStyleGuideId) {
        console.log('[StyleGuide] Upload completed for ID:', newStyleGuideId)
        // Store extracted text if available
        const extracted = (uploadRes as any)?.extracted_text || (uploadRes as any)?.data?.extracted_text
        if (extracted) {
          setExtractedText(extracted)
        }
        toast({ title: 'Style guide uploaded', description: 'Click "AI Summarize" to process the content.' })
        setAiProcessed(false) // Reset AI processing state
        setCopiedText(false)
      }
    } catch (err) {
      console.error('Style guide upload error:', err);
      uploadProgressController.fail("Failed to upload style guide files. Please try again.");
    } finally {
      uploadProgressController.finish();
    }
  };

  const handleAIProcess = async () => {
    if (!data.uploadedStyleGuideId) return

    const hadProcessedSummary = aiProcessed
    const hadVisibleSummary = showAiSummary

    setShowAiSummary(false)
    setAiProcessed(false)
    setAiProcessing(true)
    setUploadError(null)
    setCopiedText(false)

    try {
      console.log('[StyleGuide] Starting AI processing for ID:', data.uploadedStyleGuideId)

      // Call the AI process API
      try {
        await processStyleGuideWithAI(data.uploadedStyleGuideId, aiProcessed)
      } catch (processError: any) {
        const errorMessage = String(processError?.message || processError?.error || "")
        if (errorMessage.toLowerCase().includes("already processed")) {
          await processStyleGuideWithAI(data.uploadedStyleGuideId, true)
        } else {
          throw processError
        }
      }

      // Start polling for completion
      let attempts = 0
      const maxAttempts = 60 // ~2 minutes with 2s interval
      while (attempts < maxAttempts) {
        console.log(`[StyleGuide] Poll attempt ${attempts + 1}/${maxAttempts} for ID:`, data.uploadedStyleGuideId)
        // eslint-disable-next-line no-await-in-loop
        const statusRes = await getStyleGuideStatus(Number(data.uploadedStyleGuideId))
        const status = (statusRes?.status || (statusRes as any)?.data?.status || '').toString().toLowerCase()
        console.log('[StyleGuide] Current status:', status)

        if (status === 'completed') {
          // eslint-disable-next-line no-await-in-loop
          const sgRes = await getStyleGuide(Number(data.uploadedStyleGuideId))
          const contentBackup = (sgRes as any)?.data?.content_backup || (sgRes as any)?.content_backup || ''
          console.log('[StyleGuide] Completed. Fetched content length:', String(contentBackup || '').length)
          const processedText = String(contentBackup || '')
          onChange({ ...data, styleGuidePrompt: processedText })
          setExtractedText(processedText || null)
          toast({ title: 'AI processing completed', description: 'Style guide content extracted successfully.' })
          setShowAiSummary(true)
          setAiProcessed(true)
          break
        }

        if (status === 'failed') {
          console.error('[StyleGuide] AI processing failed for ID:', data.uploadedStyleGuideId)
          setUploadError('AI processing failed. Please try again.')
          toast({ title: 'AI processing failed', description: 'Please try processing again.', variant: 'destructive' })
          break
        }

        // eslint-disable-next-line no-await-in-loop
        await new Promise(r => setTimeout(r, 2000))
        attempts += 1
      }

      if (attempts >= maxAttempts) {
        setUploadError('AI processing timed out. Please try again.')
        toast({ title: 'Processing timeout', description: 'AI processing took too long. Please try again.', variant: 'destructive' })
      }

    } catch (error: any) {
      console.error('[StyleGuide] AI processing error:', error)
      setShowAiSummary(hadVisibleSummary)
      setAiProcessed(hadProcessedSummary)
      setUploadError('Failed to process style guide with AI. Please try again.')
      toast({ title: 'AI processing error', description: 'Failed to process style guide. Please try again.', variant: 'destructive' })
    } finally {
      setAiProcessing(false)
    }
  };

  const handleCopyText = () => {
    const textToCopy = data.styleGuidePrompt.trim() || extractedText?.trim() || ""
    if (!textToCopy) return

    if (textToCopy !== data.styleGuidePrompt) {
      onChange({ ...data, styleGuidePrompt: textToCopy })
    }
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(textToCopy).catch(() => {
        // Ignore clipboard failures; the text is still available in the editor.
      })
    } else {
      const fallback = document.createElement("textarea")
      fallback.value = textToCopy
      fallback.setAttribute("readonly", "true")
      fallback.style.position = "absolute"
      fallback.style.left = "-9999px"
      document.body.appendChild(fallback)
      fallback.select()
      document.execCommand("copy")
      document.body.removeChild(fallback)
    }

    setCopiedText(true)
    if (copyResetTimerRef.current) {
      clearTimeout(copyResetTimerRef.current)
    }
    copyResetTimerRef.current = setTimeout(() => {
      setCopiedText(false)
    }, 1800)

    toast({
      title: "Text copied",
      description: "AI summary copied to clipboard.",
    })
  }

  const handleSaveUploadedStyleGuide = async () => {
    if (!data.uploadedStyleGuideId) return
    setSavingUploaded(true)
    setSaveUploadedError(null)
    setSaveUploadedSuccess(false)
    try {
      await updateStyleGuide(data.uploadedStyleGuideId, { is_saved: true })
      setSaveUploadedSuccess(true)
      toast({
        title: "Success",
        description: "Style guide saved successfully!"
      })
    } catch (err: any) {
      setSaveUploadedError(err?.message || 'Failed to save style guide. Please try again.')
      toast({
        title: "Error",
        description: "Failed to save style guide. Please try again.",
        variant: "destructive"
      })
    } finally {
      setSavingUploaded(false)
    }
  }

  const removeFile = (index: number) => {
    const updatedFiles = data.files.filter((_, i) => i !== index)
    const updatedFileIds = data.uploadedFileIds?.filter((_, i) => i !== index) || []

    // Reset upload-related state if removing all files
    if (updatedFiles.length === 0) {
      setUploading(false)
      setUploadProgress(0)
      setUploadError(null)
      setSaveUploadedSuccess(false)
      setSaveUploadedError(null)
      setAiProcessed(false)
      setAiProcessing(false)
      setExtractedText(null)
      setCopiedText(false)

      // Reset the file input value
      if (fileInputRef.current) {
        fileInputRef.current.value = ""
      }
    }

    onChange({
      ...data,
      files: updatedFiles,
      uploadedFileIds: updatedFileIds,
      // Reset style guide prompt if no files remain
      styleGuidePrompt: updatedFiles.length === 0 ? "" : data.styleGuidePrompt,
    })
  }

  const handleSaveTemplate = async () => {
    if (!templateName.trim() || !data.styleGuidePrompt.trim()) return

    try {
      // Step 1: Upload the style guide as a text file
      // Create a blob from the text content
      const blob = new Blob([data.styleGuidePrompt], { type: 'text/plain' })
      const file = new File([blob], `${templateName}.txt`, { type: 'text/plain' })

      // Get project info for upload
      if (!project?.client || !project.source_languages?.[0] || !project.target_languages?.[0]) {
        throw new Error('Project information is incomplete')
      }

      const uploadPayload: StyleGuideUploadPayload = {
        files: [file],
        client_id: typeof project.client === 'object' ? project.client.id : project.client,
        source_language_id: project.source_languages[0].id,
        target_language_id: project.target_languages[0].id,
      }

      console.log('Uploading style guide:', uploadPayload)
      const uploadResponse = await uploadStyleGuide(uploadPayload)
      console.log('Upload response:', uploadResponse)

      // Step 2: Update the uploaded style guide with name and mark as saved
      const styleGuideId = uploadResponse?.style_guide_id || uploadResponse?.data?.id
      if (styleGuideId) {
        await updateStyleGuide(styleGuideId, {
          name: templateName,
          content_backup: data.styleGuidePrompt,
          is_saved: true
        });

        console.log('Style guide saved as template successfully:', styleGuideId);

        const newGlossary = {
          id: styleGuideId.toString(),
          name: templateName,
          prompt: data.styleGuidePrompt,
          createdAt: new Date().toISOString().split("T")[0],
          createdBy: "Current User",
        }

        setSavedTemplates([newGlossary, ...savedTemplates])
        setTemplateName("")
        setShowSaveDialog(false)

        toast({
          title: "Template saved successfully",
          description: `"${templateName}" has been saved as a reusable template.`,
        })
      } else {
        throw new Error('No style guide ID returned from upload')
      }
    } catch (err: any) {
      console.error('Error saving style guide template:', err);
      toast({
        title: "Failed to save template",
        description: err?.message || "Could not save style guide template. Please try again.",
        variant: "destructive"
      })
    }
  }

  const handleSelectGlossary = async (glossaryId: string) => {
    console.log('Glossary selected:', glossaryId)
    console.log('Available templates:', savedTemplates)
    const glossary = savedTemplates.find((t) => t.id === glossaryId)
    if (glossary) {
      userSelectedTemplateRef.current = true
      console.log('Glossary found:', glossary)
      await loadSelectedGlossary(glossary)
    } else {
      console.log('Glossary not found for ID:', glossaryId)
      toast({
        title: "Template not found",
        description: "The selected template could not be found.",
        variant: "destructive"
      })
    }
  }

  const handleDeleteTemplate = (templateId: string) => {
    setSavedTemplates(savedTemplates.filter((t) => t.id !== templateId))
    if (data.selectedTemplate === templateId) {
      userSelectedTemplateRef.current = false
      onChange({
        ...data,
        selectedTemplate: "",
        selectedTemplateName: "",
      })
    }
  }

  const activateMode = (mode: "saved" | "upload" | "content") => {
    setActiveMode(mode)
  }

  const renderStyleGuideEditor = () => (
    <div className="overflow-hidden rounded-[12px] border border-[#ececee]">
      <div className="border-b border-[#ececee] [&_.editor-toolbar]:border-0 [&_.editor-toolbar]:bg-white [&_.editor-toolbar]:px-2 [&_.editor-toolbar]:py-2 [&_.CodeMirror]:min-h-[300px] [&_.CodeMirror]:border-0 [&_.CodeMirror-scroll]:min-h-[300px] [&_.CodeMirror-scroll]:overflow-y-auto">
        <SimpleMDE
          value={data.styleGuidePrompt}
          onChange={(value) => onChange({ ...data, styleGuidePrompt: value })}
          options={editorOptions}
        />
      </div>
    </div>
  )

  const hasToggle = data.isActive !== undefined
  const isEnabled = hasToggle ? Boolean(data.isActive) : true

  return (
    <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
      {hasToggle ? (
        <div
          className={cn(
            "flex items-start justify-between bg-white p-[16px]",
            isEnabled && "border-b border-[rgba(8,31,64,0.05)]",
          )}
        >
          <div className="flex flex-col items-start justify-center gap-[10px]">
            <p className="text-[13px] font-semibold leading-normal text-[#081f40]">Enable Style Guide</p>
            <p className="text-[12px] leading-normal text-[#526279]">
              Provide a style guide to steer translation tone and conventions
            </p>
          </div>
          <Switch
            checked={isEnabled}
            onCheckedChange={(checked) => onChange({ ...data, isActive: checked })}
            className="h-5 w-[37px] border-0 bg-[#e5e5e5] data-[state=checked]:bg-[#1faa73] data-[state=unchecked]:bg-[#e5e5e5] [&>span]:h-4 [&>span]:w-4 [&>span]:bg-white [&>span]:shadow-none [&>span[data-state=checked]]:translate-x-[19px] [&>span[data-state=unchecked]]:translate-x-[2px]"
          />
        </div>
      ) : (
        <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
          <CardTitle className="text-[13px] font-semibold leading-normal text-[#081f40]">
            Style Guide
          </CardTitle>
        </CardHeader>
      )}
      {!isEnabled ? null : (
      <CardContent className="space-y-[24px] p-[16px]">
        <div className="flex flex-wrap items-center gap-x-[32px] gap-y-3">
          {[
            { key: "saved", label: "Saved style guide" },
            { key: "upload", label: "Upload style guide file" },
            { key: "content", label: "Style guide content" },
          ].map((option) => {
            const checked = activeMode === option.key

            return (
              <button
                key={option.key}
                type="button"
                onClick={() => activateMode(option.key as "saved" | "upload" | "content")}
                className="flex items-center gap-[8px] text-[13px] font-medium text-[#081f40]"
              >
                <span className="flex h-4 w-4 items-center justify-center rounded-full border border-[#e5e5e5] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.1)]">
                  {checked && <span className="h-2 w-2 rounded-full bg-[#1faa73]" />}
                </span>
                {option.label}
              </button>
            )
          })}
        </div>

        {activeMode === "saved" && (
          <div>
            <Select
              value={data.selectedTemplate || ""}
              onValueChange={handleSelectGlossary}
            >
              <SelectTrigger className="h-9 w-[319px] rounded-[8px] border-[#ececee] bg-white text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                {selectedTemplateDetails ? (
                  <span className="min-w-0 flex-1 truncate text-left font-medium text-[#081f40]">
                    {selectedTemplateDetails.name}
                  </span>
                ) : (
                  <SelectValue placeholder="Select" />
                )}
              </SelectTrigger>
              <SelectContent className="rounded-[10px] border border-[#ececee] shadow-[0px_12px_30px_rgba(8,31,64,0.08)]">
                {resolvedTemplates.length === 0 ? (
                  <div className="px-3 py-2 text-sm text-gray-500">
                    {`No Style guide is available under ${
                      (project as any)?.client?.name ??
                      (project as any)?.client_name ??
                      (project as any)?.client ??
                      "this client"
                    }`}
                  </div>
                ) : (
                  resolvedTemplates.map((template: any) => (
                    <SelectItem
                      key={template.id}
                      value={template.id}
                      className="items-start py-2"
                    >
                      <div className="flex flex-col gap-0.5 leading-tight">
                        <span className="font-medium text-[#081f40]">
                          {template.name}
                        </span>
                        <span className="text-xs text-[#526279]">
                          {template.createdAt
                            ? `Created: ${template.createdAt} by ${template.createdBy || "Unknown"}`
                            : "Previously selected"}
                        </span>
                      </div>
                    </SelectItem>
                  ))
                )}
              </SelectContent>
            </Select>
          </div>
        )}

        {activeMode === "upload" && (
          <div className="space-y-4">
            {uploadError && (
              <div className="rounded-[8px] border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
                {uploadError}
              </div>
            )}

            <div
              className={`rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] p-4 text-center transition-colors ${
                dragActive ? "border-[#1faa73] bg-[#eff9f4]" : ""
              } ${uploading ? "pointer-events-none" : ""}`}
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
            >
              <Upload className="mx-auto mb-2 h-6 w-6 text-[#9aa5b1]" />
              <p className="mb-1 text-[13px] font-medium text-[#081f40]">
                Drop your style guide files here, or{" "}
                <label className="cursor-pointer text-[#1faa73] hover:underline">
                  browse
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="hidden"
                    multiple
                    accept=".pdf,.doc,.docx,.txt"
                    onChange={(e) => e.target.files && handleFileSelect(Array.from(e.target.files))}
                  />
                </label>
              </p>
              <p className="text-[12px] text-[#526279]">Supported: PDF, DOC, DOCX, TXT</p>

              {uploading && (
                <div className="mt-4 space-y-2">
                  <div className="flex items-center justify-between text-[13px]">
                    <span className="text-[#526279]">Uploading...</span>
                    <span className="font-medium text-[#1faa73]">{uploadProgress}%</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-gray-200">
                    <div
                      className="h-2 rounded-full bg-[#1faa73] transition-all duration-300 ease-out"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            {data.files.length > 0 && (
              <div className="space-y-3">
                {data.files.map((file, index) => (
                  <div
                    key={index}
                    className="flex items-center justify-between rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-[16px]"
                  >
                    <div className="flex items-center gap-3">
                      <FileText className="h-5 w-5 text-[#1faa73]" />
                      <div>
                        <p className="text-[13px] font-medium text-[#081f40]">{file.name}</p>
                        <p className="text-[11px] text-[#526279]">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                      </div>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => removeFile(index)}
                      className="h-6 w-6 rounded-full text-[#526279] hover:bg-white"
                    >
                      <X className="h-3 w-3" />
                    </Button>
                  </div>
                ))}
              </div>
            )}

            {data.files.length > 0 && data.uploadedStyleGuideId && (
              <div className="space-y-4">
                {showAiSummary ? (
                  <>
                    <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                      AI generated summary
                    </Label>
                    {renderStyleGuideEditor()}
                    <div className="flex flex-wrap gap-3">
                      <Button
                        type="button"
                        onClick={handleAIProcess}
                        disabled={aiProcessing}
                        className="h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764]"
                      >
                        {aiProcessing ? (
                          <>
                            <div className="mr-2 h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent" />
                            Processing...
                          </>
                        ) : (
                          <>
                            <Sparkles className="mr-2 h-3 w-3" />
                            {aiProcessed ? "Regenerate" : "AI Summarize"}
                          </>
                        )}
                      </Button>

                      {(data.styleGuidePrompt.trim() || extractedText) && (
                        <Button
                          type="button"
                          onClick={handleCopyText}
                          variant="outline"
                          className={`h-9 rounded-[8px] border-[1.3px] px-[14px] text-[13px] font-medium tracking-[0.5px] transition-all ${
                            copiedText
                              ? "border-[#cfe9da] bg-[#eff9f3] text-[#15803d] hover:bg-[#e8f5ed]"
                              : "border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] text-[rgba(8,31,64,0.8)] hover:bg-[#eef2f4]"
                          }`}
                        >
                          {copiedText ? (
                            <Check className="mr-2 h-3 w-3" />
                          ) : (
                            <Copy className="mr-2 h-3 w-3" />
                          )}
                          {copiedText ? "Copied" : "Copy text"}
                        </Button>
                      )}
                    </div>
                  </>
                ) : (
                  <Button
                    type="button"
                    onClick={handleAIProcess}
                    disabled={aiProcessing}
                    className="h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764]"
                  >
                    {aiProcessing ? (
                      <>
                        <div className="mr-2 h-3 w-3 animate-spin rounded-full border-2 border-white border-t-transparent" />
                        Processing...
                      </>
                    ) : (
                      <>
                        <Sparkles className="mr-2 h-3 w-3" />
                        AI Summarize
                      </>
                    )}
                  </Button>
                )}
              </div>
            )}
          </div>
        )}

        {activeMode === "content" && (
          <div className="space-y-3">
            {renderStyleGuideEditor()}
            <div className="flex flex-wrap items-center justify-between gap-3 border border-[rgba(8,31,64,0.05)] px-4 py-3">
              {showSaveDialog ? (
                <div className="ml-auto flex w-full max-w-[320px] items-center gap-4 sm:w-auto sm:max-w-none">
                  <Input
                    value={templateName}
                    onChange={(e) => setTemplateName(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && templateName.trim() && data.styleGuidePrompt.length <= 20000) {
                        handleSaveTemplate()
                      }
                    }}
                    placeholder="Enter style guide name"
                    className="h-9 w-full rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] tracking-[0.14px] text-[#081f40] placeholder:text-[#818d9d] sm:w-[248px]"
                  />
                  <Button
                    onClick={handleSaveTemplate}
                    disabled={!templateName.trim() || data.styleGuidePrompt.length > 20000}
                    className="h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764]"
                  >
                    Save
                  </Button>
                </div>
              ) : (
                <>
                  <div className="min-w-0 flex-1 px-1 text-[12px] leading-[19px] text-[#526279]">
                    Provide instructions on tone, style, terminology, and formatting. Supports Markdown. Max 20,000 characters.
                  </div>

                  {data.styleGuidePrompt.trim() && (
                    <Button
                      type="button"
                      onClick={() => setShowSaveDialog(true)}
                      disabled={data.styleGuidePrompt.length > 20000}
                      className="h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764]"
                    >
                      Save style guide
                    </Button>
                  )}
                </>
              )}
            </div>

            {data.styleGuidePrompt.trim() && (
              <div
                className={`px-1 text-xs ${
                  data.styleGuidePrompt.length > 20000
                    ? "text-red-500"
                    : data.styleGuidePrompt.length > 15000
                      ? "text-yellow-600"
                      : "text-[#526279]"
                }`}
              >
                {data.styleGuidePrompt.length} characters
                {data.styleGuidePrompt.length > 20000 && " (Limit exceeded)"}
                {data.styleGuidePrompt.length > 15000 &&
                  data.styleGuidePrompt.length <= 20000 &&
                  " (Approaching limit)"}
              </div>
            )}
          </div>
        )}
      </CardContent>
      )}
    </Card>
  )
}
