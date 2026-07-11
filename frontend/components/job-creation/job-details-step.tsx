"use client";

import { useEffect, useRef, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { Check, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { Checkbox } from "@/components/ui/checkbox";
import { Slider } from "@/components/ui/slider";
import { Upload, FileText, X, ChevronDown } from "lucide-react";
import { getLanguages } from "@/services/langService";
import {
  getProjectSourceLanguages,
  getProjectTargetLanguages,
} from "@/services/projectService";
import { uploadDocumentsBulkV2, cancelJobFile } from "@/services/jobService";
import { useCreateDraftJob } from "@/reactQuery/hooks/use-create-draft-job";
import { useUpdateDraftJob } from "@/reactQuery/hooks/use-update-draft-job";
import { shouldShowColumnMappingFields } from "@/lib/tabular-file";
import { toast } from "@/lib/toast";
import { getXliffUploadMapping } from "@/lib/xliff";
import { createUploadProgressController } from "@/lib/upload-progress";
import {
  extractHeadersBySheet,
  getDefaultSheetSelection,
  getHeadersForSheet,
  getSuggestedSourceColumn,
  getSuggestedTargetColumn,
  getUniqueStrings,
} from "@/lib/tabular-file";

interface Language {
  id: string | number;
  name: string;
  code: string;
}

interface JobDetailsStepProps {
  data: {
    jobName: string;
    sourceLanguage: string | number;
    targetLanguage: string | number;
    file: File | null;
    sourceColumn: string;
    targetColumn: string;
    includeHiddenRows: boolean;
    excludeLocked: boolean;
    headers: string[];
    headersBySheet?: Record<string, string[]>;
    // optional QA fields
    qaEnabled?: boolean;
    segmentSelectionMode?: "row_range" | "percentage" | "word_count";
    lowerSegmentRange?: string | number;
    upperSegmentRange?: string | number;
    percentageValue?: string | number;
    numberOfWordsValue?: string | number;
    segmentRangeError?: string | null;
    uploadedFileId?: number;
    selectedSheet?: string;
    sheets?: string[];
    totalSegments?: number;
    totalWords?: number;
    totalPercentage?: number;
    // For restored drafts - file info when we can't recreate File object
    fileInfo?: { name: string; size: number; url: string } | null;
  };
  onChange: (data: any) => void;
  projectId?: number;
}

function extractHeadersFromUploadResponse(responseHeaders: any): string[] {
  const headerCandidates = [
    responseHeaders,
    responseHeaders?.headers,
    responseHeaders?.columns,
    responseHeaders?.header_row,
    responseHeaders?.headerRow,
  ];

  for (const candidate of headerCandidates) {
    if (Array.isArray(candidate)) {
      return getUniqueStrings(candidate.filter((value): value is string => typeof value === "string"));
    }
  }

  return [];
}

function getFileNameWithoutExtension(fileName: string) {
  return fileName.split(".").slice(0, -1).join(".") || fileName;
}

export function JobDetailsStep({
  data,
  onChange,
  projectId,
}: JobDetailsStepProps) {
  const createDraftJobMutation = useCreateDraftJob();
  const updateDraftJobMutation = useUpdateDraftJob();
  const uniqueHeaders = getUniqueStrings(data.headers);

  const [sourceLanguages, setSourceLanguages] = useState<Language[]>([]);
  const [targetLanguages, setTargetLanguages] = useState<Language[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sourceLanguageOpen, setSourceLanguageOpen] = useState(false);
  const [targetLanguageOpen, setTargetLanguageOpen] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadStage, setUploadStage] = useState<"idle" | "uploading" | "processing">("idle");
  const hasUserEditedJobNameRef = useRef(false);
  const uploadProgressController = createUploadProgressController({
    setUploading,
    setUploadProgress,
    setUploadError,
  });

  // Local state for QA controls to ensure immediate UI response
  const [qaEnabledLocal, setQaEnabledLocal] = useState<boolean>(
    Boolean(data.qaEnabled)
  );
  const [lowerSegmentLocal, setLowerSegmentLocal] = useState<
    string | number | undefined
  >(data.lowerSegmentRange);
  const [upperSegmentLocal, setUpperSegmentLocal] = useState<
    string | number | undefined
  >(data.upperSegmentRange);
  const [segmentSelectionModeLocal, setSegmentSelectionModeLocal] = useState<
    "row_range" | "percentage" | "word_count"
  >(data.segmentSelectionMode || "row_range");
  const [percentageLocal, setPercentageLocal] = useState<string | number | undefined>(
    data.percentageValue
  );
  const [numberOfWordsLocal, setNumberOfWordsLocal] = useState<string | number | undefined>(
    data.numberOfWordsValue
  );

  const [lowerSegmentError, setLowerSegmentError] = useState<string | null>(
    null
  );
  const [upperSegmentError, setUpperSegmentError] = useState<string | null>(
    null
  );
  const [percentageError, setPercentageError] = useState<string | null>(null);
  const [numberOfWordsError, setNumberOfWordsError] = useState<string | null>(null);

  // Use totalSegments from parent data (persisted across step navigation)
  const totalSegments = data.totalSegments;
  const totalWords = data.totalWords;
  const totalPercentage = data.totalPercentage;

  const filterSummaryLabel =
    qaEnabledLocal
      ? totalSegments && totalSegments > 0
        ? `All Segments (${totalSegments} total)`
        : data.uploadedFileId
          ? "All Segments (loading segments...)"
          : "All Segments (segments will be available after file upload)"
      : segmentSelectionModeLocal === "percentage"
        ? totalPercentage && totalPercentage > 0
          ? `Percentage (${totalPercentage}%)`
          : "Percentage"
        : segmentSelectionModeLocal === "word_count"
          ? totalWords && totalWords > 0
            ? `Number of Words (${totalWords} total)`
            : "Number of Words"
          : totalSegments && totalSegments > 0
            ? `Row Range (${totalSegments} total)`
            : "Row Range";

  // Sync incoming data props into local state when data changes
  useEffect(() => {
    setQaEnabledLocal(Boolean(data.qaEnabled));
    setSegmentSelectionModeLocal(data.segmentSelectionMode || "row_range");
    setLowerSegmentLocal(data.lowerSegmentRange);
    setUpperSegmentLocal(data.upperSegmentRange);
    setPercentageLocal(data.percentageValue);
    setNumberOfWordsLocal(data.numberOfWordsValue);
  }, [
    data.qaEnabled,
    data.lowerSegmentRange,
    data.numberOfWordsValue,
    data.percentageValue,
    data.segmentSelectionMode,
    data.upperSegmentRange,
  ]);

  useEffect(() => {
    const nextSegmentRangeError =
      lowerSegmentError ||
      upperSegmentError ||
      percentageError ||
      numberOfWordsError ||
      null;
    if (data.segmentRangeError === nextSegmentRangeError) return;

    onChange({ ...data, segmentRangeError: nextSegmentRangeError });
  }, [
    data,
    data.segmentRangeError,
    lowerSegmentError,
    numberOfWordsError,
    onChange,
    percentageError,
    upperSegmentError,
  ]);

  useEffect(() => {
    const nextSegmentRangeError =
      lowerSegmentError ||
      upperSegmentError ||
      percentageError ||
      numberOfWordsError ||
      null;
    if (data.segmentRangeError === nextSegmentRangeError) return;

    onChange({ ...data, segmentRangeError: nextSegmentRangeError });
  }, [
    data,
    data.segmentRangeError,
    lowerSegmentError,
    numberOfWordsError,
    onChange,
    percentageError,
    upperSegmentError,
  ]);

  // Debug: Log when totalSegments changes
  useEffect(() => {
    console.debug("data.totalSegments changed to:", data.totalSegments);
  }, [data.totalSegments]);

  useEffect(() => {
    const headersBySheet = data.headersBySheet || {};
    const selectedSheet = data.selectedSheet;

    if (!selectedSheet || !headersBySheet[selectedSheet]) {
      return;
    }

    const nextHeaders = headersBySheet[selectedSheet];
    const nextSourceColumn =
      data.sourceColumn && nextHeaders.includes(data.sourceColumn)
        ? data.sourceColumn
        : getSuggestedSourceColumn(nextHeaders);
    const suggestedTargetColumn = getSuggestedTargetColumn(nextHeaders);
    const nextTargetColumn =
      data.targetColumn &&
      data.targetColumn !== nextSourceColumn &&
      nextHeaders.includes(data.targetColumn)
        ? data.targetColumn
        : suggestedTargetColumn !== nextSourceColumn
          ? suggestedTargetColumn
          : "";

    const headersChanged =
      data.headers.length !== nextHeaders.length ||
      data.headers.some((header, index) => header !== nextHeaders[index]);

    if (
      headersChanged ||
      data.sourceColumn !== nextSourceColumn ||
      data.targetColumn !== nextTargetColumn
    ) {
      onChange({
        ...data,
        headers: nextHeaders,
        sourceColumn: nextSourceColumn,
        targetColumn: nextTargetColumn,
      });
    }
  }, [
    data,
    data.headers,
    data.headersBySheet,
    data.selectedSheet,
    data.sourceColumn,
    data.targetColumn,
    onChange,
  ]);

  const acceptedFormats = [
    ".xlf",
    ".xliff",
    ".mqxliff",
    ".mxliff",
    ".sdlxliff",
    ".xlsx",
    ".csv",
    ".tsv",
  ];
  // Get file name from either File object or restored fileInfo
  const fileName = data.file?.name || data.fileInfo?.name || "";

  const needsColumnMapping = shouldShowColumnMappingFields(fileName);

  // Check if we have a file (either actual File or restored fileInfo)
  const hasFileData = data.file !== null || data.fileInfo !== null;

  // Check if we already have a draft job created for this flow
  const hasExistingDraftJob = Boolean(
    (data as any).draftJobId || (data as any).jobId
  );
  const showJobNameError = hasFileData && data.jobName.trim().length === 0;

  // Auto-fill job title once we have file + languages, but always render the field
  useEffect(() => {
    const hasFile = data.file !== null || data.fileInfo !== null;
    const hasSourceLanguage =
      data.sourceLanguage &&
      data.sourceLanguage !== "" &&
      data.sourceLanguage !== "0";
    const hasTargetLanguage =
      data.targetLanguage &&
      data.targetLanguage !== "" &&
      data.targetLanguage !== "0";

    console.log("Job Title Auto-fill Condition:", {
      hasFile,
      hasSourceLanguage,
      hasTargetLanguage,
    });

    if (
      hasFile &&
      hasSourceLanguage &&
      hasTargetLanguage &&
      !hasUserEditedJobNameRef.current &&
      (!data.jobName || data.jobName.trim() === "")
    ) {
      const currentFileName = data.file?.name || data.fileInfo?.name || "file";
      const fileNameWithoutExt =
        currentFileName.split(".").slice(0, -1).join(".") || currentFileName;

      const autoGeneratedTitle = fileNameWithoutExt;
      onChange({ ...data, jobName: autoGeneratedTitle });
    }
  }, [
    data.file,
    data.fileInfo,
    data.sourceLanguage,
    data.targetLanguage,
    data.jobName,
    onChange,
  ]);

  const isColumnMappingReady =
    needsColumnMapping &&
    (data.headers.length > 0 ||
      (data.sourceColumn && data.targetColumn) ||
      !!data.uploadedFileId);

  useEffect(() => {
    if (!projectId) return;

    setLoading(true);
    Promise.all([
      getProjectSourceLanguages(projectId),
      getProjectTargetLanguages(projectId),
    ])
      .then(([sourceRes, targetRes]) => {
        setSourceLanguages(sourceRes.source_languages || []);
        setTargetLanguages(targetRes.target_languages || []);

        // Pre-select the source language if there's only one
        if (
          sourceRes.source_languages &&
          sourceRes.source_languages.length === 1 &&
          !data.sourceLanguage
        ) {
          onChange({
            ...data,
            sourceLanguage: sourceRes.source_languages[0].id,
          });
        }

        setError(null);
      })
      .catch(() => {
        setError("Failed to load project languages");
      })
      .finally(() => setLoading(false));
  }, [projectId]);

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    const files = e.dataTransfer.files;
    if (files && files[0]) {
      handleFileSelect(files[0]);
    }
  };

  const handleFileSelect = async (file: File) => {
    const fileExtension = file.name.includes(".")
      ? `.${file.name.split(".").pop()?.toLowerCase()}`
      : "";
    if (!fileExtension || !acceptedFormats.includes(fileExtension)) {
      toast.error(
        `Unsupported file format "${fileExtension || file.name}". Supported formats: ${acceptedFormats.join(", ")}`
      );
      return;
    }

    uploadProgressController.start();
    setUploadStage("uploading");

    try {
      // Upload file to server via v2 bulk endpoint (single file in batch)
      const bulkRes = await uploadDocumentsBulkV2(
        [file],
        { includeHiddenRows: data.includeHiddenRows },
        {
          onUploadProgress: (progress) => {
            uploadProgressController.onProgress(progress);
            setUploadStage(progress.percent === 100 ? "processing" : "uploading");
          },
        },
      );

      const fileResult = bulkRes?.files?.[0];
      if (!fileResult) {
        throw new Error("Upload response did not include a file entry");
      }

      if (fileResult.parse_status === "failed" || fileResult.error) {
        const code = fileResult.error?.error_code ?? "PARSE_ERROR";
        const message =
          fileResult.error?.message ?? "Failed to parse the uploaded file.";
        toast.error(`${code}: ${message}`);
        uploadProgressController.fail(message);
        return;
      }

      const uploadedFileId = fileResult.id;
      const responseHeaders = fileResult.headers ?? {};
      let sheets: any =
        responseHeaders?.sheet_names || responseHeaders?.sheets || [];
      if (sheets && typeof sheets === "object" && !Array.isArray(sheets)) {
        sheets = Object.keys(sheets);
      }
      const total_segments =
        responseHeaders?.total_row ||
        responseHeaders?.total_rows ||
        responseHeaders?.total_segments ||
        0;
      const total_words = responseHeaders?.total_words || 0;
      const fullFilePercentage =
        responseHeaders?.percentage ||
        ((Number(total_segments) > 0 || Number(total_words) > 0) ? 100 : 0);

      const headersBySheet = extractHeadersBySheet(responseHeaders?.sheets);
      
      let finalHeaders = extractHeadersFromUploadResponse(responseHeaders);
      let finalSheets = sheets;
      let finalHeadersBySheet = headersBySheet;
      const xliffMapping = getXliffUploadMapping({
        fileName: file.name,
        responseHeaders,
        availableColumns: finalHeaders || [],
        sheets: Array.isArray(finalSheets) ? finalSheets : [],
      });

      if (xliffMapping) {
        finalHeaders = xliffMapping.columns;
        finalSheets = xliffMapping.sheets;
        finalHeadersBySheet = xliffMapping.sheets.reduce<Record<string, string[]>>(
          (accumulator, sheetName) => {
            accumulator[sheetName] = xliffMapping.columns;
            return accumulator;
          },
          {}
        );
      } else if (Object.keys(finalHeadersBySheet).length > 0) {
        const { sheetNames, selectedSheet } = getDefaultSheetSelection(
          finalHeadersBySheet,
          Array.isArray(finalSheets) ? finalSheets : []
        );
        finalSheets = sheetNames;
        finalHeaders = getHeadersForSheet(finalHeadersBySheet, selectedSheet, finalHeaders);
      }

      const selectedSheet =
        Array.isArray(finalSheets) && finalSheets.length > 0 ? finalSheets[0] : undefined;
      const sourceCol = xliffMapping?.sourceColumn || getSuggestedSourceColumn(finalHeaders);
      const suggestedTargetCol =
        xliffMapping?.targetColumn || getSuggestedTargetColumn(finalHeaders);
      const targetCol = suggestedTargetCol !== sourceCol ? suggestedTargetCol : "";

      console.debug(
        "Upload Response - total_segments:",
        total_segments,
        "Full response:",
        bulkRes
      );

      if (!uploadedFileId) {
        throw new Error("Failed to get uploaded file ID");
      }

      uploadProgressController.complete();
      setUploadStage("processing");

      const finalTotalSegments =
        total_segments && Number(total_segments) > 0
          ? Number(total_segments)
          : undefined;

      console.debug("Setting totalSegments to:", finalTotalSegments);

      const uploadedFileName = fileResult.file_name || file.name;
      const uploadedFileNameWithoutExt =
        getFileNameWithoutExtension(uploadedFileName);

      // Prefer the backend-normalized upload file name. Draft job name can still override it.
      let generatedJobName: string | undefined = uploadedFileNameWithoutExt;

      // Create draft job after successful file upload (only if one does not exist yet)
      let createdDraftJobId: number | undefined = (data as any).draftJobId;
      if (projectId && !hasExistingDraftJob) {
        try {
          const draftJobResponse = await createDraftJobMutation.mutateAsync({
            job_name: uploadedFileNameWithoutExt,
            project_id: projectId,
            file_upload_id: uploadedFileId,
          });

          console.log("Draft job API response:", draftJobResponse);

          // Check for success - API returns "status": "success" (string) or "success": true (boolean)
          const isSuccess =
            draftJobResponse?.success === true ||
            (draftJobResponse as any)?.status === "success";
          const draftId = draftJobResponse?.data?.id;

          if (isSuccess && draftId) {
            console.log("Draft job created with ID:", draftId);
            createdDraftJobId = draftId;

            // Prefer the job name from the API (it may normalize or de-duplicate)
            const apiJobName = draftJobResponse?.data?.name;
            if (apiJobName && typeof apiJobName === "string") {
              generatedJobName = apiJobName;
            }
            
            // If we have total segments, update the draft job with all_segment: true
            if (finalTotalSegments && finalTotalSegments > 0) {
              try {
                await updateDraftJobMutation.mutateAsync({
                  id: draftId,
                  payload: { 
                    all_segment: true,
                    source_column: sourceCol || undefined,
                    target_column: targetCol || undefined
                  }
                });
                console.log("Draft job updated with all_segment: true and columns:", { sourceCol, targetCol });
              } catch (updateError) {
                console.error("Failed to update draft job with all_segment:", updateError);
              }
            }
          } else {
            console.warn("Draft job response missing success status or id:", draftJobResponse);
          }
        } catch (draftError: any) {
          console.error("Draft job creation error:", draftError);

          // Check if it's a 409 conflict error (duplicate job name)
          if (draftError?.status === 409 || draftError?.payload?.error?.status_code === 409) {
            // Show user-friendly error message
            toast.error("This file has already been uploaded. Please upload a different file.");

            // Remove the uploaded file from state to allow user to upload again
            setUploading(false);
            setUploadProgress(0);
            setUploadStage("idle");
            setUploadError("This file has already been uploaded. Please upload a different file.");

            // Reset the file state
            onChange({
              ...data,
              file: null,
              fileInfo: null,
              headers: [],
              headersBySheet: {},
              sourceColumn: "",
              targetColumn: "",
              excludeLocked: false,
              uploadedFileId: undefined,
              sheets: [],
              selectedSheet: undefined,
              totalSegments: undefined,
              totalWords: undefined,
              totalPercentage: undefined,
              jobName: "",
            });

            // Exit early - don't continue with file processing
            return;
          } else {
            // For other errors, just log them
            console.error("Draft job creation failed:", draftError);
          }
        }
      }

      // If a draft already exists (draftId present in URL/form), update it
      // with the newly uploaded file ID so the backend stays in sync.
      if (hasExistingDraftJob && uploadedFileId) {
        const existingDraftId =
          (data as any).draftJobId || (data as any).jobId;
        try {
          await updateDraftJobMutation.mutateAsync({
            id: existingDraftId,
            payload: {
              file_upload_id: uploadedFileId,
              source_column: sourceCol || undefined,
              target_column: targetCol || undefined
            },
          });
          console.log(
            "Existing draft job updated with new file_upload_id and columns:",
            { uploadedFileId, sourceCol, targetCol }
          );
        } catch (updateFileError) {
          console.error(
            "Failed to update existing draft job with new file_upload_id:",
            updateFileError
          );
        }
      }

      // Fallback: if, for some reason, we didn't get/compute a name from the API,
      // still use a sensible default based on the uploaded file.
      if (!generatedJobName) {
        generatedJobName = getFileNameWithoutExtension(file.name);
      }

      onChange({
        ...data,
        file,
        // The draft API name is the source of truth for uploaded files.
        jobName: generatedJobName || data.jobName,
        headers: finalHeaders || [],
        headersBySheet: finalHeadersBySheet,
        sourceColumn: sourceCol || "",
        targetColumn: targetCol || "",
        excludeLocked: false,
        uploadedFileId: uploadedFileId,
        sheets: finalSheets,
        selectedSheet,
        // store total segments in parent data so it persists across step navigation
        totalSegments: finalTotalSegments,
        totalWords: total_words && Number(total_words) > 0 ? Number(total_words) : undefined,
        totalPercentage:
          fullFilePercentage && Number(fullFilePercentage) > 0
            ? Number(fullFilePercentage)
            : undefined,
        // Set qaEnabled to true when we have segments
        qaEnabled: finalTotalSegments && finalTotalSegments > 0 ? true : data.qaEnabled,
        // pass the draft job ID to parent for URL update
        draftJobId: createdDraftJobId,
        jobId: createdDraftJobId,
      });
    } catch (err: any) {
      console.error("File upload error:", err);
      const serverCode =
        typeof err?.payload?.error_code === "string"
          ? err.payload.error_code
          : undefined;
      const serverMessage =
        (typeof err?.payload?.message === "string" && err.payload.message) ||
        (typeof err?.message === "string" && err.message) ||
        "Failed to upload file. Please try again.";
      const toastMsg = serverCode
        ? `${serverCode}: ${serverMessage}`
        : serverMessage;
      uploadProgressController.fail(toastMsg);
      toast.error(toastMsg);
    } finally {
      uploadProgressController.finish();
      setUploadStage("idle");
    }
  };

  const removeFile = async () => {
    // Call cancel API if we have a job ID
    const jobId = (data as any).jobId || (data as any).draftJobId;
    if (jobId) {
      try {
        await cancelJobFile(jobId);
        console.log("File cancellation successful for job:", jobId);
      } catch (err) {
        console.error("Failed to cancel file on server:", err);
        toast.error("Failed to cancel file on server.");
      }
    }

    // Reset all upload-related state
    setUploading(false);
    setUploadProgress(0);
    setUploadStage("idle");
    setUploadError(null);

    onChange({
      ...data,
      file: null,
      fileInfo: null,
      headers: [],
      headersBySheet: {},
      sourceColumn: "",
      targetColumn: "",
      excludeLocked: false,
      uploadedFileId: undefined,
      sheets: [],
      selectedSheet: undefined,
      totalSegments: undefined,
      totalWords: undefined,
      totalPercentage: undefined,
      // Keep jobName and draft/job identifiers so the existing draft
      // continues to be used and the name is preserved.
    });
  };

  return (
    <div className="space-y-6">
      <Card className="overflow-hidden rounded-[10px] border border-[#f0f2f4] bg-white shadow-none">
        <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-[rgba(8,31,64,0.02)] px-4 py-[14px]">
          <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">
            Source &amp; target languages
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-5 px-4 py-5">
        {/* Language Selection - Moved above file upload */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-2">
            <Label
              htmlFor="sourceLanguage"
              className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
            >
              Source Language *
            </Label>
            <Popover
              open={sourceLanguageOpen}
              onOpenChange={setSourceLanguageOpen}
            >
              <PopoverTrigger asChild>
                <Button
                  variant="outline"
                  role="combobox"
                  aria-expanded={sourceLanguageOpen}
                  disabled={loading || !!error}
                  className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] font-normal text-[#081f40] hover:bg-[#fafbfb] focus:border-[#1faa73] focus:ring-[#1faa73]"
                >
                  {data.sourceLanguage
                    ? sourceLanguages.find(
                      (lang) =>
                        String(lang.id) === String(data.sourceLanguage)
                    )?.name || "Select source language"
                    : loading
                      ? "Loading languages..."
                      : error
                        ? error
                        : "Select source language"}
                  <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                </Button>
              </PopoverTrigger>
              <PopoverContent
                className="w-[var(--radix-popover-trigger-width)] p-0"
                style={{ zIndex: 9999 }}
              >
                <Command>
                  <CommandInput
                    placeholder="Search source language..."
                    className="h-9"
                  />
                  <CommandList
                    className="max-h-[300px] overflow-y-auto"
                    style={{ maxHeight: "300px" }}
                  >
                    <CommandEmpty>No language found.</CommandEmpty>
                    <CommandGroup>
                      {sourceLanguages.map((lang) => (
                        <CommandItem
                          key={lang.id}
                          value={lang.name}
                          disabled={
                            String(lang.id) === String(data.targetLanguage)
                          }
                          onSelect={() => {
                            onChange({
                              ...data,
                              sourceLanguage: String(lang.id),
                            });
                            setSourceLanguageOpen(false);
                          }}
                        >
                          <Check
                            className={cn(
                              "mr-2 h-4 w-4",
                              String(data.sourceLanguage) === String(lang.id)
                                ? "opacity-100"
                                : "opacity-0"
                            )}
                          />
                          <div className="flex items-center gap-2">
                            <span className="bg-gray-200 text-gray-700 text-xs px-2 py-1 rounded-full font-mono">
                              {lang.code.toUpperCase()}
                            </span>
                            {lang.name}
                          </div>
                        </CommandItem>
                      ))}
                    </CommandGroup>
                  </CommandList>
                </Command>
              </PopoverContent>
            </Popover>
          </div>

          <div className="space-y-2">
            <Label
              htmlFor="targetLanguage"
              className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
            >
              Target Language *
            </Label>
            <Popover
              open={targetLanguageOpen}
              onOpenChange={setTargetLanguageOpen}
            >
              <PopoverTrigger asChild>
                <Button
                  variant="outline"
                  role="combobox"
                  aria-expanded={targetLanguageOpen}
                  disabled={loading || !!error}
                  className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] font-normal text-[#081f40] hover:bg-[#fafbfb] focus:border-[#1faa73] focus:ring-[#1faa73]"
                >
                  {data.targetLanguage
                    ? targetLanguages.find(
                      (lang) =>
                        String(lang.id) === String(data.targetLanguage)
                    )?.name || "Select target language"
                    : loading
                      ? "Loading languages..."
                      : error
                        ? error
                        : "Select target language"}
                  <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
                </Button>
              </PopoverTrigger>
              <PopoverContent
                className="w-[var(--radix-popover-trigger-width)] p-0"
                style={{ zIndex: 9999 }}
              >
                <Command>
                  <CommandInput
                    placeholder="Search target language..."
                    className="h-9"
                  />
                  <CommandList
                    className="max-h-[300px] overflow-y-auto"
                    style={{ maxHeight: "300px" }}
                  >
                    <CommandEmpty>No target language found.</CommandEmpty>
                    <CommandGroup>
                      {targetLanguages.map((lang) => (
                        <CommandItem
                          key={lang.id}
                          value={lang.name}
                          onSelect={() => {
                            onChange({ ...data, targetLanguage: lang.id });
                            setTargetLanguageOpen(false);
                          }}
                        >
                          <Check
                            className={cn(
                              "mr-2 h-4 w-4",
                              String(data.targetLanguage) === String(lang.id)
                                ? "opacity-100"
                                : "opacity-0"
                            )}
                          />
                          <div className="flex items-center gap-2">
                            <span className="bg-gray-200 text-gray-700 text-xs px-2 py-1 rounded-full font-mono">
                              {lang.code.toUpperCase()}
                            </span>
                            {lang.name}
                          </div>
                        </CommandItem>
                      ))}
                    </CommandGroup>
                  </CommandList>
                </Command>
              </PopoverContent>
            </Popover>
          </div>
        </div>

        {/* File Upload Section */}
        <div className="space-y-3">
          <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
            Source File *
          </Label>
          {!hasFileData ? (
            <div
              className={`rounded-[10px] border bg-[#fafbfb] px-[14px] py-[16px] text-center transition-all duration-200 ${
                uploadError
                  ? "border-red-400"
                  : dragActive
                    ? "border-[#1faa73] bg-[#eff9f4]"
                    : "border-[rgba(8,31,64,0.04)] hover:border-[#d9dde2]"
              }`}
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
            >
              <Upload className="mx-auto mb-4 h-10 w-10 text-[#9aa5b1]" />
              <p className="mb-2 text-[15px] font-medium text-[#081f40]">
                Drop your file here, or{" "}
                <label className="cursor-pointer text-[#1faa73] hover:underline">
                  browse
                  <input
                    type="file"
                    className="hidden"
                    accept={acceptedFormats.join(",")}
                    onChange={(e) =>
                      e.target.files?.[0] && handleFileSelect(e.target.files[0])
                    }
                    disabled={uploading}
                  />
                </label>
              </p>
              <p className="text-[12px] text-[#526279]">
                Supported formats: {acceptedFormats.join(", ")}
              </p>
              {uploading && (
                <div className="mt-4 space-y-2">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-[#526279]">
                      {uploadStage === "processing" ? "Processing..." : "Uploading..."}
                    </span>
                    <span className="font-medium text-[#1faa73]">
                      {uploadProgress}%
                    </span>
                  </div>
                  <div className="w-full bg-gray-200 rounded-full h-2">
                    <div
                      className={cn(
                        "h-2 rounded-full bg-[#1faa73] transition-all duration-300 ease-out",
                      )}
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                </div>
              )}
              {uploadError && (
                <p className="mt-3 text-[12px] text-red-600">{uploadError}</p>
              )}
            </div>
          ) : (
            <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-[16px]">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <FileText className="h-7 w-7 text-[#1faa73]" />
                  <div>
                    <p className="text-[13px] font-medium text-[#081f40]">
                      {data.file?.name || data.fileInfo?.name || "Unknown file"}
                    </p>
                    <p className="text-[11px] text-[#526279]">
                      {data.file
                        ? `${(data.file.size / 1024 / 1024).toFixed(2)} MB`
                        : data.fileInfo?.size
                          ? `${(data.fileInfo.size / 1024 / 1024).toFixed(2)} MB`
                          : "Size not available"}
                    </p>
                    {data.uploadedFileId && (
                      <p className="text-[11px] text-[#1faa73]">
                        {data.fileInfo ? "Restored from draft" : "Uploaded successfully"}
                      </p>
                    )}
                  </div>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={removeFile}
                  className="h-7 w-7 rounded-full p-0 text-[#526279] hover:bg-white"
                >
                  <X className="w-4 h-4" />
                </Button>
              </div>
            </div>
          )}
        </div>

      </CardContent>
      </Card>

      {hasFileData && needsColumnMapping && (
        <Card className="overflow-hidden rounded-[10px] border border-[#f0f2f4] bg-white shadow-none">
          <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-[rgba(8,31,64,0.02)] px-4 py-[14px]">
            <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">
              Column mapping
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-5 px-4 py-5">
            {data.sheets && data.sheets.length > 1 && (
              <div className="space-y-2">
                <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                  Sheet *
                </Label>
                <Select
                  value={data.selectedSheet}
                  onValueChange={(value) =>
                    onChange({ ...data, selectedSheet: value })
                  }
                  disabled={!isColumnMappingReady}
                >
                  <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40] focus:border-[#1faa73] focus:ring-[#1faa73]">
                    <SelectValue placeholder="Select sheet" />
                  </SelectTrigger>
                  <SelectContent>
                    {data.sheets.map((sheet) => (
                      <SelectItem key={sheet} value={sheet}>
                        {sheet}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                  Source Column *
                </Label>
                <Select
                  value={data.sourceColumn}
                  onValueChange={(value) =>
                    onChange({ ...data, sourceColumn: value })
                  }
                  disabled={!isColumnMappingReady}
                >
                  <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40] focus:border-[#1faa73] focus:ring-[#1faa73]">
                    <SelectValue
                      placeholder={
                        isColumnMappingReady
                          ? "Select source column"
                          : "Loading columns..."
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {data.sourceColumn &&
                      !uniqueHeaders.includes(data.sourceColumn) && (
                        <SelectItem
                          key={data.sourceColumn}
                          value={data.sourceColumn}
                        >
                          {data.sourceColumn}
                        </SelectItem>
                      )}
                    {isColumnMappingReady &&
                      uniqueHeaders.map((header) => (
                        <SelectItem
                          key={header}
                          value={header}
                          disabled={header === data.targetColumn}
                        >
                          {header}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                  Target Column *
                </Label>
                <Select
                  value={data.targetColumn}
                  onValueChange={(value) =>
                    onChange({ ...data, targetColumn: value })
                  }
                  disabled={!isColumnMappingReady}
                >
                  <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40] focus:border-[#1faa73] focus:ring-[#1faa73]">
                    <SelectValue
                      placeholder={
                        isColumnMappingReady
                          ? "Select target column"
                          : "Loading columns..."
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    {data.targetColumn &&
                      !uniqueHeaders.includes(data.targetColumn) && (
                        <SelectItem
                          key={data.targetColumn}
                          value={data.targetColumn}
                        >
                          {data.targetColumn}
                        </SelectItem>
                      )}
                    {isColumnMappingReady &&
                      uniqueHeaders.map((header) => (
                        <SelectItem
                          key={header}
                          value={header}
                          disabled={header === data.sourceColumn}
                        >
                          {header}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

          {hasFileData && (
            <div className="w-full max-w-[319px] space-y-2">
              <Label
                htmlFor="jobName"
                className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
              >
                Job name *
              </Label>
              <Input
                id="jobName"
                value={data.jobName}
                onChange={(e) => {
                  hasUserEditedJobNameRef.current = true;
                  onChange({ ...data, jobName: e.target.value });
                }}
                placeholder="Enter job name"
                aria-invalid={showJobNameError}
                className={cn(
                  "h-9 rounded-[6px] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]",
                  showJobNameError
                    ? "border-[#cf492c] focus:border-[#cf492c] focus:ring-[#cf492c]"
                    : "border-[#ececee] focus:border-[#1faa73] focus:ring-[#1faa73]",
                )}
              />
              {showJobNameError && (
                <p className="text-[12px] text-[#cf492c]">Job name is required.</p>
              )}
            </div>
          )}

        {hasFileData && (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Checkbox
                  id="qa-enabled"
                  checked={qaEnabledLocal}
                  disabled={(!totalSegments || totalSegments <= 0) && !data.uploadedFileId}
                  onCheckedChange={(checked) => {
                    const val = Boolean(checked);
                    setQaEnabledLocal(val);
                    if (val) {
                      setLowerSegmentError(null);
                      setUpperSegmentError(null);
                      onChange({ ...data, qaEnabled: val, segmentRangeError: null });
                      return;
                    }

                    onChange({ ...data, qaEnabled: val });
                  }}
                  className="rounded-[4px] border-[#d7dde5] text-white shadow-none data-[state=checked]:border-[#081f40] data-[state=checked]:bg-[#081f40] data-[state=checked]:shadow-[0px_1px_2px_0px_rgba(0,0,0,0.1)] focus-visible:ring-[#081f40]"
                />
                <Label
                  htmlFor="qa-enabled"
                  className="text-[13px] font-medium text-[#526279]"
                >
                  {filterSummaryLabel}
                </Label>
              </div>
            </div>

            {totalSegments !== undefined && totalSegments > 0 && !qaEnabledLocal && (
              <div className="rounded-[10px] border border-[#f0f2f4] bg-white p-4">
                <div className="space-y-2">
                  <h4 className="text-[13px] font-medium text-[#081f40]">
                    Segment Selection
                  </h4>
                  <p className="text-[13px] text-[rgba(82,98,121,0.7)]">
                    Choose how you want to limit processing when all segments are
                    not selected.
                  </p>
                </div>

                <div
                  role="radiogroup"
                  aria-label="Segment selection mode"
                  className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3"
                >
                  {[
                    { value: "row_range", label: "Row range" },
                    { value: "percentage", label: "Percentage" },
                    { value: "word_count", label: "Number of words" },
                  ].map((option) => {
                    const isSelected = segmentSelectionModeLocal === option.value;

                    return (
                      <button
                        key={option.value}
                        type="button"
                        role="radio"
                        aria-checked={isSelected}
                        onClick={() => {
                          const value = option.value as "row_range" | "percentage" | "word_count";
                          setSegmentSelectionModeLocal(value);
                          setLowerSegmentError(null);
                          setUpperSegmentError(null);
                          setPercentageError(null);
                          setNumberOfWordsError(null);
                          onChange({
                            ...data,
                            segmentSelectionMode: value,
                            percentageValue:
                              value === "percentage"
                                ? data.percentageValue || 25
                                : data.percentageValue,
                            segmentRangeError: null,
                          });
                        }}
                        className={cn(
                          "flex h-9 items-center gap-2 rounded-[8px] border bg-[#fafbfb] px-[10px] py-2 text-left text-[13px] font-normal text-[#081f40] transition-colors",
                          isSelected
                            ? "border-[#1faa73] bg-[rgba(31,170,115,0.06)]"
                            : "border-[#ececee] hover:bg-[#f5f8f6]"
                        )}
                      >
                        <span
                          aria-hidden="true"
                          className={cn(
                            "relative inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border bg-white",
                            isSelected ? "border-[#667085]" : "border-[#98A2B3]"
                          )}
                        >
                          {isSelected ? (
                            <span className="h-[6px] w-[6px] rounded-[1px] bg-[#667085]" />
                          ) : null}
                        </span>
                        <span>{option.label}</span>
                      </button>
                    );
                  })}
                </div>

                {segmentSelectionModeLocal === "row_range" && (
                  <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div className="space-y-1">
                      <Label
                        htmlFor="lowerSegment"
                        className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
                      >
                        Lower segment
                      </Label>
                      <Input
                        id="lowerSegment"
                        type="number"
                        min={1}
                        max={totalSegments}
                        placeholder="e.g., 1"
                        value={String(lowerSegmentLocal ?? "")}
                        onChange={(e) => {
                          const raw = e.target.value;
                          setLowerSegmentLocal(raw);

                          if (!raw || raw === "") {
                            setLowerSegmentError(null);
                            onChange({
                              ...data,
                              lowerSegmentRange: 0,
                              segmentRangeError: null,
                            });
                            return;
                          }

                          const n = parseInt(raw, 10);
                          if (Number.isNaN(n) || n < 1) {
                            const message = "Enter a valid integer ≥ 1";
                            setLowerSegmentError(message);
                            onChange({
                              ...data,
                              lowerSegmentRange: raw,
                              segmentRangeError: message,
                            });
                            return;
                          }

                          if (totalSegments && n > totalSegments) {
                            const message = `Value must be between 1 and ${totalSegments}`;
                            setLowerSegmentError(message);
                            onChange({
                              ...data,
                              lowerSegmentRange: n,
                              segmentRangeError: message,
                            });
                            return;
                          }

                          const upperVal = upperSegmentLocal
                            ? parseInt(String(upperSegmentLocal), 10)
                            : null;
                          if (upperVal && n > upperVal) {
                            const message = "Lower cannot be greater than Upper";
                            setLowerSegmentError(message);
                            onChange({
                              ...data,
                              lowerSegmentRange: n,
                              segmentRangeError: message,
                            });
                            return;
                          }

                          setLowerSegmentError(null);
                          onChange({
                            ...data,
                            lowerSegmentRange: n,
                            segmentRangeError: upperSegmentError || null,
                          });
                        }}
                        className={cn(
                          "h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus:border-[#1faa73] focus:ring-[#1faa73]",
                          lowerSegmentError ? "border-red-400" : "border-gray-300"
                        )}
                        aria-label="Lower segment range"
                      />
                      {lowerSegmentError && (
                        <p className="mt-1 text-xs text-red-600">
                          {lowerSegmentError}
                        </p>
                      )}
                    </div>

                    <div className="space-y-1">
                      <Label
                        htmlFor="upperSegment"
                        className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
                      >
                        Upper segment
                      </Label>
                      <Input
                        id="upperSegment"
                        type="number"
                        min={1}
                        max={totalSegments}
                        placeholder="e.g., 100"
                        value={String(upperSegmentLocal ?? "")}
                        onChange={(e) => {
                          const raw = e.target.value;
                          setUpperSegmentLocal(raw);

                          if (!raw || raw === "") {
                            setUpperSegmentError(null);
                            onChange({
                              ...data,
                              upperSegmentRange: 0,
                              segmentRangeError: null,
                            });
                            return;
                          }

                          const n = parseInt(raw, 10);
                          if (Number.isNaN(n) || n < 1) {
                            const message = "Enter a valid integer ≥ 1";
                            setUpperSegmentError(message);
                            onChange({
                              ...data,
                              upperSegmentRange: raw,
                              segmentRangeError: message,
                            });
                            return;
                          }

                          if (totalSegments && n > totalSegments) {
                            const message = `Value must be between 1 and ${totalSegments}`;
                            setUpperSegmentError(message);
                            onChange({
                              ...data,
                              upperSegmentRange: n,
                              segmentRangeError: message,
                            });
                            return;
                          }

                          const lowerVal = lowerSegmentLocal
                            ? parseInt(String(lowerSegmentLocal), 10)
                            : null;
                          if (lowerVal && n < lowerVal) {
                            const message = "Upper cannot be less than Lower";
                            setUpperSegmentError(message);
                            onChange({
                              ...data,
                              upperSegmentRange: n,
                              segmentRangeError: message,
                            });
                            return;
                          }

                          setUpperSegmentError(null);
                          onChange({
                            ...data,
                            upperSegmentRange: n,
                            segmentRangeError: lowerSegmentError || null,
                          });
                        }}
                        className={cn(
                          "h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus:border-[#1faa73] focus:ring-[#1faa73]",
                          upperSegmentError ? "border-red-400" : "border-gray-300"
                        )}
                        aria-label="Upper segment range"
                      />
                      {upperSegmentError && (
                        <p className="mt-1 text-xs text-red-600">
                          {upperSegmentError}
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {segmentSelectionModeLocal === "percentage" && (
                  <div className="mt-4 rounded-[8px] border border-[#eef2f6] bg-[#fbfcfd] p-4">
                    <div className="flex items-center justify-between gap-4">
                      <div>
                        <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                          Percentage
                        </Label>
                        <p className="mt-1 text-[12px] text-[rgba(82,98,121,0.7)]">
                          Process the first percentage of segments from the file.
                        </p>
                      </div>
                      <span className="min-w-[56px] text-right text-[13px] font-medium text-[#081f40]">
                        {Number(percentageLocal || 25).toFixed(1).replace(/\.0$/, "")}%
                      </span>
                    </div>
                    <div className="mt-4">
                      <Slider
                        value={[Number(percentageLocal || 25)]}
                        min={0.1}
                        max={100}
                        step={0.1}
                        className="[&_[data-slot=slider-track]]:bg-[#dff3e8] [&_[data-slot=slider-range]]:bg-[#1faa73] [&_[data-slot=slider-thumb]]:border-[#1faa73] [&_[data-slot=slider-thumb]]:bg-white [&_[data-slot=slider-thumb]]:shadow-[0_0_0_3px_rgba(31,170,115,0.12)]"
                        onValueChange={(value) => {
                          const nextValue = Number((value[0] ?? 25).toFixed(1));
                          setPercentageLocal(nextValue);
                          setPercentageError(null);
                          onChange({
                            ...data,
                            percentageValue: nextValue,
                            segmentRangeError: null,
                          });
                        }}
                        aria-label="Percentage segment selection"
                      />
                    </div>
                    {percentageError && (
                      <p className="mt-2 text-xs text-red-600">
                        {percentageError}
                      </p>
                    )}
                  </div>
                )}

                {segmentSelectionModeLocal === "word_count" && (
                  <div className="mt-4 space-y-1">
                    <Label
                      htmlFor="numberOfWordsValue"
                      className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
                    >
                      Number of words
                    </Label>
                    <Input
                      id="numberOfWordsValue"
                      type="number"
                      min={1}
                      placeholder="e.g., 5000"
                      value={String(numberOfWordsLocal ?? "")}
                      onChange={(e) => {
                        const raw = e.target.value;
                        setNumberOfWordsLocal(raw);

                        if (!raw || raw === "") {
                          setNumberOfWordsError(null);
                          onChange({
                            ...data,
                            numberOfWordsValue: 0,
                            segmentRangeError: null,
                          });
                          return;
                        }

                        const n = parseInt(raw, 10);
                        if (Number.isNaN(n) || n < 1) {
                          const message = "Enter a valid integer ≥ 1";
                          setNumberOfWordsError(message);
                          onChange({
                            ...data,
                            numberOfWordsValue: raw,
                            segmentRangeError: message,
                          });
                          return;
                        }

                        if (totalWords && n > totalWords) {
                          const message = `Value must be between 1 and ${totalWords}`;
                          setNumberOfWordsError(message);
                          onChange({
                            ...data,
                            numberOfWordsValue: n,
                            segmentRangeError: message,
                          });
                          return;
                        }

                        setNumberOfWordsError(null);
                        onChange({
                          ...data,
                          numberOfWordsValue: n,
                          segmentRangeError: null,
                        });
                      }}
                      className={cn(
                        "h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus:border-[#1faa73] focus:ring-[#1faa73]",
                        numberOfWordsError ? "border-red-400" : "border-gray-300"
                      )}
                      aria-label="Number of words selection"
                    />
                    {numberOfWordsError && (
                      <p className="mt-1 text-xs text-red-600">
                        {numberOfWordsError}
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
    </div>
  );
}
