"use client";

import React, { useRef, useState, useEffect, useMemo, useCallback } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sparkles, Copy, Check, ChevronsUpDown, Loader2 } from "lucide-react";
import { getLanguages, Language } from "@/services/langService";
import dynamic from "next/dynamic";
import "easymde/dist/easymde.min.css";
import "@/styles/editor-preview.css";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { cn, previewMarkdownRenderer } from "@/lib/utils";
import { useUploadStyleGuideFiles, useUpdateStyleGuide } from "@/reactQuery/hooks/use-style-guide";
import { getStyleGuideStatus, getStyleGuide, processStyleGuideWithAI } from "@/services/jobService";
import { toast } from "@/lib/toast";
import { resourceSuccessToastOptions } from "@/lib/resource-toast";
import { createUploadProgressController } from "@/lib/upload-progress";
import { FileUploadArea } from "./termbase-components/file-upload-area";

  const SimpleMDE = dynamic(() => import("react-simplemde-editor"), { ssr: false });

type UploadResult = {
  file: File;
  uploadedFileId?: number;
  styleGuideId?: number;
};

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: (result: UploadResult) => void;
  clientId: number;
  sourceLanguageId?: number;
  targetLanguageId?: number;
};

export default function UploadStyleGuideModal({
  open,
  onOpenChange,
  onConfirm,
  clientId,
  sourceLanguageId,
  targetLanguageId,
}: Props) {
  // New API hooks
  const uploadFilesMutation = useUploadStyleGuideFiles();
  const updateStyleGuideMutation = useUpdateStyleGuide();

  // Separate states for source and target languages to support independent search/pagination
  const [sourceLanguages, setSourceLanguages] = useState<Language[]>([]);
  const [targetLanguages, setTargetLanguages] = useState<Language[]>([]);

  const [loadingLangs, setLoadingLangs] = useState(false);
  const [langError, setLangError] = useState<string | null>(null);
  const [sourceOpen, setSourceOpen] = useState(false);
  const [targetOpen, setTargetOpen] = useState(false);
  const [sourceSel, setSourceSel] = useState<number | undefined>(
    sourceLanguageId as number | undefined
  );
  const [targetSel, setTargetSel] = useState<number | undefined>(
    targetLanguageId as number | undefined
  );
  
  // Search states
  const [sourceSearch, setSourceSearch] = useState("");
  const [targetSearch, setTargetSearch] = useState("");
  const [searchTimeout, setSearchTimeout] = useState<NodeJS.Timeout | null>(null);
  const [isSearching, setIsSearching] = useState(false);

  // Pagination states
  const [sourcePage, setSourcePage] = useState(1);
  const [targetPage, setTargetPage] = useState(1);
  const [hasMoreSource, setHasMoreSource] = useState(true);
  const [hasMoreTarget, setHasMoreTarget] = useState(true);
  const [isLoadingMore, setIsLoadingMore] = useState(false);

  // Refs for infinite scroll
  const sourceScrollRef = useRef<HTMLDivElement>(null);
  const targetScrollRef = useRef<HTMLDivElement>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [styleGuideName, setStyleGuideName] = useState<string>("");
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const uploadProgressController = createUploadProgressController({
    setUploading,
    setUploadProgress,
    setUploadError,
  });
  const [uploadedStyleGuideId, setUploadedStyleGuideId] = useState<number | null>(null);
  const [extractedText, setExtractedText] = useState<string>("");
  const [styleGuideText, setStyleGuideText] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [uploadComplete, setUploadComplete] = useState(false);
  const [aiProcessing, setAiProcessing] = useState(false);
  const [aiProcessed, setAiProcessed] = useState(false);

  // Fetch languages
  const fetchLanguages = async (
    searchQuery = "", 
    type: 'source' | 'target' = 'source', 
    page = 1, 
    append = false
  ) => {
    try {
      if (!append) {
        setIsSearching(true);
      } else {
        setIsLoadingMore(true);
      }
      
      const langData = await getLanguages(searchQuery, page, 20);
      const items = langData?.data || [];
      const hasNext = langData?.pagination?.has_next || false;

      if (type === 'source') {
        if (append) {
          setSourceLanguages(prev => {
            const existingIds = new Set(prev.map(l => l.id));
            const newItems = items.filter(l => !existingIds.has(l.id));
            return [...prev, ...newItems];
          });
        } else {
          setSourceLanguages(items);
        }
        setHasMoreSource(hasNext);
      } else {
        if (append) {
          setTargetLanguages(prev => {
            const existingIds = new Set(prev.map(l => l.id));
            const newItems = items.filter(l => !existingIds.has(l.id));
            return [...prev, ...newItems];
          });
        } else {
          setTargetLanguages(items);
        }
        setHasMoreTarget(hasNext);
      }
    } catch (error) {
      console.error("Error fetching languages:", error);
      setLangError("Failed to load languages");
      if (!append) {
        if (type === 'source') setSourceLanguages([]);
        else setTargetLanguages([]);
      }
    } finally {
      setIsSearching(false);
      setIsLoadingMore(false);
      setLoadingLangs(false);
    }
  };

  const searchLanguages = (searchQuery: string, type: 'source' | 'target') => {
    if (type === 'source') {
      setSourceSearch(searchQuery);
      setSourcePage(1);
    } else {
      setTargetSearch(searchQuery);
      setTargetPage(1);
    }

    if (searchTimeout) clearTimeout(searchTimeout);

    const timeout = setTimeout(() => {
      fetchLanguages(searchQuery, type, 1, false);
    }, 300);

    setSearchTimeout(timeout);
  };

  const handleScroll = useCallback((
    e: React.UIEvent<HTMLDivElement>,
    type: 'source' | 'target'
  ) => {
    const target = e.currentTarget;
    const scrollPercentage = (target.scrollTop + target.clientHeight) / target.scrollHeight;

    if (scrollPercentage > 0.8 && !isLoadingMore) {
      if (type === 'source' && hasMoreSource) {
        const nextPage = sourcePage + 1;
        setSourcePage(nextPage);
        fetchLanguages(sourceSearch, 'source', nextPage, true);
      } else if (type === 'target' && hasMoreTarget) {
        const nextPage = targetPage + 1;
        setTargetPage(nextPage);
        fetchLanguages(targetSearch, 'target', nextPage, true);
      }
    }
  }, [isLoadingMore, hasMoreSource, hasMoreTarget, sourcePage, targetPage, sourceSearch, targetSearch]);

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
      previewRender: previewMarkdownRenderer,
    };
  }, []);

  // Reset all values when modal opens
  useEffect(() => {
    if (open) {
      setStyleGuideName("");
      setSourceSel(sourceLanguageId as number | undefined);
      setTargetSel(targetLanguageId as number | undefined);
      setSelectedFile(null);
      setUploadedStyleGuideId(null);
      setUploading(false);
      setUploadProgress(0);
      setUploadError(null);
      setExtractedText("");
      setStyleGuideText("");
      setSaving(false);
      setDragActive(false);
      setUploadComplete(false);
      setAiProcessing(false);
      setAiProcessed(false);
      setSourceSearch("");
      setTargetSearch("");
      setSourceOpen(false);
      setTargetOpen(false);
      if (inputRef.current) {
        inputRef.current.value = "";
      }

      // Load languages on open
      fetchLanguages("", "source", 1, false);
      fetchLanguages("", "target", 1, false);
    }
  }, [open, sourceLanguageId, targetLanguageId]);

  /* 
   Removed separate language loading effect as it's now handled in the open effect above
   with proper type distinction
  */

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    const f = e.dataTransfer.files?.[0];
    if (!f) return;
    setSelectedFile(f);
    await handleFileUpload(f);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setSelectedFile(f);
    if (inputRef.current) inputRef.current.value = "";
    await handleFileUpload(f);
  };

  const handleFileUpload = async (file: File) => {
    if (!file || !clientId) {
      setUploadError("Invalid file or client ID");
      return;
    }

    uploadProgressController.start();

    try {
      const uploadPayload = {
        files: [file],
        source_language_id: sourceSel || undefined,
        target_language_id: targetSel || undefined,
        name: styleGuideName.trim() || undefined,
      };

      console.log('[StyleGuide] Uploading files:', uploadPayload);

      const uploadRes = await uploadFilesMutation.mutateAsync({
        clientId,
        payload: uploadPayload,
        onUploadProgress: uploadProgressController.onProgress,
      });

      uploadProgressController.complete();

      console.log('[StyleGuide] Upload response:', uploadRes);

      if (uploadRes.status !== "success") {
        throw new Error(uploadRes.message || "Failed to upload style guide file");
      }

      const styleGuideId = uploadRes.data.style_guide_id;
      if (!styleGuideId) {
        throw new Error("Failed to get uploaded style guide ID");
      }

      setUploadedStyleGuideId(styleGuideId);
      setExtractedText(uploadRes.data.extracted_text);
      setUploadComplete(true);

      // Update languages if they weren't set but were provided in response
      if (!sourceSel && uploadRes.data.source_language_id) {
        setSourceSel(uploadRes.data.source_language_id);
      }
      if (!targetSel && uploadRes.data.target_language_id) {
        setTargetSel(uploadRes.data.target_language_id);
      }

      // Update name if it wasn't set but was provided in response
      if (!styleGuideName.trim() && uploadRes.data.name) {
        setStyleGuideName(uploadRes.data.name);
      }

      toast.success("Style guide uploaded successfully", resourceSuccessToastOptions);
    } catch (err: any) {
      console.error("Upload failed", err);
      uploadProgressController.fail(err?.message || "Upload failed");
    } finally {
      uploadProgressController.finish();
    }
  };


  const handleSave = async () => {
    if (!uploadedStyleGuideId || !sourceSel || !targetSel || !styleGuideName.trim()) {
      if (!sourceSel || !targetSel) {
        setUploadError("Please select source and target languages");
      } else if (!styleGuideName.trim()) {
        setUploadError("Please enter a style guide name");
      }
      return;
    }

    setSaving(true);
    setUploadError(null);

    try {
      const updatePayload = {
        source_language_id: sourceSel,
        target_language_id: targetSel,
        name: styleGuideName.trim(),
        raw_content: styleGuideText.trim(),
        content_backup: styleGuideText.trim(),
      };

      console.log('[StyleGuide] Updating style guide:', updatePayload);

      const updateRes = await updateStyleGuideMutation.mutateAsync({
        clientId,
        styleGuideId: uploadedStyleGuideId,
        payload: updatePayload,
      });

      console.log('[StyleGuide] Update response:', updateRes);

      if (updateRes.status !== "success") {
        throw new Error(updateRes.message || "Failed to update style guide");
      }

      toast.success("Style guide created successfully", resourceSuccessToastOptions);

      onConfirm({
        file: selectedFile!,
        uploadedFileId: uploadedStyleGuideId,
        styleGuideId: uploadedStyleGuideId,
      });

      // Close modal and reset state
      setUploadedStyleGuideId(null);
      setSelectedFile(null);
      setStyleGuideName("");
      setStyleGuideText("");
      setExtractedText("");
      setUploadProgress(0);
      setUploadError(null);
      setUploadComplete(false);
      onOpenChange(false);
    } catch (err: any) {
      console.error("Failed to save style guide:", err);
      const errorMessage = err?.message || "Failed to save style guide. Please try again.";
      setUploadError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveContentOnly = async () => {
    if (!sourceSel || !targetSel || !styleGuideName.trim() || !styleGuideText.trim()) {
      if (!sourceSel || !targetSel) {
        setUploadError("Please select source and target languages");
      } else if (!styleGuideName.trim()) {
        setUploadError("Please enter a style guide name");
      } else if (!styleGuideText.trim()) {
        setUploadError("Please enter style guide content");
      }
      return;
    }

    if (styleGuideText.length > 20000) {
      setUploadError("Content exceeds 20,000 character limit");
      return;
    }

    setSaving(true);
    setUploadError(null);

    try {
      const blob = new Blob([styleGuideText], { type: "text/plain" });
      const file = new File([blob], `${styleGuideName.trim()}.txt`, {
        type: "text/plain",
      });

      const uploadRes = await uploadFilesMutation.mutateAsync({
        clientId,
        payload: {
          files: [file],
          source_language_id: sourceSel,
          target_language_id: targetSel,
          name: styleGuideName.trim(),
        },
      });

      if (uploadRes.status !== "success") {
        throw new Error(uploadRes.message || "Failed to save style guide");
      }

      const styleGuideId = uploadRes.data.style_guide_id;
      if (!styleGuideId) {
        throw new Error("Failed to get style guide ID");
      }

      const updateRes = await updateStyleGuideMutation.mutateAsync({
        clientId,
        styleGuideId,
        payload: {
          source_language_id: sourceSel,
          target_language_id: targetSel,
          name: styleGuideName.trim(),
          content_backup: styleGuideText.trim(),
          raw_content: styleGuideText.trim(),
          is_saved: true,
        },
      });

      if (updateRes.status !== "success") {
        throw new Error(updateRes.message || "Failed to save style guide");
      }

      toast.success("Style guide created successfully", resourceSuccessToastOptions);

      onConfirm({
        file,
        uploadedFileId: styleGuideId,
        styleGuideId,
      });

      onOpenChange(false);
    } catch (err: any) {
      console.error("Failed to save style guide content:", err);
      const errorMessage = err?.message || "Failed to save style guide. Please try again.";
      setUploadError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setSaving(false);
    }
  };

  const handleAIProcess = async () => {
    if (!uploadedStyleGuideId) return;

    setAiProcessing(true);
    setUploadError(null);

    try {
      console.log("[StyleGuide] Starting AI processing for ID:", uploadedStyleGuideId);

      await processStyleGuideWithAI(uploadedStyleGuideId);

      // Start polling for completion
      let attempts = 0;
      const maxAttempts = 60; // ~2 minutes with 2s interval
      while (attempts < maxAttempts) {
        console.log(`[StyleGuide] Poll attempt ${attempts + 1}/${maxAttempts} for ID:`, uploadedStyleGuideId);
        const statusRes = await getStyleGuideStatus(Number(uploadedStyleGuideId));
        const status = (statusRes?.status || (statusRes as any)?.data?.status || "").toString().toLowerCase();
        console.log('[StyleGuide] Current status:', status);

        if (status === "completed") {
          const sgRes = await getStyleGuide(Number(uploadedStyleGuideId));
          const contentBackup = (sgRes as any)?.data?.content_backup || (sgRes as any)?.content_backup || "";
          console.log('[StyleGuide] Completed. Fetched content length:', String(contentBackup || '').length);
          // Replace any existing content with AI-processed content
          setStyleGuideText(contentBackup);
          setExtractedText(contentBackup);
          const toastMessage = styleGuideText.trim()
            ? "AI processing completed! Previous content has been replaced with AI-summarized content."
            : "AI processing completed! Style guide content extracted successfully.";
          toast.success(toastMessage, resourceSuccessToastOptions);
          setAiProcessed(true);
          break;
        }

        if (status === "failed") {
          console.error('[StyleGuide] AI processing failed for ID:', uploadedStyleGuideId);
          setUploadError("AI processing failed. Please try again.");
          toast.error("AI processing failed. Please try again.");
          break;
        }

        await new Promise((r) => setTimeout(r, 2000));
        attempts += 1;
      }

      if (attempts >= maxAttempts) {
        setUploadError("AI processing timed out. Please try again.");
        toast.error("Processing timeout. AI processing took too long. Please try again.");
      }
    } catch (error: any) {
      console.error("[StyleGuide] AI processing error:", error);
      setUploadError("Failed to process style guide with AI. Please try again.");
      toast.error("AI processing error. Failed to process style guide. Please try again.");
    } finally {
      setAiProcessing(false);
    }
  };

  const handleCopyText = () => {
    if (extractedText) {
      console.log('[StyleGuide] Copying extracted text to style guide input');
      setStyleGuideText(extractedText);
      toast.success("Text copied to style guide input", resourceSuccessToastOptions);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(openVal: boolean) => {
        onOpenChange(openVal);
        if (!openVal) {
          setSelectedFile(null);
          setStyleGuideName("");
          setStyleGuideText("");
          setExtractedText("");
          setUploadedStyleGuideId(null);
          setUploadProgress(0);
          setUploadError(null);
          setUploadComplete(false);
          setAiProcessing(false);
          setAiProcessed(false);
        }
      }}
    >
      <DialogContent
        hideClose
        className="flex max-h-[90vh] max-w-[640px] flex-col gap-0 overflow-hidden rounded-[14px] border-[#ececee] p-0 shadow-[0px_41px_16px_rgba(0,0,0,0.01),0px_23px_14px_rgba(0,0,0,0.02),0px_10px_10px_rgba(0,0,0,0.04),0px_3px_6px_rgba(0,0,0,0.04)]"
        onInteractOutside={(e) => {
          e.preventDefault()
        }}
        onEscapeKeyDown={(e) => {
          e.preventDefault()
        }}
      >
        <DialogHeader className="flex-row items-center justify-between space-y-0 border-b border-[#f0f2f4] px-5 py-0 h-[50px] shrink-0">
          <DialogTitle className="text-[15px] font-semibold text-[#081f40]">
            Upload style guide
          </DialogTitle>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="flex h-5 w-5 items-center justify-center text-[#384a65] transition-colors hover:text-[#081f40]"
            aria-label="Close"
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M6 6L14 14M14 6L6 14" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
            </svg>
          </button>
        </DialogHeader>

        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-5 py-5">
          {/* Name Field */}
          <div className="space-y-[6px]">
            <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
              Style Guide Name <span className="text-red-500">*</span>
            </Label>
            <Input
              type="text"
              placeholder="Enter style guide name"
              value={styleGuideName}
              onChange={(e) => setStyleGuideName(e.target.value)}
              className="h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
              required
            />
          </div>

          {/* Language Selectors */}
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <div className="space-y-[6px]">
              <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                Source Language <span className="text-red-500">*</span>
              </Label>
              <Popover open={sourceOpen} onOpenChange={setSourceOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={sourceOpen}
                    className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] py-2 text-[13px] font-normal text-[#081f40] hover:bg-[#fafbfb] hover:text-[#081f40]"
                  >
                    {sourceSel
                      ? sourceLanguages.find((l) => l.id === sourceSel)?.name ||
                        "Select source language"
                      : langError
                      ? langError
                      : "Select source language"}
                    <ChevronsUpDown className="ml-2 h-[14px] w-[14px] shrink-0 text-[#526279] opacity-100" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  className="w-[var(--radix-popover-trigger-width)] rounded-[10px] border border-[#ececee] p-0 shadow-[0px_12px_30px_rgba(8,31,64,0.08)]"
                  style={{ zIndex: 9999 }}
                  onWheel={(e) => e.stopPropagation()}
                >
                  <Command shouldFilter={false}>
                    <CommandInput
                      placeholder="Search source language..."
                      className="h-9 text-[13px]"
                      value={sourceSearch}
                      onValueChange={(v) => searchLanguages(v, 'source')}
                    />
                    <CommandList 
                      ref={sourceScrollRef}
                      className="max-h-[300px] overflow-y-auto"
                      onScroll={(e) => handleScroll(e, 'source')}
                    >
                      <CommandEmpty>
                        {isSearching ? "Searching..." : "No language found."}
                      </CommandEmpty>
                      <CommandGroup>
                        {sourceLanguages.map((lang) => (
                          <CommandItem
                            key={lang.id}
                            value={lang.name}
                            onSelect={() => {
                              setSourceSel(lang.id);
                              setSourceOpen(false);
                            }}
                            disabled={lang.id === targetSel}
                            >
                            <Check
                              className={cn(
                                "mr-2 h-4 w-4",
                                sourceSel === lang.id
                                  ? "opacity-100"
                                  : "opacity-0"
                              )}
                            />
                            <div className="flex items-center gap-2">
                              <span className="rounded-full bg-[#eef2f6] px-2 py-1 font-mono text-[10px] text-[#526279]">
                                {lang.code?.toUpperCase()}
                              </span>
                              {lang.name}
                            </div>
                          </CommandItem>
                        ))}
                        {isLoadingMore && hasMoreSource && (
                          <div className="flex items-center justify-center p-2">
                            <Loader2 className="h-4 w-4 animate-spin text-[#526279]" />
                            <span className="ml-2 text-sm text-[#526279]">Loading more...</span>
                          </div>
                        )}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>

            <div className="space-y-[6px]">
              <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                Target Language <span className="text-red-500">*</span>
              </Label>
              <Popover open={targetOpen} onOpenChange={setTargetOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={targetOpen}
                    className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] py-2 text-[13px] font-normal text-[#081f40] hover:bg-[#fafbfb] hover:text-[#081f40]"
                  >
                    {targetSel
                      ? targetLanguages.find((l) => l.id === targetSel)?.name ||
                        "Select target language"
                      : langError
                      ? langError
                      : "Select target language"}
                    <ChevronsUpDown className="ml-2 h-[14px] w-[14px] shrink-0 text-[#526279] opacity-100" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  className="w-[var(--radix-popover-trigger-width)] rounded-[10px] border border-[#ececee] p-0 shadow-[0px_12px_30px_rgba(8,31,64,0.08)]"
                  style={{ zIndex: 9999 }}
                  onWheel={(e) => e.stopPropagation()}
                >
                  <Command shouldFilter={false}>
                    <CommandInput
                      placeholder="Search target language..."
                      className="h-9 text-[13px]"
                      value={targetSearch}
                      onValueChange={(v) => searchLanguages(v, 'target')}
                    />
                    <CommandList 
                      ref={targetScrollRef}
                      className="max-h-[300px] overflow-y-auto"
                      onScroll={(e) => handleScroll(e, 'target')}
                    >
                      <CommandEmpty>
                        {isSearching ? "Searching..." : "No language found."}
                      </CommandEmpty>
                      <CommandGroup>
                        {targetLanguages.map((lang) => (
                          <CommandItem
                            key={lang.id}
                            value={lang.name}
                            onSelect={() => {
                              setTargetSel(lang.id);
                              setTargetOpen(false);
                            }}
                            disabled={lang.id === sourceSel}
                          >
                            <Check
                              className={cn(
                                "mr-2 h-4 w-4",
                                targetSel === lang.id
                                  ? "opacity-100"
                                  : "opacity-0"
                              )}
                            />
                            <div className="flex items-center gap-2">
                              <span className="rounded-full bg-[#eef2f6] px-2 py-1 font-mono text-[10px] text-[#526279]">
                                {lang.code?.toUpperCase()}
                              </span>
                              {lang.name}
                            </div>
                          </CommandItem>
                        ))}
                        {isLoadingMore && hasMoreTarget && (
                          <div className="flex items-center justify-center p-2">
                            <Loader2 className="h-4 w-4 animate-spin text-[#526279]" />
                            <span className="ml-2 text-sm text-[#526279]">Loading more...</span>
                          </div>
                        )}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>
          </div>

          {/* File Upload — hidden once the user has typed content without picking a file */}
          {(!styleGuideText.trim() || selectedFile || uploadedStyleGuideId || uploading) && (
            <div className="space-y-[6px]">
              <input
                ref={inputRef}
                type="file"
                className="hidden"
                onChange={handleFileChange}
                accept=".pdf,.doc,.docx,.txt"
              />
              <FileUploadArea
                inputRef={inputRef}
                selectedFile={selectedFile}
                existingFileName={null}
                uploading={uploading}
                uploadProgress={uploadProgress}
                uploadComplete={uploadComplete}
                onFileSelect={() => inputRef.current?.click()}
                onDrop={handleDrop}
                onDragOver={(e) => e.preventDefault()}
                onDragEnter={handleDrag}
                onDragLeave={handleDrag}
                onRemove={() => {
                  if (uploading) return;
                  setSelectedFile(null);
                  setUploadedStyleGuideId(null);
                  setExtractedText("");
                  setStyleGuideText("");
                  setAiProcessing(false);
                  setAiProcessed(false);
                  setUploadComplete(false);
                  setUploadProgress(0);
                  setUploadError(null);
                }}
                supportedFormatsText="Supported formats: .pdf, .doc, .docx, .txt"
              />
            </div>
          )}

          {/* Action Buttons - Show when file is uploaded */}
          {uploadedStyleGuideId && (
            <div className="flex gap-2">
              {/* AI Summarize Button - Always show after upload */}
              <Button
                onClick={handleAIProcess}
                disabled={aiProcessing}
                className="flex-1 h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764] disabled:bg-[#cdebdc] disabled:text-white"
              >
                {aiProcessing ? (
                  <>
                    <div className="w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                    Processing...
                  </>
                ) : (
                  <>
                    <Sparkles className="w-3 h-3 mr-2" />
                    {aiProcessed ? "Re-process with AI" : "AI Summarize"}
                  </>
                )}
              </Button>

              {/* Copy Text Button - Show when extracted text is available */}
              {extractedText && (
                <Button
                  onClick={handleCopyText}
                  variant="outline"
                  className="flex-1 h-[34px] rounded-[8px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] text-[13px] font-medium text-[#384A65]"
                  disabled={aiProcessing}
                >
                  <Copy className="w-3 h-3 mr-2" />
                  Copy Text
                </Button>
              )}
            </div>
          )}

          {/* Style Guide Content — shown initially (when no file is in play) and post-upload */}
          {(uploadComplete || (!selectedFile && !uploadedStyleGuideId && !uploading)) && (
            <div className="space-y-[6px]">
              <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                Style Guide Content
              </Label>
            <div className="[&_.CodeMirror]:min-h-[300px] [&_.CodeMirror-scroll]:min-h-[300px] [&_.CodeMirror-scroll]:overflow-y-auto">
              <SimpleMDE
                value={styleGuideText}
                onChange={setStyleGuideText}
                options={editorOptions}
              />
            </div>
              <div className="space-y-[6px]">
                <p className="text-[12px] leading-normal tracking-[0.14px] text-[rgba(8,31,64,0.6)]">
                  Provide detailed instructions about tone, style, terminology, and formatting requirements. Markdown formatting supported.
                </p>
                <div className="flex items-center justify-between gap-3">
                  {/* Progress bar */}
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-[rgba(8,31,64,0.08)]">
                    <div
                      className={`h-full transition-all duration-300 ${
                        styleGuideText.length > 20000
                          ? 'bg-red-500'
                          : styleGuideText.length > 15000
                          ? 'bg-yellow-500'
                          : 'bg-[#00ab7d]'
                      }`}
                      style={{
                        width: `${Math.min((styleGuideText.length / 20000) * 100, 100)}%`
                      }}
                    />
                  </div>
                  {/* Character count */}
                  <div className={`text-xs font-medium flex items-center gap-1.5 whitespace-nowrap ${
                    styleGuideText.length > 20000
                      ? 'text-red-600'
                      : styleGuideText.length > 15000
                      ? 'text-yellow-600'
                      : 'text-[#526279]'
                  }`}>
                    <span className="font-semibold">
                      {styleGuideText.length.toLocaleString()}
                    </span>
                    <span className="text-[#818d9d]">/</span>
                    <span className="text-[#526279]">20,000</span>
                    {styleGuideText.length > 20000 && (
                      <span className="text-red-600 font-medium">(Exceeded)</span>
                    )}
                    {styleGuideText.length > 15000 && styleGuideText.length <= 20000 && (
                      <span className="text-yellow-600 font-medium">(Warning)</span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {uploadError && (
            <div className="mx-0 rounded-[8px] border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
              {uploadError}
            </div>
          )}
        </div>

        <div className="flex h-14 shrink-0 items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
          <Button
            variant="outline"
            onClick={() => {
              setUploadedStyleGuideId(null);
              setSelectedFile(null);
              setStyleGuideName("");
              setStyleGuideText("");
              setExtractedText("");
              setUploadProgress(0);
              setUploadError(null);
              setUploadComplete(false);
              setAiProcessing(false);
              setAiProcessed(false);
              onOpenChange(false);
            }}
            className="h-[34px] rounded-[8px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] text-[13px] font-medium text-[#384A65]"
          >
            Cancel
          </Button>
          {(uploadComplete || styleGuideText.trim()) && (
            <Button
              onClick={uploadedStyleGuideId ? handleSave : handleSaveContentOnly}
              disabled={
                !sourceSel ||
                !targetSel ||
                !styleGuideName.trim() ||
                (!uploadedStyleGuideId && !styleGuideText.trim()) ||
                styleGuideText.length > 20000 ||
                saving ||
                uploading ||
                aiProcessing
              }
              className="h-[34px] rounded-[8px] bg-[#1FAA73] px-[14px] text-[13px] font-medium text-white hover:bg-[#179764] disabled:bg-[#1FAA73]/30 disabled:text-white"
            >
              {saving ? "Saving..." : "Save"}
            </Button>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

