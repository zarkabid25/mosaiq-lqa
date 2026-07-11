import { getSegmentFilterValidation } from "@/lib/segment-range";
import { shouldShowColumnMappingFields } from "@/lib/tabular-file";
import type { FileTab } from "@/components/job-creation-multi/types";

export type SectionKey =
  | "languages"
  | "column"
  | "termBase"
  | "styleGuide"
  | "qualityFramework"
  | "workflow"
  | "agents";

export interface TabValidation {
  valid: boolean;
  errors: Partial<Record<SectionKey, string[]>>;
}

export function validateTab(tab: FileTab): TabValidation {
  const errors: Partial<Record<SectionKey, string[]>> = {};
  const fd = tab.formData;

  const targetFilled = Array.isArray(fd.targetLanguage)
    ? fd.targetLanguage.length > 0
    : Boolean(fd.targetLanguage);

  const languages: string[] = [];
  if (!fd.sourceLanguage) languages.push("Select a source language");
  if (!targetFilled) languages.push("Select a target language");
  if (languages.length) errors.languages = languages;

  const column: string[] = [];
  const fileName = tab.fileUpload?.original_name ?? tab.originalFile?.name;
  const needsColumnMapping = shouldShowColumnMappingFields(fileName);
  if (needsColumnMapping) {
    if (!fd.sourceColumn) column.push("Select source column");
    if (!fd.targetColumn) column.push("Select target column");
  }
  if (!fd.jobName.trim()) column.push("Enter a job name");

  const range = getSegmentFilterValidation({
    qaEnabled: fd.qaEnabled,
    segmentSelectionMode: fd.segmentSelectionMode,
    totalSegments: tab.fileUpload?.total_rows ?? 0,
    totalWords: tab.fileUpload?.total_words ?? 0,
    lowerSegmentRange: fd.lowerSegmentRange,
    upperSegmentRange: fd.upperSegmentRange,
    percentageValue: fd.percentageValue,
    numberOfWordsValue: fd.numberOfWordsValue,
  });
  if (!range.valid) column.push("Segment range is invalid");
  if (fd.segmentRangeError) column.push(fd.segmentRangeError);
  if (column.length) errors.column = column;

  if (fd.termBase.isActive) {
    const hasNew =
      fd.termBase.file &&
      fd.termBase.sourceHeader &&
      fd.termBase.targetHeader &&
      fd.termBase.customName.trim().length > 0;
    const hasExisting = fd.termBase.selectedTermBase && fd.termBase.selectedTermBase !== "";
    if (!hasNew && !hasExisting) errors.termBase = ["Select or upload a term base"];
  }

  if (!fd.qualityFramework.selectedFrameworkId) {
    errors.qualityFramework = ["Select a quality framework"];
  }

  const agents: string[] = [];
  if (!fd.models.agent1.provider || !fd.models.agent1.model) agents.push("Configure Agent 1 provider and model");
  if (!fd.models.agent2.provider || !fd.models.agent2.model) agents.push("Configure Agent 2 provider and model");
  if (agents.length) errors.agents = agents;

  return { valid: Object.keys(errors).length === 0, errors };
}

export function tabReadyToSubmit(tab: FileTab): boolean {
  if (tab.status !== "uploaded") return false;
  // Draft may not exist yet if the initial background createDraftJob call
  // failed; submitActive creates it lazily, so don't block the button here.
  return validateTab(tab).valid;
}
