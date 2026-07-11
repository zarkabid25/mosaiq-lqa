"use client";

import { useState, useEffect, useRef } from "react";
import { Button } from "./ui/button";
import {
  ArrowLeft,
  ChevronRight,
  FileChartColumnIncreasing,
  Upload,
  BookOpenText,
  Palette,
  Sparkles,
  FolderOpen,
  GitFork,
  ShieldCheck,
} from "lucide-react";
import { JobDetailsStep } from "./job-creation/job-details-step";
import { FileUploadStep } from "./job-creation/file-upload-step";
import { TermBaseStep } from "./job-creation/term-base-step";
import { StyleGuideStep } from "./job-creation/style-guide-step";
import { TranslationMemoryStep } from "./job-creation/translation-memory-step";
import { WorkflowStep } from "./job-creation/humans-config-step";
import { ChooseModelsStep } from "./job-creation/choose-models-step";
import QualityFrameworkStep from "./job-creation/quality-framework-step";
import { StepNavigation } from "./job-creation/step-navigation";
import { useRouter, useSearchParams } from "next/navigation";
import { UpdateDraftJobPayload, getJobFileDetails } from "@/services/jobService";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/errorUtils";
import { useGetDraftJob } from "@/reactQuery/hooks/use-get-draft-job";
import { useUpdateDraftJob } from "@/reactQuery/hooks/use-update-draft-job";
import {
  extractHeadersBySheet,
  getDefaultSheetSelection,
  getHeadersForSheet,
} from "@/lib/tabular-file";
import { useSidebarState } from "@/hooks/use-sidebar-state";

// Step name mapping from API to component step indices
// The API's current_step indicates which step the user is currently ON (not the next step)
// Steps: 0=Job Details, 1=Term Base, 2=Style Guide, 3=Quality Framework, 4=Workflow, 5=AI Config
const STEP_MAP: Record<string, number> = {
  'file_uploaded': 0,                    // Job Details step (file just uploaded)
  'job_detailed_completed': 0,           // Job Details step (all fields filled)
  'term_base_completed': 1,              // Term Base step
  'style_guide_completed': 2,            // Style Guide step
  'quality_framework_completed': 3,      // Quality Framework step
  'workflow_completed': 4,               // Workflow step
  'ai_configuration_completed': 5,       // AI Configuration step
};

interface JobCreationFlowProps {
  project: {
    id: number;
    project_name: string;
    client: {
      id: number;
      user_info: {
        id: number;
        email: string;
        first_name: string;
        last_name: string;
      };
      industry: string;
    };
    source_languages: Array<{ id: number; name: string; code: string }>;
    target_languages: Array<{ id: number; name: string; code: string }>;
  };
  onBack: () => void;
  onSubmit: (data: any) => void;
  draftId?: number;
}

export function JobCreationFlow({
  project,
  onBack,
  onSubmit,
  draftId: draftIdProp,
}: JobCreationFlowProps) {
  const { sidebarOpen } = useSidebarState();
  const [currentStep, setCurrentStep] = useState(0);
  // Track the furthest step the user has reached so we can keep those steps clickable
  const [maxAvailableStep, setMaxAvailableStep] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const router = useRouter();
  const searchParams = useSearchParams();

  // Always read draftId from URL to handle navigation and ensure fresh data
  const draftIdParam = searchParams.get('draftId');
  const draftId = draftIdParam ? parseInt(draftIdParam, 10) : (draftIdProp || undefined);
  // Track the draftId that existed on initial render so we can
  // distinguish between "editing an existing draft" vs "new draft created after upload"
  const initialDraftIdRef = useRef<number | undefined>(draftId);
  const [draftJobId, setDraftJobId] = useState<number | undefined>(draftId);
  const [isDraftLoaded, setIsDraftLoaded] = useState(false); // Always start as false to trigger restoration
  const [lastProcessedDraftId, setLastProcessedDraftId] = useState<number | undefined>(undefined);

  // Draft job hooks - always fetch fresh data (no caching)
  const { data: draftJobData, isLoading: isDraftLoading, refetch: refetchDraftJob } = useGetDraftJob(draftId || 0);
  const updateDraftJobMutation = useUpdateDraftJob();

  // Reset draft loaded state when draftId changes (handles browser navigation and fresh loads)
  useEffect(() => {
    if (draftId && draftId !== lastProcessedDraftId) {
      console.log("Draft ID changed or component mounted with draftId:", draftId);
      setIsDraftLoaded(false);
      setLastProcessedDraftId(draftId);
      setDraftJobId(draftId);
      // Force refetch to get fresh data
      if (draftId) {
        refetchDraftJob();
      }
    } else if (!draftId) {
      // No draftId means new job creation
      setIsDraftLoaded(true);
      setLastProcessedDraftId(undefined);
    }
  }, [draftId, lastProcessedDraftId, refetchDraftJob]);

  const [formData, setFormData] = useState({
    // Step 1: Job Details (now includes file upload)
    jobName: "",
    sourceLanguage: "",
    targetLanguage: [] as (string | number)[],
    file: null as File | null,
    sourceColumn: "",
    targetColumn: "",
    includeHiddenRows: false,
    excludeLocked: false,
    headers: [] as string[],
    headersBySheet: {} as Record<string, string[]>,
    selectedSheet: undefined as string | undefined,
    sheets: [] as string[],
    uploadedFileId: undefined as number | undefined,
    jobId: undefined as number | undefined,
    // File info for restoration (when we can't recreate File object)
    fileInfo: null as { name: string; size: number; url: string } | null,

    // QA fields (for JobDetailsStep)
    qaEnabled: true,
    totalSegments: 0,
    totalWords: 0,
    totalPercentage: 100,
    segmentSelectionMode: "row_range" as
      | "row_range"
      | "percentage"
      | "word_count",
    lowerSegmentRange: undefined as string | number | undefined,
    upperSegmentRange: undefined as string | number | undefined,
    percentageValue: undefined as string | number | undefined,
    numberOfWordsValue: undefined as string | number | undefined,
    segmentRangeError: null as string | null,

    // Step 2: Term Base (removed file upload)
    termBase: {
      isActive: false,
      file: null as File | null,
      sourceHeader: "",
      targetHeader: "",
      fuzzyScore: 75,
      minimumFuzzyLength: 5,
      headers: [] as string[],
      selectedTemplate: "",
      selectedTermBase: "",
      customName: "",
      termBaseId: undefined as number | undefined,
    },

    // Step 3: Style Guide
    styleGuide: {
      files: [] as File[],
      styleGuidePrompt: "",
      selectedTemplate: "",
      selectedTemplateName: "",
      isGenerating: false,
    },

    // Step 3 (sibling card): Translation Memory ("References").
    // Rendered alongside Style Guide; saved in the same draft-update call
    // (case 2 in saveDraftForStep) with payload field translation_memory_id.
    translationMemory: {
      isActive: false,
      selectedTranslationMemoryId: null as number | null,
    },

    // Step 4: Workflow
    humanConfig: {
      translator: "" as string | number,
      reviewer: "" as string | number,
      arbitrator: "" as string | number,
    },

    // Step 5: Quality Framework
    qualityFramework: {
      selectedFrameworkId: undefined as number | undefined,
    },

    // Step 6: Choose Models
    models: {
      agent1: {
        provider: "" as string | number,
        model: "" as string | number,
        temperature: 1,
        batchSize: 50,
      },
      agent2: {
        provider: "" as string | number,
        model: "" as string | number,
        temperature: 1,
        batchSize: 50,
      },
    },
  });

  // Restore form data from draft when loaded
  useEffect(() => {
    // Check if we have draft data to restore
    // Handle both response formats: { data: {...} } or direct data object
    const draftData = draftJobData?.data;

    if (draftId && draftData && !isDraftLoaded) {
      console.log("=== RESTORING DRAFT DATA ===");
      console.log("Draft ID:", draftId);
      console.log("Full draft data:", draftData);
      console.log("Current step from API:", draftData.current_step);

      // Determine the step to navigate to based on current_step
      const stepIndex = STEP_MAP[draftData.current_step] || 0;
      console.log("Mapped step index:", stepIndex);
      setCurrentStep(stepIndex);
      // Ensure all steps up to the API-reported current step stay enabled
      setMaxAvailableStep((prev) => Math.max(prev, stepIndex));

      // Build the restored form data
      const draftJobName = draftData.name || "";

      // Extract file details from file_upload_data if available
      const fileUploadData = draftData.file_upload_data;
      const restoredHeadersBySheet = extractHeadersBySheet(
        fileUploadData?.sheets || fileUploadData?.headers?.sheets
      );
      const restoredSheetSelection = getDefaultSheetSelection(
        restoredHeadersBySheet,
        fileUploadData?.headers?.sheet_names || []
      );
      const restoredSheets = restoredSheetSelection.sheetNames;
      const restoredSelectedSheet = restoredSheetSelection.selectedSheet;
      const restoredHeaders = getHeadersForSheet(
        restoredHeadersBySheet,
        restoredSelectedSheet,
        []
      );
      const restoredTotalSegments =
        fileUploadData?.headers?.total_row ||
        fileUploadData?.headers?.total_rows ||
        fileUploadData?.total_rows ||
        0;
      const restoredTotalWords = fileUploadData?.total_words || 0;
      const restoredTotalPercentage =
        fileUploadData?.percentage && Number(fileUploadData.percentage) > 0
          ? Number(fileUploadData.percentage)
          : restoredTotalSegments > 0 || restoredTotalWords > 0
            ? 100
            : 0;

      // Auto-assign columns if they are null in draft but found in headers
      let sourceColumn = draftData.source_column || "";
      let targetColumn = draftData.target_column || "";

      if (!sourceColumn && restoredHeaders.length > 0) {
        const sourceMatch = restoredHeaders.find((h: string) =>
          ["source", "source text", "original", "source_text"].includes(h.toLowerCase())
        );
        if (sourceMatch) sourceColumn = sourceMatch;
      }

      if (!targetColumn && restoredHeaders.length > 0) {
        const targetMatch = restoredHeaders.find((h: string) =>
          ["target", "target text", "translation", "target_text"].includes(h.toLowerCase())
        );
        if (targetMatch) targetColumn = targetMatch;
      }

      const restoredRowRange =
        (draftData.initial_row_number ?? 0) > 0 ||
        (draftData.final_row_number ?? 0) > 0;
      const restoredPercentage =
        (draftData.percentage ?? 0) > 0 ? draftData.percentage ?? undefined : undefined;
      const restoredWordCount =
        (draftData.number_of_words ?? 0) > 0
          ? draftData.number_of_words ?? undefined
          : undefined;
      const restoredSegmentSelectionMode =
        draftData.all_segment === false
          ? restoredRowRange
            ? "row_range"
            : restoredPercentage !== undefined
              ? "percentage"
              : restoredWordCount !== undefined
                ? "word_count"
                : "row_range"
          : "row_range";

      const restoredData = {
        jobName: draftJobName,
        // sourceLanguage and targetLanguage are handled inside setFormData
        sourceColumn: sourceColumn,
        targetColumn: targetColumn,
        uploadedFileId: draftData.file_upload_id || undefined,
        jobId: draftData.id,
        // Restore file info for display (we can't recreate the actual File object)
        fileInfo: draftData.file_upload ? {
          name: draftData.file_upload.original_name,
          size:
            draftData.file_upload.file_size_mb != null
              ? draftData.file_upload.file_size_mb * 1024 * 1024
              : 0,
          url: draftData.file_upload.file_url,
        } : null,
        // Restore headers and sheets from file_upload_data
        headers: restoredHeaders,
        headersBySheet: restoredHeadersBySheet,
        sheets: restoredSheets,
        selectedSheet: restoredSelectedSheet,
        // Restore QA/segment range fields
        qaEnabled: draftData.all_segment ?? true,
        segmentSelectionMode: restoredSegmentSelectionMode,
        lowerSegmentRange: draftData.initial_row_number || undefined,
        upperSegmentRange: draftData.final_row_number || undefined,
        percentageValue: restoredPercentage,
        numberOfWordsValue: restoredWordCount,
        totalSegments: restoredTotalSegments,
        totalWords: restoredTotalWords,
        totalPercentage: restoredTotalPercentage,
        // ... rest of the fields
        termBase: {
          isActive: !!draftData.term_base_id,
          file: null,
          sourceHeader: "",
          targetHeader: "",
          fuzzyScore: 75,
          minimumFuzzyLength: 5,
          headers: [],
          selectedTemplate: "",
          selectedTermBase: draftData.term_base_id ? String(draftData.term_base_id) : "",
          customName: "",
          termBaseId: draftData.term_base_id || undefined,
        },
        styleGuide: {
          files: [],
          styleGuidePrompt: "",
          selectedTemplate: draftData.style_guide_id ? String(draftData.style_guide_id) : "",
          selectedTemplateName: "",
          isGenerating: false,
        },
        translationMemory: {
          isActive: !!draftData.translation_memory_id,
          selectedTranslationMemoryId: draftData.translation_memory_id || null,
        },
        qualityFramework: {
          selectedFrameworkId: draftData.quality_framework_id || undefined,
        },
        humanConfig: {
          translator: draftData.translator_id ? String(draftData.translator_id) : "",
          reviewer: draftData.reviewer_id ? String(draftData.reviewer_id) : "",
          arbitrator: draftData.arbitrator_id ? String(draftData.arbitrator_id) : "",
        },
        models: {
          agent1: {
            provider: draftData.ai1_provider_id ? String(draftData.ai1_provider_id) : "",
            model: draftData.ai1_model_name || (draftData.ai1_model_id ? String(draftData.ai1_model_id) : ""),
            temperature: 1,
            batchSize: 50,
          },
          agent2: {
            provider: draftData.ai2_provider_id ? String(draftData.ai2_provider_id) : "",
            model: draftData.ai2_model_name || (draftData.ai2_model_id ? String(draftData.ai2_model_id) : ""),
            temperature: 1,
            batchSize: 50,
          },
        },
      };

      console.log("Restored form data:", restoredData);

      // Restore form data from draft, but preserve existing languages and totalSegments if already set
      setFormData(prev => {
        const next = {
          ...prev,
          ...restoredData,
          // Use restored totalSegments if it's available, otherwise keep what we have
          totalSegments: restoredData.totalSegments > 0 ? restoredData.totalSegments : prev.totalSegments,
          totalWords: restoredData.totalWords > 0 ? restoredData.totalWords : prev.totalWords,
          totalPercentage:
            restoredData.totalPercentage > 0 ? restoredData.totalPercentage : prev.totalPercentage,
        } as typeof prev;

        // If the draft has no source_language_id yet, keep whatever the user already selected
        if (!draftData.source_language_id && prev.sourceLanguage) {
          next.sourceLanguage = prev.sourceLanguage;
        } else if (draftData.source_language_id) {
          next.sourceLanguage = String(draftData.source_language_id);
        }

        // If the draft has no target_language_id yet, keep the user's current selection
        if (!draftData.target_language_id && prev.targetLanguage) {
          next.targetLanguage = prev.targetLanguage;
        } else if (draftData.target_language_id) {
          // Normalise to array form used elsewhere in this flow
          next.targetLanguage = [draftData.target_language_id];
        }

        return next;
      });

      // Also set the draftJobId state
      setDraftJobId(draftData.id);
      setIsDraftLoaded(true);

      // Only fetch total segments as a fallback if we didn't get them from file_upload_data
      if (draftData.id && draftData.file_upload_id && restoredTotalSegments === 0) {
        getJobFileDetails(draftData.id)
          .then((fileDetailsRes) => {
            if (fileDetailsRes.success && fileDetailsRes.data) {
              const totalSegs = fileDetailsRes.data.total_segments;
              console.log("Fetched total segments from file details:", totalSegs);
              if (totalSegs > 0) {
                setFormData((prev) => {
                  // Only update if we don't already have a valid totalSegments
                  if (prev.totalSegments && prev.totalSegments > 0) {
                    return prev; // Keep existing value from file upload
                  }
                  return {
                    ...prev,
                    totalSegments: totalSegs,
                  };
                });
              }
            }
          })
          .catch((err) => {
            console.warn("Could not fetch file details for total segments:", err);
          });
      }
    }
  }, [draftId, draftJobData, isDraftLoaded]);

  // Update URL with draftId when a new draft is created
  const updateUrlWithDraftId = (newDraftId: number) => {
    const url = new URL(window.location.href);
    url.searchParams.set('draftId', String(newDraftId));
    window.history.replaceState({}, '', url.toString());
    setDraftJobId(newDraftId);
  };

  const steps = [
    {
      title: "Job Details",
      subtitle: "Basic job information & file upload",
      icon: FileChartColumnIncreasing,
      component: JobDetailsStep,
    },
    {
      title: "Term Base",
      subtitle: "Configure terminology",
      icon: BookOpenText,
      component: TermBaseStep,
    },
    {
      title: "Style Guide",
      subtitle: "Define style requirements",
      icon: Palette,
      component: StyleGuideStep,
    },
    {
      title: "Quality Framework",
      subtitle: "Set QA standards",
      icon: ShieldCheck,
      component: QualityFrameworkStep,
    },
    {
      title: "Workflow",
      subtitle: "Assign translators & reviewers",
      icon: GitFork,
      iconClassName: "rotate-180",
      component: WorkflowStep,
    },

    {
      title: "AI Configuration",
      subtitle: "Configure AI agents",
      icon: Sparkles,
      component: ChooseModelsStep,
    },
  ];

  const isStepValid = (step: number) => {
    switch (step) {
      case 0:
        // Check if file upload, source language, target language, and column mapping are filled
        // For restored drafts, we check uploadedFileId OR file object
        const hasFile = formData.file !== null || formData.uploadedFileId !== undefined;
        const hasLanguages = formData.sourceLanguage && formData.targetLanguage &&
          (Array.isArray(formData.targetLanguage) ? formData.targetLanguage.length > 0 : true);
        const hasColumnMapping = formData.sourceColumn && formData.targetColumn;
        const rangeValidation = getSegmentFilterValidation();

        // If file and languages are filled, also check for job name and column mapping
        if (hasFile && hasLanguages) {
          return (
            formData.jobName.trim().length > 0 &&
            hasColumnMapping &&
            rangeValidation.valid &&
            !formData.segmentRangeError
          );
        }

        // Otherwise, just check the basic requirements
        return hasFile && hasLanguages && rangeValidation.valid && !formData.segmentRangeError;
      case 1:
        if (!formData.termBase.isActive) return true;
        // Allow proceeding if either:
        // 1. A new file is uploaded, configured, and saved with a unique glossary name, OR
        // 2. An existing termbase is selected
        const hasNewFile =
          formData.termBase.file &&
          formData.termBase.sourceHeader &&
          formData.termBase.targetHeader &&
          formData.termBase.customName &&
          formData.termBase.customName.trim().length > 0;
        const hasExistingTermBase =
          formData.termBase.selectedTermBase &&
          formData.termBase.selectedTermBase !== "";
        return hasNewFile || hasExistingTermBase;
      case 2:
        // Style Guide is optional. Translation Memory is also optional —
        // but if its toggle is on, the user must pick a TM before advancing.
        if (
          formData.translationMemory.isActive &&
          formData.translationMemory.selectedTranslationMemoryId == null
        ) {
          return false;
        }
        return true;
      case 3:
        return Boolean(formData.qualityFramework.selectedFrameworkId);
      case 4:
        // Workflow fields are optional
        return true;
      case 5:
        // AI Configuration (models) validation
        return (
          formData.models.agent1.provider &&
          formData.models.agent1.model &&
          formData.models.agent2.provider &&
          formData.models.agent2.model
        );
      default:
        return false;
    }
  };

  // Save draft for current step
  const saveDraftForStep = async (stepIndex: number): Promise<boolean> => {
    // Get the draft job ID - either from URL or from formData (set after file upload)
    const currentDraftId = draftJobId || formData.jobId;

    if (!currentDraftId) {
      console.log("No draft job ID available, skipping draft save");
      return true; // Allow proceeding without saving if no draft exists yet
    }

    let payload: UpdateDraftJobPayload = {};

    switch (stepIndex) {
      case 0: // Job Details
        const trimmedJobName = formData.jobName.trim();

        // Handle targetLanguage as either array or single value
        let targetLangId: number | undefined;
        if (Array.isArray(formData.targetLanguage) && formData.targetLanguage.length > 0) {
          targetLangId = Number(formData.targetLanguage[0]);
        } else if (formData.targetLanguage && !Array.isArray(formData.targetLanguage)) {
          targetLangId = Number(formData.targetLanguage);
        }

        // Include segment range fields when custom range is selected (qaEnabled is false)
        let initialRowNumber = 0;
        let finalRowNumber = 0;
        let percentage = 0;
        let numberOfWords = 0;

        if (!formData.qaEnabled) {
          const segmentFilterValidation = getSegmentFilterValidation();
          if (!segmentFilterValidation.valid || formData.segmentRangeError) {
            return false;
          }

          initialRowNumber = segmentFilterValidation.initialRowNumber ?? 0;
          finalRowNumber = segmentFilterValidation.finalRowNumber ?? 0;
          percentage = segmentFilterValidation.percentage ?? 0;
          numberOfWords = segmentFilterValidation.numberOfWords ?? 0;
        }

        payload = {
          job_name: trimmedJobName || undefined,
          source_language_id: formData.sourceLanguage ? Number(formData.sourceLanguage) : undefined,
          target_language_id: targetLangId,
          source_column: formData.sourceColumn || undefined,
          target_column: formData.targetColumn || undefined,
          all_segment: formData.qaEnabled,
          initial_row_number: initialRowNumber,
          final_row_number: finalRowNumber,
          percentage,
          number_of_words: numberOfWords,
        };
        break;
      case 1: // Term Base
        if (!formData.termBase.isActive) {
          // If term base is not enabled, send skip_term_base
          payload = {
            skip_term_base: true,
          };
        } else {
          // If term base is enabled, send term_base_id if available
          payload = {
            term_base_id: formData.termBase.termBaseId ||
              (formData.termBase.selectedTermBase ? Number(formData.termBase.selectedTermBase) : undefined),
          };
        }
        break;
      case 2: // Style Guide + Translation Memory (rendered as sibling cards)
        payload = {
          style_guide_id: formData.styleGuide.selectedTemplate
            ? Number(formData.styleGuide.selectedTemplate)
            : undefined,
        };
        if (formData.translationMemory.isActive) {
          if (formData.translationMemory.selectedTranslationMemoryId != null) {
            payload.translation_memory_id =
              formData.translationMemory.selectedTranslationMemoryId;
          }
        } else {
          payload.skip_translation_memory = true;
          payload.translation_memory_id = null;
        }
        break;
      case 3: // Quality Framework
        payload = {
          quality_framework_id: formData.qualityFramework.selectedFrameworkId || undefined,
        };
        break;
      case 4: // Workflow
        payload = {
          reviewer_id: formData.humanConfig.reviewer ? Number(formData.humanConfig.reviewer) : undefined,
          translator_id: formData.humanConfig.translator ? Number(formData.humanConfig.translator) : undefined,
          arbitrator_id: formData.humanConfig.arbitrator ? Number(formData.humanConfig.arbitrator) : undefined,
        };
        break;
      case 5: // AI Configuration
        payload = {
          ai1_provider_id: formData.models.agent1.provider ? Number(formData.models.agent1.provider) : undefined,
          ai1_model_name: formData.models.agent1.model ? String(formData.models.agent1.model) : undefined,
          ai2_provider_id: formData.models.agent2.provider ? Number(formData.models.agent2.provider) : undefined,
          ai2_model_name: formData.models.agent2.model ? String(formData.models.agent2.model) : undefined,
        };
        break;
      default:
        return true;
    }

    // Remove undefined values from payload
    const cleanPayload = Object.fromEntries(
      Object.entries(payload).filter(([_, value]) => value !== undefined)
    ) as UpdateDraftJobPayload;

    // Only call API if there's something to update
    if (Object.keys(cleanPayload).length === 0) {
      console.log("No data to update for step:", stepIndex);
      return true;
    }

    try {
      console.log("Saving draft for step:", stepIndex, "with payload:", cleanPayload);
      const response = await updateDraftJobMutation.mutateAsync({
        id: currentDraftId,
        payload: cleanPayload,
      });
      console.log("Draft save response:", response);
      return true;
    } catch (error: any) {
      console.error("Failed to save draft:", error);
      toast.error("Failed to save progress. Please try again.");
      return false;
    }
  };

  const submitStepOneForm = async () => {
    if (!isStepValid(0)) return;

    try {
      setIsSubmitting(true);
      setSubmitError(null);

      // Save draft data for step 0
      const saved = await saveDraftForStep(0);
      if (!saved) {
        return;
      }

      // Move to next step and update maxAvailableStep
      setCurrentStep((prev) => {
        const nextStep = prev + 1;
        setMaxAvailableStep((maxPrev) => Math.max(maxPrev, nextStep));
        return nextStep;
      });
    } catch (error: any) {
      let userFriendlyMessage =
        "An unexpected error occurred. Please try again.";

      if (error?.payload?.error?.details) {
        userFriendlyMessage = error.payload.error.details;
      }

      setSubmitError(userFriendlyMessage);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleFinalSubmission = async () => {
    console.log("handleFinalSubmission called");
    console.log("Current step:", currentStep);
    console.log("Is step valid:", isStepValid(currentStep));

    if (!isStepValid(currentStep)) {
      console.log("Step validation failed");
      return;
    }

    try {
      console.log("Completing job creation...");
      setIsSubmitting(true);
      setSubmitError(null);

      console.log("Form data for job creation:", formData);

      // All data has been saved via PATCH API in saveDraftForStep
      // No need to call createJob API - just show success and redirect

      // Show success toast
      toast.success(
        `Job "${formData.jobName}" created successfully!`
      );

      // Call the parent onSubmit to redirect
      onSubmit({
        ...formData,
      });
    } catch (error: any) {
      // Avoid noisy error overlay - keep logs concise
      const conciseMessage = getErrorMessage(error);
      console.warn("Job creation error:", conciseMessage);

      let userFriendlyMessage =
        "An unexpected error occurred. Please try again.";

      if (error?.payload?.error?.details) {
        userFriendlyMessage = error.payload.error.details;
      } else if (conciseMessage) {
        userFriendlyMessage = conciseMessage;
      } else if (typeof error === "string") {
        userFriendlyMessage = error;
      }

      // Show toast notification only
      toast.error(userFriendlyMessage);

      console.log("Error message:", userFriendlyMessage);
      // Don't set submitError to avoid showing error in the form box
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleNext = async () => {
    console.log("Current step before next:", currentStep);
    console.log("Total steps:", steps.length);
    console.log("Is current step valid:", isStepValid(currentStep));

    if (currentStep === 0) {
      await submitStepOneForm();
    } else if (currentStep < steps.length - 1) {
      // Save draft for current step before moving to next
      setIsSubmitting(true);
      try {
        const saved = await saveDraftForStep(currentStep);
        if (saved) {
          setCurrentStep((prev) => {
            const nextStep = prev + 1;
            setMaxAvailableStep((maxPrev) => Math.max(maxPrev, nextStep));
            console.log("Moving to step:", nextStep);
            return nextStep;
          });
        }
      } finally {
        setIsSubmitting(false);
      }
    } else {
      // Final step - save draft and create job
      console.log("On final step, calling handleFinalSubmission...");
      const saved = await saveDraftForStep(currentStep);
      if (saved) {
        await handleFinalSubmission();
      }
    }
  };

  const handleBack = () => {
    console.log("Current step before back:", currentStep);
    if (currentStep > 0) {
      setCurrentStep((prev) => {
        const nextStep = prev - 1;
        console.log("Moving to step:", nextStep);
        return nextStep;
      });
    }
  };

  const updateFormData = (stepData: any) => {
    console.log("updateFormData called for step:", currentStep);
    console.log("Step data received:", stepData);

    if (currentStep === 1) {
      setFormData((prev) => ({ ...prev, termBase: stepData }));
    } else if (currentStep === 2) {
      setFormData((prev) => ({ ...prev, styleGuide: stepData }));
    } else if (currentStep === 3) {
      // Step 3 is Quality Framework
      setFormData((prev) => ({ ...prev, qualityFramework: stepData }));
    } else if (currentStep === 4) {
      // Step 4 is Workflow (humanConfig)
      setFormData((prev) => ({ ...prev, humanConfig: stepData }));
    } else if (currentStep === 5) {
      // Step 5 is AI Configuration (models)
      setFormData((prev) => ({ ...prev, models: stepData }));
    } else {
      console.log("Updating step 0 data:", stepData);

      // Check if a new draft job was created (draftJobId in stepData)
      if (stepData.draftJobId && !draftJobId) {
        console.log("New draft job created with ID:", stepData.draftJobId);
        updateUrlWithDraftId(stepData.draftJobId);
      }

      setFormData((prev) => ({ ...prev, ...stepData }));
    }
  };

  const parseSegmentRangeValue = (value: string | number | undefined) => {
    if (value === undefined || value === null) return undefined;

    const raw = String(value).trim();
    if (!raw) return undefined;
    if (!/^\d+$/.test(raw)) return null;

    const parsed = Number(raw);
    return Number.isInteger(parsed) && parsed >= 1 ? parsed : null;
  };

  const parsePercentageValue = (value: string | number | undefined) => {
    if (value === undefined || value === null) return undefined;

    const raw = String(value).trim();
    if (!raw) return undefined;

    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  };

  const getSegmentFilterValidation = () => {
    if (formData.qaEnabled || !formData.totalSegments || formData.totalSegments <= 0) {
      return {
        valid: true,
        initialRowNumber: undefined as number | undefined,
        finalRowNumber: undefined as number | undefined,
        percentage: undefined as number | undefined,
        numberOfWords: undefined as number | undefined,
      };
    }

    if (formData.segmentSelectionMode === "row_range") {
      const lower = parseSegmentRangeValue(formData.lowerSegmentRange);
      const upper = parseSegmentRangeValue(formData.upperSegmentRange);

      if (lower === null || upper === null) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      if (lower === undefined && upper === undefined) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      if (lower !== undefined && lower > formData.totalSegments) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      if (upper !== undefined && upper > formData.totalSegments) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      if (lower !== undefined && upper === undefined) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      if (lower !== undefined && upper !== undefined && lower > upper) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      return {
        valid: true,
        initialRowNumber: lower ?? (upper !== undefined ? 1 : undefined),
        finalRowNumber: upper,
        percentage: undefined,
        numberOfWords: undefined,
      };
    }

    if (formData.segmentSelectionMode === "percentage") {
      const percentage = parsePercentageValue(formData.percentageValue);

      if (percentage === null || percentage === undefined) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      if (percentage < 0.1 || percentage > 100) {
        return {
          valid: false,
          initialRowNumber: undefined,
          finalRowNumber: undefined,
          percentage: undefined,
          numberOfWords: undefined,
        };
      }

      return {
        valid: true,
        initialRowNumber: undefined,
        finalRowNumber: undefined,
        percentage,
        numberOfWords: undefined,
      };
    }

    const numberOfWords = parseSegmentRangeValue(formData.numberOfWordsValue);
    if (numberOfWords === null || numberOfWords === undefined) {
      return {
        valid: false,
        initialRowNumber: undefined,
        finalRowNumber: undefined,
        percentage: undefined,
        numberOfWords: undefined,
      };
    }

    if (formData.totalWords && numberOfWords > formData.totalWords) {
      return {
        valid: false,
        initialRowNumber: undefined,
        finalRowNumber: undefined,
        percentage: undefined,
        numberOfWords: undefined,
      };
    }

    return {
      valid: true,
      initialRowNumber: undefined,
      finalRowNumber: undefined,
      percentage: undefined,
      numberOfWords,
    };
  };

  const getStepData = () => {
    if (currentStep === 0) {
      return {
        jobName: formData.jobName,
        sourceLanguage: formData.sourceLanguage,
        targetLanguage: formData.targetLanguage,
        file: formData.file,
        sourceColumn: formData.sourceColumn,
        targetColumn: formData.targetColumn,
        includeHiddenRows: formData.includeHiddenRows,
        excludeLocked: formData.excludeLocked,
        headers: formData.headers,
        uploadedFileId: formData.uploadedFileId,
        // identifiers so JobDetailsStep knows if a draft already exists
        draftJobId: (formData as any).draftJobId,
        jobId: formData.jobId,
        // include QA fields so the step receives current values
        qaEnabled: formData.qaEnabled,
        lowerSegmentRange: formData.lowerSegmentRange,
        upperSegmentRange: formData.upperSegmentRange,
        segmentSelectionMode: formData.segmentSelectionMode,
        percentageValue: formData.percentageValue,
        numberOfWordsValue: formData.numberOfWordsValue,
        segmentRangeError: formData.segmentRangeError,
        totalSegments: formData.totalSegments,
        totalWords: formData.totalWords,
        totalPercentage: formData.totalPercentage,
        // Include file info for restored drafts
        fileInfo: formData.fileInfo,
      };
    } else if (currentStep === 1) {
      return {
        ...formData.termBase,
        jobSourceLanguageId: formData.sourceLanguage,
        jobTargetLanguageId: Array.isArray(formData.targetLanguage)
          ? formData.targetLanguage[0]
          : formData.targetLanguage,
      };
    } else if (currentStep === 2) {
      return {
        ...formData.styleGuide,
        jobSourceLanguageId: formData.sourceLanguage,
        jobTargetLanguageId: Array.isArray(formData.targetLanguage)
          ? formData.targetLanguage[0]
          : formData.targetLanguage,
      };
    } else if (currentStep === 3) {
      return formData.qualityFramework;
    } else if (currentStep === 4) {
      return formData.humanConfig;
    } else if (currentStep === 5) {
      return formData.models;
    } else {
      return formData;
    }
  };

  const CurrentStepComponent =
    steps[currentStep]?.component || steps[0]?.component;

  console.log("JobCreationFlow render:", {
    currentStep,
    totalSteps: steps.length,
    currentStepTitle: steps[currentStep]?.title,
    projectName: project?.project_name,
  });

  // Safeguard: Ensure currentStep is within bounds
  const safeCurrentStep = Math.max(0, Math.min(currentStep, steps.length - 1));

  // If currentStep is out of bounds, reset to 0
  if (currentStep !== safeCurrentStep) {
    console.log(
      "Resetting currentStep from",
      currentStep,
      "to",
      safeCurrentStep
    );
    setCurrentStep(safeCurrentStep);
  }

  const handleStepClick = (stepIndex: number) => {
    console.log("Step clicked:", stepIndex, "Current step:", currentStep);
    // Allow navigation to any step up to the furthest visited step
    if (stepIndex <= maxAvailableStep) {
      setCurrentStep(stepIndex);
    }
  };

  // Only show the blocking "Loading draft..." spinner when the page
  // initially loads with a draftId (editing an existing draft).
  // When a new draft is created after file upload, we already have local
  // form state and also show upload progress, so we skip this full-page loader.
  const shouldShowDraftLoader =
    !!draftId &&
    initialDraftIdRef.current === draftId &&
    (isDraftLoading || !isDraftLoaded);

  if (shouldShowDraftLoader) {
    return (
      <div className="flex h-screen bg-gray-50 items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="w-8 h-8 border-4 border-[#00ab7d] border-t-transparent rounded-full animate-spin"></div>
          <p className="text-gray-600">Loading draft...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#fcfcfd]">
      <div className="bg-white">
        <div className="flex w-full items-center gap-[13px] px-5 pt-5">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={() => router.push(`/projects/${project.id}`)}
            className="h-8 w-8 rounded-full bg-[#f5f6f8] text-[#081f40] hover:bg-[#edf0f3]"
          >
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <span className="text-[15px] font-semibold text-[#081f40]">
            Create Job
          </span>
        </div>

        <StepNavigation
          currentStep={safeCurrentStep}
          steps={steps}
          maxAvailableStep={maxAvailableStep}
          onStepClick={handleStepClick}
        />
      </div>

      <main className="px-4 pb-32 pt-6 md:px-6">
        <div className="mx-auto flex w-full max-w-[690px] flex-col gap-6">
          {submitError && (
            <div className="rounded-[10px] border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {submitError}
            </div>
          )}

          {currentStep === 2 ? (
            <>
              <CurrentStepComponent
                data={getStepData() as any}
                onChange={updateFormData}
                jobId={formData.jobId as any}
                project={project}
                projectId={project.id}
              />
              <TranslationMemoryStep
                data={formData.translationMemory}
                onChange={(tm) =>
                  setFormData((prev) => ({ ...prev, translationMemory: tm }))
                }
                project={project}
                jobSourceLanguageId={formData.sourceLanguage}
                jobTargetLanguageId={
                  Array.isArray(formData.targetLanguage)
                    ? formData.targetLanguage[0]
                    : formData.targetLanguage
                }
              />
            </>
          ) : (
            <CurrentStepComponent
              data={getStepData() as any}
              onChange={updateFormData}
              jobId={formData.jobId as any}
              project={project}
              projectId={project.id}
            />
          )}
        </div>
      </main>

      <div
        className="fixed bottom-0 right-0 z-20 border-t border-[rgba(8,31,64,0.06)] bg-white"
        style={{ left: sidebarOpen ? "220px" : "56px" }}
      >
        <div className="flex w-full items-center justify-between gap-4 p-5">
          <Button
            type="button"
            variant="outline"
            onClick={() => router.push(`/projects/${project.id}`)}
            className="h-9 rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] pl-3 pr-4 text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)] hover:bg-[#eef2f4]"
          >
            Cancel
          </Button>

          <div className="flex items-center gap-4">
            <Button
              type="button"
              variant="outline"
              onClick={handleBack}
              disabled={currentStep === 0}
              className="h-9 gap-2 rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] pl-3 pr-4 text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)] hover:bg-[#eef2f4] disabled:opacity-35"
            >
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>

            <Button
              type="button"
              onClick={handleNext}
              disabled={!isStepValid(currentStep) || isSubmitting}
              className="h-9 gap-2 rounded-[8px] bg-[#1faa73] pl-4 pr-3 text-[14px] font-medium tracking-[0.5px] text-white hover:bg-[#189764] disabled:opacity-35"
            >
              {isSubmitting ? (
                <>
                  <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  {currentStep === steps.length - 1 ? "Creating..." : "Saving..."}
                </>
              ) : (
                <>
                  {currentStep === steps.length - 1 ? "Create Job" : "Next"}
                  <ArrowLeft className="h-4 w-4 rotate-180" />
                </>
              )}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
