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
import { Check, ChevronsUpDown, Loader2, Upload, FileText, X, Sparkles, Copy } from "lucide-react";
import dynamic from "next/dynamic";
import "easymde/dist/easymde.min.css";
import "@/styles/editor-preview.css";
import { useSingleStyleGuide, useUpdateStyleGuide, useUploadStyleGuideFiles } from "@/reactQuery/hooks/use-style-guide";
import { toast } from "@/lib/toast";
import type { Resource } from "@/types/resources";
import { getLanguages, Language } from "@/services/langService";
import { getStyleGuideStatus, getStyleGuide, processStyleGuideWithAI } from "@/services/jobService";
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
import { resourceSuccessToastOptions } from "@/lib/resource-toast";
import { createUploadProgressController } from "@/lib/upload-progress";

const SimpleMDE = dynamic(() => import("react-simplemde-editor"), { ssr: false });

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
  resource: Resource | null;
  clientId: number;
};

export default function EditStyleGuideModal({
  open,
  onOpenChange,
  onConfirm,
  resource,
  clientId,
}: Props) {
  const [styleGuideName, setStyleGuideName] = useState<string>("");
  const [styleGuideText, setStyleGuideText] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Language states
  const [sourceLanguages, setSourceLanguages] = useState<Language[]>([]);
  const [targetLanguages, setTargetLanguages] = useState<Language[]>([]);
  const [sourceSel, setSourceSel] = useState<number | undefined>();
  const [targetSel, setTargetSel] = useState<number | undefined>();
  const [sourceOpen, setSourceOpen] = useState(false);
  const [targetOpen, setTargetOpen] = useState(false);
  const [sourceSearch, setSourceSearch] = useState("");
  const [targetSearch, setTargetSearch] = useState("");
  const [sourcePage, setSourcePage] = useState(1);
  const [targetPage, setTargetPage] = useState(1);
  const [hasMoreSource, setHasMoreSource] = useState(true);
  const [hasMoreTarget, setHasMoreTarget] = useState(true);
  const [isSearching, setIsSearching] = useState(false);
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [searchTimeout, setSearchTimeout] = useState<NodeJS.Timeout | null>(null);

  // File Upload states
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [extractedText, setExtractedText] = useState<string>("");
  const [dragActive, setDragActive] = useState(false);
  const [aiProcessing, setAiProcessing] = useState(false);
  const [aiProcessed, setAiProcessed] = useState(false);
  const [isReplacingFile, setIsReplacingFile] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const uploadProgressController = createUploadProgressController({
    setUploading,
    setUploadProgress,
    setUploadError: setError,
  });

  // React Query hooks
  const { data: styleGuideData, isLoading: loading, error: fetchError } =
    useSingleStyleGuide(clientId, Number(resource?.id || 0), open && !!resource);

  const updateStyleGuideMutation = useUpdateStyleGuide();
  const uploadFilesMutation = useUploadStyleGuideFiles();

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
      if (!append) {
        if (type === 'source') setSourceLanguages([]);
        else setTargetLanguages([]);
      }
    } finally {
      setIsSearching(false);
      setIsLoadingMore(false);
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
    if (!file || !clientId || !resource?.id) {
      setError("Invalid file, client ID or resource ID");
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

      console.log('[StyleGuide Edit] Uploading new file:', uploadPayload);

      const uploadRes = await uploadFilesMutation.mutateAsync({
        clientId,
        payload: uploadPayload,
        onUploadProgress: uploadProgressController.onProgress,
      });

      uploadProgressController.complete();

      if (uploadRes.status !== "success") {
        throw new Error(uploadRes.message || "Failed to upload style guide file");
      }

      setExtractedText(uploadRes.data.extracted_text);
      toast.success("Style guide uploaded successfully", resourceSuccessToastOptions);
    } catch (err: any) {
      console.error("Upload failed", err);
      uploadProgressController.fail(err?.message || "Upload failed");
    } finally {
      uploadProgressController.finish();
    }
  };

  const handleAIProcess = async () => {
    if (!resource?.id) return;

    setAiProcessing(true);
    setError(null);

    try {
      console.log("[StyleGuide Edit] Starting AI processing for ID:", resource.id);

      await processStyleGuideWithAI(Number(resource.id));

      let attempts = 0;
      const maxAttempts = 60;
      while (attempts < maxAttempts) {
        const statusRes = await getStyleGuideStatus(Number(resource.id));
        const status = (statusRes?.status || (statusRes as any)?.data?.status || "").toString().toLowerCase();

        if (status === "completed") {
          const sgRes = await getStyleGuide(Number(resource.id));
          const contentBackup = (sgRes as any)?.data?.content_backup || (sgRes as any)?.content_backup || "";
          setStyleGuideText(contentBackup);
          setExtractedText(contentBackup);
          toast.success("AI processing completed", resourceSuccessToastOptions);
          setAiProcessed(true);
          break;
        }

        if (status === "failed") {
          setError("AI processing failed. Please try again.");
          toast.error("AI processing failed.");
          break;
        }

        await new Promise((r) => setTimeout(r, 2000));
        attempts += 1;
      }

      if (attempts >= maxAttempts) {
        setError("AI processing timed out.");
        toast.error("Processing timeout.");
      }
    } catch (error: any) {
      console.error("[StyleGuide Edit] AI processing error:", error);
      setError("Failed to process style guide with AI.");
    } finally {
      setAiProcessing(false);
    }
  };

  const handleCopyText = () => {
    if (extractedText) {
      setStyleGuideText(extractedText);
      toast.success("Text copied to style guide input", resourceSuccessToastOptions);
    }
  };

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

  // Set form data when style guide data is loaded
  useEffect(() => {
    if (open && resource) {
      setError(null);

      // Fetch initial languages if not already loaded
      if (sourceLanguages.length === 0) fetchLanguages("", "source", 1, false);
      if (targetLanguages.length === 0) fetchLanguages("", "target", 1, false);

      // If we don't have data yet, we can set the name from the resource prop
      if (!styleGuideData) {
        setStyleGuideName(resource.name || "");
      }

      // Set content and other fields when data is loaded from API
      if (styleGuideData?.data) {
        setStyleGuideName(styleGuideData.data.name || resource.name || "");
        // Prefer raw_content (latest user-edited text) over content_backup
        // (AI-summary or initial extraction snapshot). Falls back so newly
        // uploaded files that haven't been edited still display the AI/extracted text.
        const content = styleGuideData.data.raw_content || styleGuideData.data.content_backup || "";
        setStyleGuideText(content);
        
        // Set language selections from API data
        if (styleGuideData.data.source_language?.id) {
          setSourceSel(styleGuideData.data.source_language.id);
          // Ensure the language is in our list
          if (!sourceLanguages.find(l => l.id === styleGuideData.data.source_language.id)) {
            setSourceLanguages(prev => [...prev, styleGuideData.data.source_language as Language]);
          }
        }
        if (styleGuideData.data.target_language?.id) {
          setTargetSel(styleGuideData.data.target_language.id);
          // Ensure the language is in our list
          if (!targetLanguages.find(l => l.id === styleGuideData.data.target_language.id)) {
            setTargetLanguages(prev => [...prev, styleGuideData.data.target_language as Language]);
          }
        }
      }
    } else if (!open) {
      // Reset state when closing
      setStyleGuideName("");
      setStyleGuideText("");
      setSourceSel(undefined);
      setTargetSel(undefined);
      setSelectedFile(null);
      setIsReplacingFile(false);
      setExtractedText("");
      setAiProcessed(false);
      setError(null);
    }
  }, [open, resource, styleGuideData]);

  // Handle fetch errors
  useEffect(() => {
    if (fetchError) {
      console.error("[EditStyleGuide] Failed to fetch style guide:", fetchError);
      setError("Failed to load style guide content");
      toast.error("Failed to load style guide content");
    }
  }, [fetchError]);

  const handleSave = async () => {
    if (!resource || !styleGuideName.trim() || !styleGuideText.trim()) {
      if (!styleGuideName.trim()) {
        setError("Please enter a style guide name");
      } else if (!styleGuideText.trim()) {
        setError("Please add style guide content");
      }
      return;
    }

    // Use selected language IDs or fall back to API data
    const finalSourceId = sourceSel || styleGuideData?.data?.source_language?.id;
    const finalTargetId = targetSel || styleGuideData?.data?.target_language?.id;

    if (!finalSourceId || !finalTargetId) {
      setError("Please select source and target languages");
      toast.error("Language information is missing");
      return;
    }

    setSaving(true);
    setError(null);
    
    try {
      console.log('[EditStyleGuide] Updating style guide:', resource.id);

      // Use the new PATCH API with client context
      await updateStyleGuideMutation.mutateAsync({
        clientId,
        styleGuideId: Number(resource.id),
        payload: {
          name: styleGuideName.trim(),
          source_language_id: finalSourceId,
          target_language_id: finalTargetId,
          content_backup: styleGuideText.trim(),
          raw_content: styleGuideText.trim(),
          is_saved: true,
        },
      });

      toast.success("Style guide updated successfully", resourceSuccessToastOptions);
      onConfirm();
      onOpenChange(false);
    } catch (err: any) {
      console.error("Failed to update style guide:", err);
      const errorMessage = err?.message || "Failed to update style guide. Please try again.";
      setError(errorMessage);
      toast.error(errorMessage);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(openVal: boolean) => {
        if (saving || loading) return; // Prevent closing while saving or loading
        onOpenChange(openVal);
      }}
    >
      <DialogContent 
        className="flex max-h-[90vh] flex-col overflow-hidden rounded-[14px] border-[#ECECEE] p-0 shadow-[0px_41px_16px_rgba(0,0,0,0.01),0px_23px_14px_rgba(0,0,0,0.02),0px_10px_10px_rgba(0,0,0,0.04),0px_3px_6px_rgba(0,0,0,0.04)] sm:max-w-3xl"
        onInteractOutside={(e) => {
          if (saving || loading) e.preventDefault();
        }}
        onEscapeKeyDown={(e) => {
          if (saving || loading) e.preventDefault();
        }}
      >
        <DialogHeader className="border-b border-[#F0F2F4] px-5 py-4 shrink-0">
          <DialogTitle className="text-[15px] font-semibold text-[#081F40]">
            Edit style guide
          </DialogTitle>
        </DialogHeader>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-5">
          {/* Name Field */}
          <div className="space-y-2">
            <Label className="text-sm font-medium text-gray-700">
              Style Guide Name *
            </Label>
            <Input
              type="text"
              placeholder="Enter style guide name"
              value={styleGuideName}
              onChange={(e) => setStyleGuideName(e.target.value)}
              className="h-10"
              required
              disabled={loading}
            />
          </div>

          {/* Language Selectors */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label className="text-sm font-medium text-gray-700">
                Source Language *
              </Label>
              <Popover open={sourceOpen} onOpenChange={setSourceOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={sourceOpen}
                    disabled={loading}
                    className="w-full justify-between h-10 rounded-lg border-gray-300"
                  >
                    {sourceSel
                      ? sourceLanguages.find((l) => l.id === sourceSel)?.name ||
                        "Select source language"
                      : "Select source language"}
                    <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  className="w-[var(--radix-popover-trigger-width)] p-0"
                  style={{ zIndex: 9999 }}
                >
                  <Command shouldFilter={false}>
                    <CommandInput
                      placeholder="Search source language..."
                      className="h-9"
                      value={sourceSearch}
                      onValueChange={(v) => searchLanguages(v, 'source')}
                    />
                    <CommandList 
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
                              <span className="bg-gray-200 text-gray-700 text-xs px-2 py-1 rounded-full font-mono">
                                {lang.code?.toUpperCase()}
                              </span>
                              {lang.name}
                            </div>
                          </CommandItem>
                        ))}
                        {isLoadingMore && hasMoreSource && (
                          <div className="flex items-center justify-center p-2">
                            <Loader2 className="h-4 w-4 animate-spin text-gray-500" />
                            <span className="ml-2 text-sm text-gray-500">Loading more...</span>
                          </div>
                        )}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>

            <div className="space-y-2">
              <Label className="text-sm font-medium text-gray-700">
                Target Language *
              </Label>
              <Popover open={targetOpen} onOpenChange={setTargetOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="outline"
                    role="combobox"
                    aria-expanded={targetOpen}
                    disabled={loading}
                    className="w-full justify-between h-10 rounded-lg border-gray-300"
                  >
                    {targetSel
                      ? targetLanguages.find((l) => l.id === targetSel)?.name ||
                        "Select target language"
                      : "Select target language"}
                    <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  className="w-[var(--radix-popover-trigger-width)] p-0"
                  style={{ zIndex: 9999 }}
                >
                  <Command shouldFilter={false}>
                    <CommandInput
                      placeholder="Search target language..."
                      className="h-9"
                      value={targetSearch}
                      onValueChange={(v) => searchLanguages(v, 'target')}
                    />
                    <CommandList 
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
                              <span className="bg-gray-200 text-gray-700 text-xs px-2 py-1 rounded-full font-mono">
                                {lang.code?.toUpperCase()}
                              </span>
                              {lang.name}
                            </div>
                          </CommandItem>
                        ))}
                        {isLoadingMore && hasMoreTarget && (
                          <div className="flex items-center justify-center p-2">
                            <Loader2 className="h-4 w-4 animate-spin text-gray-500" />
                            <span className="ml-2 text-sm text-gray-500">Loading more...</span>
                          </div>
                        )}
                      </CommandGroup>
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>
          </div>

          {/* File Upload Section */}
          <div className="space-y-2">
            <Label className="text-sm font-medium text-gray-700">
              Style Guide File
            </Label>
            
            {!isReplacingFile && styleGuideData?.data ? (
              <div className="border rounded-lg p-2 bg-white">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <FileText className="w-5 h-5 text-[#00ab7d]" />
                    <div>
                      <p className="text-sm font-medium text-gray-900">
                        {styleGuideData.data.name}
                      </p>
                      <p className="text-xs text-gray-500">
                        {styleGuideData.data.is_multi_file 
                          ? "Multi-file style guide" 
                          : "Original style guide file"}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="p-1 rounded hover:bg-gray-200"
                    onClick={() => {
                      setIsReplacingFile(true);
                      setStyleGuideText("");
                      setExtractedText("");
                    }}
                    aria-label="Replace file"
                  >
                    <X className="w-4 h-4 text-gray-600" />
                  </button>
                </div>
              </div>
            ) : (
              <>
                <input
                  ref={inputRef}
                  type="file"
                  className="hidden"
                  onChange={handleFileChange}
                  accept=".pdf,.doc,.docx,.txt"
                />
                <div
                  onDrop={handleDrop}
                  onDragOver={(e) => e.preventDefault()}
                  onDragEnter={handleDrag}
                  onDragLeave={handleDrag}
                  className={`w-full border-2 border-dashed border-gray-300 rounded-lg p-4 text-center ${
                    uploading
                      ? "cursor-not-allowed opacity-50"
                      : dragActive
                      ? "border-[#00ab7d] bg-[#00ab7d]/5"
                      : "cursor-pointer"
                  }`}
                  role="button"
                  aria-label="Drop file here"
                  onClick={() =>
                    !uploading &&
                    inputRef.current?.click()
                  }
                >
                  {!selectedFile || uploading ? (
                    <div className="flex flex-col items-center justify-center gap-3">
                      <Upload className="w-6 h-6 text-gray-400" />
                      <p className="text-sm font-medium text-gray-900">
                        Drop your file here, or{" "}
                        <span className="text-[#00ab7d] cursor-pointer hover:underline">
                          browse
                        </span>
                      </p>
                      <p className="text-xs text-gray-500">
                        Supports PDF, DOC, DOCX, TXT files
                      </p>
                      {uploading && (
                        <div className="mt-4 space-y-2 w-full">
                          <div className="flex items-center justify-between text-sm">
                            <span className="text-gray-600">Uploading...</span>
                            <span className="text-[#00ab7d] font-medium">
                              {uploadProgress}%
                            </span>
                          </div>
                          <div className="w-full bg-gray-200 rounded-full h-2">
                            <div
                              className="bg-[#00ab7d] h-2 rounded-full transition-all duration-300 ease-out"
                              style={{ width: `${uploadProgress}%` }}
                            />
                          </div>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="border rounded-lg p-2 bg-white">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <FileText className="w-5 h-5 text-[#00ab7d]" />
                          <div>
                            <p className="text-sm font-medium text-gray-900">
                              {selectedFile.name}
                            </p>
                            <p className="text-xs text-gray-500">
                              {(selectedFile.size / 1024 / 1024).toFixed(2)} MB
                            </p>
                          </div>
                        </div>
                        <button
                          type="button"
                          className="p-1 rounded hover:bg-gray-200"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedFile(null);
                            setExtractedText("");
                            setStyleGuideText("");
                            setAiProcessed(false);
                          }}
                          aria-label="Remove file"
                        >
                          <X className="w-4 h-4 text-gray-600" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>

          {/* Action Buttons for Uploaded File */}
          {selectedFile && (
            <div className="flex gap-2">
              <Button
                onClick={handleAIProcess}
                disabled={aiProcessing || uploading}
                className="flex-1 bg-[#00ab7d] hover:bg-[#00ab7d]/90 text-white h-9 rounded-md disabled:bg-gray-300 disabled:cursor-not-allowed"
              >
                {aiProcessing ? (
                  <>
                    <Loader2 className="w-3 h-3 animate-spin mr-2" />
                    Processing...
                  </>
                ) : (
                  <>
                    <Sparkles className="w-3 h-3 mr-2" />
                    {aiProcessed ? "Re-process with AI" : "AI Summarize"}
                  </>
                )}
              </Button>

              {extractedText && (
                <Button
                  onClick={handleCopyText}
                  variant="outline"
                  className="flex-1 h-9 rounded-md"
                  disabled={aiProcessing || uploading}
                >
                  <Copy className="w-3 h-3 mr-2" />
                  Copy Text
                </Button>
              )}
            </div>
          )}

          {/* Style Guide Text Input */}
          <div className="space-y-2">
            <Label className="text-sm font-medium text-gray-700">
              Style Guide Content *
            </Label>
            {loading ? (
              <div className="border rounded-lg p-12 flex items-center justify-center bg-gray-50">
                <div className="flex flex-col items-center gap-3">
                  <div className="w-8 h-8 border-4 border-[#00ab7d] border-t-transparent rounded-full animate-spin" />
                  <p className="text-sm text-gray-600">Loading style guide content...</p>
                </div>
              </div>
            ) : (
              <div className="[&_.CodeMirror]:min-h-[300px] [&_.CodeMirror-scroll]:min-h-[300px] [&_.CodeMirror-scroll]:overflow-y-auto">
                <SimpleMDE
                  value={styleGuideText}
                  onChange={setStyleGuideText}
                  options={editorOptions}
                />
              </div>
            )}
            <div className="space-y-2">
              <p className="text-xs text-gray-500">
                Provide detailed instructions about tone, style, terminology, and formatting requirements. Markdown formatting supported.
              </p>
              <div className="flex items-center justify-between gap-3">
                {/* Progress bar */}
                <div className="flex-1 h-1.5 bg-gray-200 rounded-full overflow-hidden">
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
                    : 'text-gray-600'
                }`}>
                  <span className="font-semibold">
                    {styleGuideText.length.toLocaleString()}
                  </span>
                  <span className="text-gray-400">/</span>
                  <span className="text-gray-500">20,000</span>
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

          {error && (
            <div className="p-3 rounded-lg border border-red-200 bg-red-50 text-sm text-red-700">
              {error}
            </div>
          )}
        </div>

        <div className="flex h-14 shrink-0 items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={saving || loading}
            className="h-[34px] rounded-[8px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] text-[13px] font-medium text-[#384A65]"
          >
            Cancel
          </Button>
          <Button
            onClick={handleSave}
            disabled={
              !styleGuideName.trim() ||
              !styleGuideText.trim() ||
              saving ||
              loading
            }
            className="h-[34px] rounded-[8px] bg-[#1FAA73] px-[14px] text-[13px] font-medium text-white hover:bg-[#179764] disabled:bg-[#1FAA73]/30 disabled:text-white"
          >
            {saving ? "Saving..." : "Update"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
