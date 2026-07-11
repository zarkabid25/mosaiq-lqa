import type { SegmentSelectionMode } from "@/lib/segment-range";

export type FileTabStatus =
  | "uploading"
  | "upload-error"
  | "uploaded"
  | "saving"
  | "error"
  | "completed";

export interface FileUploadMeta {
  id: number;
  headers: string[];
  sheets: string[];
  headersBySheet: Record<string, string[]>;
  selectedSheet?: string;
  total_rows: number;
  total_words: number;
  percentage: number;
  original_name: string;
}

export interface TabFormData {
  jobName: string;
  sourceLanguage: string | number;
  targetLanguage: Array<string | number>;
  sourceColumn: string;
  targetColumn: string;

  qaEnabled: boolean;
  segmentSelectionMode: SegmentSelectionMode;
  lowerSegmentRange?: string | number;
  upperSegmentRange?: string | number;
  percentageValue?: string | number;
  numberOfWordsValue?: string | number;
  segmentRangeError: string | null;

  termBase: {
    isActive: boolean;
    file: File | null;
    sourceHeader: string;
    targetHeader: string;
    fuzzyScore: number;
    minimumFuzzyLength: number;
    headers: string[];
    selectedTemplate: string;
    selectedTermBase: string;
    customName: string;
    termBaseId?: number;
    uploadedFileId?: number | string;
  };

  styleGuide: {
    isActive: boolean;
    files: File[];
    styleGuidePrompt: string;
    selectedTemplate: string;
    selectedTemplateName: string;
    isGenerating: boolean;
    uploadedStyleGuideId?: number;
    uploadedFileIds?: number[];
  };

  translationMemory: {
    isActive: boolean;
    selectedTranslationMemoryId: number | null;
  };

  qualityFramework: {
    selectedFrameworkId?: number;
  };

  humanConfig: {
    translator: string | number;
    reviewer: string | number;
    arbitrator: string | number;
  };

  models: {
    agent1: { provider: string | number; model: string | number; temperature: number; batchSize: number };
    agent2: { provider: string | number; model: string | number; temperature: number; batchSize: number };
  };
}

export interface FileTab {
  id: string;
  status: FileTabStatus;
  uploadProgress: number;
  uploadError?: string;
  draftError?: string;
  originalFile: File | null;
  fileUpload?: FileUploadMeta;
  draftId?: number;
  jobId?: number;
  formData: TabFormData;
  isDirty: boolean;
  lastSavedSeq: number;
  requestSeq: number;
  abortController?: AbortController;
  isMerged?: boolean;
  mergedFromNames?: string[];
  mergedFromIds?: number[];
  mergeFilesCount?: number;
}

export interface MultiFileJobState {
  tabs: FileTab[];
  activeFileTabId: string | null;
  applyToAll: boolean;
}

// Fields on TabFormData that stay per-file even when "Apply to all" is on.
// Everything else (languages, framework, models, term base, style guide,
// humans, workflow/segment selection) is broadcast across pending tabs.
export const PER_FILE_FORM_KEYS: ReadonlyArray<keyof TabFormData> = [
  "jobName",
  "sourceColumn",
  "targetColumn",
  "segmentRangeError",
];

export function makeEmptyTabFormData(): TabFormData {
  return {
    jobName: "",
    sourceLanguage: "",
    targetLanguage: [],
    sourceColumn: "",
    targetColumn: "",
    qaEnabled: true,
    segmentSelectionMode: "row_range",
    lowerSegmentRange: undefined,
    upperSegmentRange: undefined,
    percentageValue: undefined,
    numberOfWordsValue: undefined,
    segmentRangeError: null,
    termBase: {
      isActive: false,
      file: null,
      sourceHeader: "",
      targetHeader: "",
      fuzzyScore: 75,
      minimumFuzzyLength: 5,
      headers: [],
      selectedTemplate: "",
      selectedTermBase: "",
      customName: "",
      termBaseId: undefined,
      uploadedFileId: undefined,
    },
    styleGuide: {
      isActive: false,
      files: [],
      styleGuidePrompt: "",
      selectedTemplate: "",
      selectedTemplateName: "",
      isGenerating: false,
      uploadedStyleGuideId: undefined,
      uploadedFileIds: undefined,
    },
    translationMemory: {
      isActive: false,
      selectedTranslationMemoryId: null,
    },
    qualityFramework: {
      selectedFrameworkId: undefined,
    },
    humanConfig: {
      translator: "",
      reviewer: "",
      arbitrator: "",
    },
    models: {
      agent1: { provider: "", model: "", temperature: 1, batchSize: 50 },
      agent2: { provider: "", model: "", temperature: 1, batchSize: 50 },
    },
  };
}

export function makeTabId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `tab_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}
